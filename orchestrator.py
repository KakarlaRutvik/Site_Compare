"""
orchestrator.py — connects scraper, text analyzer, chunking, embeddings,
and database storage into one real end-to-end flow. Image analysis is
skipped based on config.ENABLE_IMAGE_ANALYSIS (currently False). Sites
that return a bot-detection/verification page are flagged and skipped
rather than silently processed as real content.
"""
import scraper
import db
import config
from analyzers.text_analyzer import summarize_text
from utils.chunking import chunk_text
from retrieval import embed


def process_site(url: str, comparison_id: str) -> dict:
    result = {
        "url": url,
        "success": False,
        "site_id": None,
        "error": None,
        "chunk_count": 0,
    }

    try:
        scraped = scraper.scrape_site(url)
        site_id = scraped["site_id"]
        result["site_id"] = site_id

        if scraped.get("blocked"):
            result["error"] = (
                "This site appears to block automated scraping "
                "(a verification/bot-check page was returned instead of real content)"
            )
            return result

        summary = summarize_text(scraped["clean_text"])

        source_label = scraped.get("title") or url
        chunks = chunk_text(
            scraped["clean_text"],
            source_id=site_id,
            source_label=source_label,
        )

        for chunk in chunks:
            try:
                chunk["embedding"] = embed(chunk["content"], task="document")
            except Exception as e:
                print(f"[warning] Failed to embed a chunk for {url}: {e}")
                chunk["embedding"] = None

        valid_chunks = [c for c in chunks if c["embedding"] is not None]

        db.save_site(
            comparison_id=comparison_id,
            site_id=site_id,
            url=scraped["url"],
            title=scraped["title"],
            text_summary=summary,
            screenshot_path=scraped.get("screenshot_path"),
        )

        if valid_chunks:
            db.save_chunks(site_id, valid_chunks, chunk_type="text")

        result["success"] = True
        result["chunk_count"] = len(valid_chunks)

    except Exception as e:
        result["error"] = str(e)

    return result


def run_comparison(urls: list[str]) -> dict:
    if not urls:
        raise ValueError("At least one URL is required")

    if len(urls) > config.MAX_SITES:
        raise ValueError(f"Maximum {config.MAX_SITES} sites allowed, got {len(urls)}")

    comparison_id = db.create_comparison()

    site_results = []
    for url in urls:
        print(f"\n[processing] {url}")
        result = process_site(url, comparison_id)
        site_results.append(result)

        if result["success"]:
            print(f"[done] {url} — {result['chunk_count']} chunks saved")
        else:
            print(f"[failed] {url} — {result['error']}")

    return {
        "comparison_id": comparison_id,
        "sites": site_results,
    }


if __name__ == "__main__":
    urls_input = input("Enter 1-5 URLs, comma-separated: ").strip()
    urls = [u.strip() for u in urls_input.split(",") if u.strip()]

    result = run_comparison(urls)

    print("\n" + "=" * 50)
    print(f"Comparison ID: {result['comparison_id']}")
    print(f"Sites processed: {len(result['sites'])}")
    for s in result["sites"]:
        status = "✓" if s["success"] else "✗"
        print(f"  {status} {s['url']} — {s.get('chunk_count', 0)} chunks" + (f" — ERROR: {s['error']}" if s["error"] else ""))