"""
analyzers/pdf_analyzer.py — extracts text (including OCR fallback for
scanned pages) AND embedded images from PDFs. Text goes through Ollama
summarization; images go through Gemini analysis, rate-limited and
junk-filtered (solid-color / transparent background blocks removed).
"""
import os
import io
import time
import pdfplumber
import fitz  # PyMuPDF
import pytesseract
from PIL import Image

from analyzers.text_analyzer import summarize_text
from analyzers.image_analyzer import analyze_image
import config


def ocr_page(pdf_path: str, page_number: int) -> str:
    """
    Rasterizes one PDF page to an image and runs OCR on it.
    Used as a fallback when pdfplumber finds no text layer on that page.
    """
    try:
        doc = fitz.open(pdf_path)
        page = doc[page_number]
        pix = page.get_pixmap(dpi=200)
        image = Image.open(io.BytesIO(pix.tobytes("png")))
        doc.close()

        text = pytesseract.image_to_string(image)
        return text.strip()
    except Exception as e:
        print(f"[warning] OCR failed on page {page_number + 1} of {pdf_path}: {e}")
        return ""


def extract_pdf_text(pdf_path: str) -> str:
    """
    Extracts text from every page. If a page has no real text layer
    (scanned/photographed), falls back to OCR for that specific page.
    """
    pages_text = []

    try:
        with pdfplumber.open(pdf_path) as pdf:
            for i, page in enumerate(pdf.pages):
                text = page.extract_text()

                if text and text.strip():
                    pages_text.append(text)
                else:
                    print(f"[info] Page {i + 1} has no text layer — running OCR")
                    ocr_text = ocr_page(pdf_path, i)
                    if ocr_text:
                        pages_text.append(ocr_text)

    except Exception as e:
        print(f"[warning] Could not process {pdf_path}: {e}")
        return ""

    return "\n\n".join(pages_text)


def load_image_flattened(image_bytes: bytes) -> Image.Image:
    """
    Opens image bytes and correctly flattens transparency onto a white
    background, instead of naively dropping the alpha channel (which
    turns transparent areas into solid black — a real bug we hit).
    """
    raw = Image.open(io.BytesIO(image_bytes))

    if raw.mode in ("RGBA", "LA") or (raw.mode == "P" and "transparency" in raw.info):
        raw = raw.convert("RGBA")
        background = Image.new("RGB", raw.size, (255, 255, 255))
        background.paste(raw, mask=raw.split()[-1])  # use alpha channel as mask
        return background
    else:
        return raw.convert("RGB")


def is_likely_junk_image(image: Image.Image, dominant_threshold: float = 0.9) -> bool:
    """
    Filters out near-solid-color images (background/design blocks) that
    aren't real content. Uses dominant-color proportion instead of a
    naive min/max range, so a thin border around a solid fill doesn't
    fool the check.
    """
    small = image.convert("L").resize((32, 32))  # grayscale, downsampled
    pixels = list(small.getdata())
    if not pixels:
        return True

    # bucket pixel values into 16 bins and find the most common bucket's share
    buckets = [0] * 16
    for p in pixels:
        buckets[p // 16] += 1

    dominant_share = max(buckets) / len(pixels)
    return dominant_share >= dominant_threshold


def extract_pdf_images(pdf_path: str, pdf_id: str) -> list[dict]:
    """
    Extracts embedded images from a PDF, correctly flattening transparency,
    and filters out tiny/decorative images and solid-color blocks.
    """
    os.makedirs(config.IMAGES_DIR, exist_ok=True)
    kept = []

    try:
        doc = fitz.open(pdf_path)
    except Exception as e:
        print(f"[warning] Could not open {pdf_path} for image extraction: {e}")
        return kept

    image_count = 0
    for page_number in range(len(doc)):
        page = doc[page_number]
        image_list = page.get_images(full=True)

        for img in image_list:
            if image_count >= config.MAX_IMAGES_PER_PDF:
                break

            xref = img[0]
            try:
                base_image = doc.extract_image(xref)
                image = load_image_flattened(base_image["image"])
            except Exception:
                continue

            w, h = image.size
            if w < config.MIN_IMAGE_DIMENSION_PX or h < config.MIN_IMAGE_DIMENSION_PX:
                continue

            if is_likely_junk_image(image):
                continue

            image_count += 1
            filename = f"{pdf_id}_pdfimg_{image_count}.jpg"
            filepath = os.path.join(config.IMAGES_DIR, filename)
            image.save(filepath, "JPEG")

            kept.append({
                "local_path": filepath,
                "page_number": page_number + 1,
                "width": w,
                "height": h,
            })

    doc.close()
    return kept


def analyze_pdf(pdf_path: str, pdf_id: str = "pdf") -> dict:
    """
    Full pipeline for one PDF: extract text (with OCR fallback, summarized
    via Ollama) AND extract embedded images (analyzed via Gemini, with a
    delay between calls to respect the free-tier rate limit of 5/minute).
    """
    text = extract_pdf_text(pdf_path)

    if text.strip():
        truncated_for_summary = text[:20000]
        summary = summarize_text(truncated_for_summary)
    else:
        summary = {
            "topics": [],
            "key_claims": [],
            "tone": "unknown",
            "error": "no text found even after OCR — may be blank or corrupted",
        }

    raw_images = extract_pdf_images(pdf_path, pdf_id)
    analyzed_images = []

    for i, img in enumerate(raw_images):
        if i > 0:
            # Gemini free tier: 5 requests/minute — space calls out safely
            time.sleep(config.GEMINI_RATE_LIMIT_DELAY_SECONDS)

        analysis = analyze_image(img["local_path"])
        analyzed_images.append({**img, "analysis": analysis})

    return {
        "extracted_text": text,
        "summary": summary,
        "images": analyzed_images,
    }


def analyze_site_pdfs(pdfs: list[dict]) -> list[dict]:
    results = []
    for i, item in enumerate(pdfs):
        pdf_id = f"pdf_{i + 1}"
        analysis = analyze_pdf(item["local_path"], pdf_id)
        results.append({**item, "analysis": analysis})
    return results


if __name__ == "__main__":
    test_path = input("Enter path to a local PDF file to test: ").strip()

    if not os.path.exists(test_path):
        print(f"File not found: {test_path}")
    else:
        result = analyze_pdf(test_path, pdf_id="test_pdf")
        import json
        preview = {
            "extracted_text_preview": result["extracted_text"][:300],
            "full_text_length": len(result["extracted_text"]),
            "summary": result["summary"],
            "images": result["images"],
        }
        print(json.dumps(preview, indent=2))