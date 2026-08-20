"""
scraper.py — Selenium-based scraping: page load, screenshot, text, images, PDFs.
Includes basic anti-bot-detection tweaks and a check to flag pages that
are actually verification/block screens rather than real content.
Run this file directly (python scraper.py) to test against a single URL
before wiring it into the Streamlit UI.
"""
import os
import time
import uuid
from urllib.parse import urljoin, urlparse

import requests
import trafilatura
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

import config

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
}


def get_driver():
    """
    Create a headless Chrome driver instance, tuned with anti-detection
    tweaks. webdriver-manager automatically downloads and caches the
    correct ChromeDriver version — no manual binary needed.
    """
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1280,1600")
    options.add_argument("--disable-gpu")

    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)

    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"}
    )

    return driver


def normalize_url(url: str) -> str:
    if not urlparse(url).scheme:
        url = "https://" + url
    return url


def looks_like_bot_block(text: str) -> bool:
    """Detects common bot-detection/verification page patterns."""
    if not text or len(text.strip()) < 50:
        return True

    block_phrases = [
        "verify you are human", "enable javascript and cookies",
        "checking your browser", "just a moment", "access denied",
        "verification successful. waiting for", "attention required",
        "please stand by, while we are checking",
    ]
    lower_text = text.lower()
    return any(phrase in lower_text for phrase in block_phrases)


def extract_clean_text(html: str, url: str) -> str:
    """Strip nav/ads/footers, return just the main article text."""
    text = trafilatura.extract(html, url=url)
    return text or ""


def extract_image_candidates(html: str, page_url: str) -> list[dict]:
    """Find real <img> sources, resolved to full URLs, filtering obvious junk."""
    soup = BeautifulSoup(html, "html.parser")
    candidates = []
    seen = set()

    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src")
        if not src:
            continue
        full_url = urljoin(page_url, src)
        if full_url in seen:
            continue
        seen.add(full_url)

        lower = full_url.lower()
        if any(hint in lower for hint in ["sprite", "pixel.gif", "tracking", "spacer"]):
            continue

        candidates.append({
            "src": full_url,
            "alt": img.get("alt", "").strip(),
        })

    return candidates


def extract_pdf_links(html: str, page_url: str) -> list[dict]:
    """Find <a> tags linking to PDFs, resolved to full URLs."""
    soup = BeautifulSoup(html, "html.parser")
    pdf_links = []
    seen = set()

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if ".pdf" in href.lower():
            full_url = urljoin(page_url, href)
            if full_url not in seen:
                seen.add(full_url)
                pdf_links.append({
                    "src": full_url,
                    "link_text": a.get_text(strip=True),
                })

    return pdf_links


def download_and_filter_images(candidates: list[dict], site_id: str) -> list[dict]:
    """Download each candidate image, keep only ones above the minimum dimension."""
    from PIL import Image
    import io

    os.makedirs(config.IMAGES_DIR, exist_ok=True)
    kept = []

    for item in candidates:
        if len(kept) >= config.MAX_IMAGES_PER_SITE:
            break
        try:
            r = requests.get(item["src"], headers=HEADERS, timeout=config.REQUEST_TIMEOUT_SECONDS)
            r.raise_for_status()
            image = Image.open(io.BytesIO(r.content)).convert("RGB")
        except Exception:
            continue

        w, h = image.size
        if w < config.MIN_IMAGE_DIMENSION_PX or h < config.MIN_IMAGE_DIMENSION_PX:
            continue

        filename = f"{site_id}_img_{len(kept) + 1}.jpg"
        filepath = os.path.join(config.IMAGES_DIR, filename)
        image.save(filepath, "JPEG")

        kept.append({
            "src": item["src"],
            "alt": item["alt"],
            "local_path": filepath,
            "width": w,
            "height": h,
        })

    return kept


def download_pdfs(pdf_links: list[dict], site_id: str) -> list[dict]:
    """Download each PDF found, up to a reasonable cap."""
    os.makedirs(config.PDFS_DIR, exist_ok=True)
    kept = []

    for i, item in enumerate(pdf_links[:5]):
        try:
            r = requests.get(item["src"], headers=HEADERS, timeout=config.REQUEST_TIMEOUT_SECONDS)
            r.raise_for_status()
        except Exception:
            continue

        filename = f"{site_id}_pdf_{i + 1}.pdf"
        filepath = os.path.join(config.PDFS_DIR, filename)
        with open(filepath, "wb") as f:
            f.write(r.content)

        kept.append({
            "src": item["src"],
            "link_text": item["link_text"],
            "local_path": filepath,
        })

    return kept


def scrape_site(url: str) -> dict:
    """
    Full scrape of one site: screenshot, clean text, images, PDFs.
    Flags the result if the page looks like a bot-detection/verification
    screen instead of real content.
    """
    url = normalize_url(url)
    site_id = f"site_{uuid.uuid4().hex[:8]}"

    driver = get_driver()
    try:
        driver.get(url)
        time.sleep(config.PAGE_LOAD_WAIT_SECONDS)

        os.makedirs(config.SCREENSHOTS_DIR, exist_ok=True)
        screenshot_path = os.path.join(config.SCREENSHOTS_DIR, f"{site_id}.png")
        driver.save_screenshot(screenshot_path)

        html = driver.page_source
        title = driver.title
    finally:
        driver.quit()

    clean_text = extract_clean_text(html, url)
    is_blocked = looks_like_bot_block(clean_text)
    print(f"[debug] clean_text length: {len(clean_text)}")
    print(f"[debug] clean_text content: {repr(clean_text)}")
    print(f"[debug] is_blocked result: {is_blocked}")

    image_candidates = extract_image_candidates(html, url)
    pdf_links = extract_pdf_links(html, url)

    images = download_and_filter_images(image_candidates, site_id)
    pdfs = download_pdfs(pdf_links, site_id)

    return {
        "site_id": site_id,
        "url": url,
        "title": title,
        "clean_text": clean_text,
        "screenshot_path": screenshot_path,
        "images": images,
        "pdfs": pdfs,
        "blocked": is_blocked,
    }


if __name__ == "__main__":
    test_url = input("Enter a URL to test scrape: ").strip()
    result = scrape_site(test_url)

    print("\n--- SCRAPE RESULT ---")
    print(f"Site ID: {result['site_id']}")
    print(f"Title: {result['title']}")
    print(f"Blocked/verification page detected: {result['blocked']}")
    print(f"Screenshot saved to: {result['screenshot_path']}")
    print(f"Clean text length: {len(result['clean_text'])} chars")
    print(f"Clean text preview: {result['clean_text'][:300]}...")
    print(f"Images found: {len(result['images'])}")
    for img in result['images']:
        print(f"  - {img['local_path']} ({img['width']}x{img['height']})")
    print(f"PDFs found: {len(result['pdfs'])}")
    for pdf in result['pdfs']:
        print(f"  - {pdf['local_path']} ({pdf['link_text']})")