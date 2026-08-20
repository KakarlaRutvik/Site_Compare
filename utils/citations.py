"""
utils/citations.py — parsing and verifying citation markers ([chunk_id])
that the model includes in its grounded answers.
"""
import re


def extract_citations(answer_text: str) -> list[str]:
    """Pulls out all [chunk_id]-style citation markers from the answer text."""
    return re.findall(r'\[([\w]+)\]', answer_text)


def verify_citations(cited_ids: list[str], chunk_lookup: dict) -> tuple[list, list]:
    """
    Checks each cited chunk_id against what was actually retrieved.

    Args:
        cited_ids: list of chunk_id strings the model referenced
        chunk_lookup: dict mapping chunk_id -> full chunk dict (the actual
                      retrieved chunks passed to the model)

    Returns a tuple of (verified_chunks, unverified_ids):
        - verified_chunks: the full chunk dicts for citations that are real
        - unverified_ids: citation strings the model used that don't match
                          any actual retrieved chunk (a fabricated citation)
    """
    verified_chunks = []
    unverified_ids = []

    for cid in set(cited_ids):
        if cid in chunk_lookup:
            verified_chunks.append(chunk_lookup[cid])
        else:
            unverified_ids.append(cid)

    return verified_chunks, unverified_ids


def strip_citation_markers(text: str) -> str:
    """
    Removes [chunk_id] markers from text, leaving clean readable prose.
    Useful if you ever want a citation-free version of an answer to display
    (e.g. a plain summary), while still tracking citations separately.
    """
    return re.sub(r'\[([\w]+)\]', '', text).strip()