"""
utils/chunking.py — splits long text into smaller, overlapping pieces for
embedding and retrieval. Each chunk gets a unique, stable ID so it can be
traced back to its exact source later (this is what makes citations work).
"""
import hashlib
import config


def chunk_text(text: str, source_id: str, source_label: str = "") -> list[dict]:
    """
    Splits text into overlapping word-based chunks.

    Args:
        text: the full text to chunk (page text, PDF text, etc.)
        source_id: an identifier for where this text came from (e.g. a site_id)
        source_label: a human-readable description of the source
                      (e.g. "Homepage", "Pricing page") — shown in citations later

    Returns a list of dicts, each with:
        - chunk_id: unique, stable ID for this specific chunk
        - content: the actual chunk text
        - source_id: which site/document this came from
        - source_label: human-readable source description
        - word_count: how many words are in this chunk
    """
    if not text or not text.strip():
        return []

    words = text.split()
    if not words:
        return []

    chunk_size = config.CHUNK_SIZE_WORDS
    overlap = config.CHUNK_OVERLAP_WORDS
    step = chunk_size - overlap

    if step <= 0:
        raise ValueError("CHUNK_OVERLAP_WORDS must be smaller than CHUNK_SIZE_WORDS")

    chunks = []
    start = 0
    chunk_index = 0

    while start < len(words):
        end = min(start + chunk_size, len(words))
        chunk_words = words[start:end]
        chunk_content = " ".join(chunk_words)

        # Stable ID: derived from source + position, so re-chunking the same
        # text always produces the same IDs (useful for caching/re-runs later)
        raw_id_input = f"{source_id}_{chunk_index}"
        chunk_id = f"{source_id}_c{chunk_index}_" + hashlib.md5(raw_id_input.encode()).hexdigest()[:8]

        chunks.append({
            "chunk_id": chunk_id,
            "content": chunk_content,
            "source_id": source_id,
            "source_label": source_label,
            "word_count": len(chunk_words),
        })

        chunk_index += 1
        start += step

        # avoid an infinite loop / tiny trailing chunk if the last step
        # would only leave a sliver of overlap-only content
        if end == len(words):
            break

    return chunks


# ---------------------------------------------------------------------------
# Manual test — run this file directly to check chunking works correctly
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    sample_text = """
    This is a sample text to demonstrate the chunking functionality. It contains multiple sentences and paragraphs to ensure that the chunking logic can handle various lengths of text. The purpose of this test is to verify that the text is split into chunks of the specified size, with the appropriate overlap between them.
    """

    chunks = chunk_text(sample_text, source_id="test_site_1", source_label="Test Story")

    print(f"Total words in source text: {len(sample_text.split())}")
    print(f"Number of chunks created: {len(chunks)}")
    print(f"Chunk size setting: {config.CHUNK_SIZE_WORDS} words, overlap: {config.CHUNK_OVERLAP_WORDS} words")
    print()

    for c in chunks:
        print(f"--- {c['chunk_id']} ({c['word_count']} words) ---")
        print(c["content"][:150] + ("..." if len(c["content"]) > 150 else ""))
        print()