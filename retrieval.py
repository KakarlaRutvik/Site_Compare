"""
retrieval.py — embedding generation, similarity search, and chunk
retrieval for grounded question-answering across compared sites.
"""
import math
import requests
import config
import db


def embed(text: str, task: str = "document") -> list[float]:
    """
    Generates an embedding vector for a piece of text using Ollama's
    nomic-embed-text model.

    task: "document" for content being stored/indexed (scraped chunks),
          "query" for a question being searched against stored content.
    nomic-embed-text requires this prefix to produce reliable similarity
    scores — without it, results are inconsistent.
    """
    if not text or not text.strip():
        raise ValueError("Cannot embed empty text")

    if task == "query":
        prefixed_text = f"search_query: {text}"
    else:
        prefixed_text = f"search_document: {text}"

    response = requests.post(
        f"{config.OLLAMA_BASE_URL}/api/embeddings",
        json={
            "model": config.OLLAMA_EMBED_MODEL,
            "prompt": prefixed_text,
        },
        timeout=60,
    )
    response.raise_for_status()
    data = response.json()

    embedding = data.get("embedding")
    if not embedding:
        raise RuntimeError(f"Ollama returned no embedding: {data}")

    return embedding


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Plain cosine similarity between two vectors — no external library needed."""
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    return dot / (norm_a * norm_b)


def retrieve_relevant_chunks(question: str, comparison_id: str, top_n: int = None) -> list[dict]:
    """
    Given a user's question and a comparison session, finds the most
    relevant stored chunks across all sites in that comparison.

    Returns a list of chunk dicts (with content, source info, similarity
    score), sorted by relevance, highest first.
    """
    if top_n is None:
        top_n = config.TOP_N_CHUNKS

    all_chunks = db.get_chunks_for_comparison(comparison_id)

    if not all_chunks:
        return []

    question_embedding = embed(question, task="query")

    scored_chunks = []
    for chunk in all_chunks:
        if not chunk.get("embedding"):
            continue
        score = cosine_similarity(question_embedding, chunk["embedding"])
        scored_chunks.append({**chunk, "similarity_score": score})

    scored_chunks.sort(key=lambda c: c["similarity_score"], reverse=True)

    return scored_chunks[:top_n]


# ---------------------------------------------------------------------------
# Manual test — run this file directly to check retrieval works correctly
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    comparison_id = input("Enter a comparison_id to test retrieval against: ").strip()
    question = input("Enter a question to search for: ").strip()

    results = retrieve_relevant_chunks(question, comparison_id)

    print(f"\nFound {len(results)} relevant chunk(s):\n")
    for r in results:
        print(f"--- {r['chunk_id']} (score: {r['similarity_score']:.4f}) ---")
        print(f"Source: {r['site_url']} — {r.get('source_section', '')}")
        print(r["content"][:200] + ("..." if len(r["content"]) > 200 else ""))
        print()