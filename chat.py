"""
chat.py — grounded question-answering. Takes retrieved chunks and a
question, builds a citation-required prompt, calls Ollama, and returns
the answer along with which chunks it actually cited.
"""
import requests
import config
from retrieval import retrieve_relevant_chunks
from utils.citations import extract_citations, verify_citations


def build_grounded_prompt(question: str, chunks: list[dict]) -> str:
    """
    Builds a prompt that restricts the model to ONLY the given chunks,
    and requires it to cite a chunk_id for every claim it makes.
    """
    if not chunks:
        return None

    sources_text = ""
    for chunk in chunks:
        sources_text += f"[{chunk['chunk_id']}] (from {chunk['site_url']}, {chunk.get('source_section', '')}):\n"
        sources_text += f"{chunk['content']}\n\n"

    prompt = f"""You are comparing websites based ONLY on the sources below.

RULES:
- Only use information from the sources provided below. Do not use outside knowledge.
- For every factual claim you make, cite the source ID in square brackets, e.g. [{chunks[0]['chunk_id']}].
- If the answer isn't in the sources provided, say "I don't have that information from the sites analyzed" — never guess.
- Keep your answer concise and directly address the question.

SOURCES:
{sources_text}

QUESTION: {question}

ANSWER:"""

    return prompt


def ask_question(question: str, comparison_id: str) -> dict:
    """
    Full grounded Q&A flow:
    1. Retrieve relevant chunks for the question
    2. Build a citation-required prompt
    3. Call Ollama
    4. Extract which citations were actually used
    5. Verify those citations actually exist in what was retrieved
       (catches the model fabricating a citation ID)
    """
    chunks = retrieve_relevant_chunks(question, comparison_id)

    if not chunks:
        return {
            "answer": "No content has been analyzed yet for this comparison, or nothing relevant was found.",
            "citations": [],
            "unverified_citations": [],
        }

    prompt = build_grounded_prompt(question, chunks)
    chunk_lookup = {c["chunk_id"]: c for c in chunks}

    response = requests.post(
        f"{config.OLLAMA_BASE_URL}/api/chat",
        json={
            "model": config.OLLAMA_TEXT_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "options": {
                "num_predict": config.OLLAMA_MAX_OUTPUT_TOKENS,
                "num_ctx": config.OLLAMA_CONTEXT_WINDOW,
                "temperature": config.OLLAMA_TEMPERATURE,
            },
        },
        timeout=120,
    )
    response.raise_for_status()
    answer_text = response.json()["message"]["content"].strip()

    cited_ids = extract_citations(answer_text)
    verified_citations, unverified_citations = verify_citations(cited_ids, chunk_lookup)

    return {
        "answer": answer_text,
        "citations": verified_citations,
        "unverified_citations": unverified_citations,
    }


# ---------------------------------------------------------------------------
# Manual test — run this file directly to try a full grounded Q&A exchange
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    comparison_id = input("Enter a comparison_id: ").strip()

    print("Ask questions about the compared sites (type 'quit' to exit)\n")
    while True:
        question = input("Question: ").strip()
        if question.lower() in ("quit", "exit"):
            break

        result = ask_question(question, comparison_id)

        print(f"\nAnswer: {result['answer']}\n")

        if result["citations"]:
            print("Sources cited:")
            for c in result["citations"]:
                print(f"  [{c['chunk_id']}] {c['site_url']} — {c.get('source_section', '')}")

        if result["unverified_citations"]:
            print(f"⚠ Unverified citations (model referenced these but they weren't in the retrieved sources): {result['unverified_citations']}")

        print()