"""
db.py — MySQL connection handling, schema setup, and data access functions.
"""
import os
import json
import uuid
import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    """Open a fresh MySQL connection using credentials from .env"""
    try:
        conn = mysql.connector.connect(
            host=os.getenv("MYSQL_HOST"),
            user=os.getenv("MYSQL_USER"),
            password=os.getenv("MYSQL_PASSWORD"),
            database=os.getenv("MYSQL_DATABASE"),
        )
        return conn
    except Error as e:
        raise ConnectionError(f"Could not connect to MySQL: {e}")


def test_connection() -> bool:
    """Quick health check — used by the Streamlit UI on startup"""
    try:
        conn = get_connection()
        conn.close()
        return True
    except ConnectionError:
        return False


def init_schema():
    """Create tables if they don't already exist. Safe to run every startup."""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS comparisons (
            comparison_id VARCHAR(64) PRIMARY KEY,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sites (
            site_id VARCHAR(64) PRIMARY KEY,
            comparison_id VARCHAR(64),
            url TEXT,
            title TEXT,
            text_summary JSON,
            screenshot_path TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (comparison_id) REFERENCES comparisons(comparison_id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            chunk_id VARCHAR(64) PRIMARY KEY,
            site_id VARCHAR(64),
            type VARCHAR(16),
            content TEXT,
            source_section TEXT,
            embedding JSON,
            image_path TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (site_id) REFERENCES sites(site_id)
        )
    """)

    conn.commit()
    cursor.close()
    conn.close()


# ---------------------------------------------------------------------------
# Write functions
# ---------------------------------------------------------------------------

def create_comparison() -> str:
    """Starts a new comparison session and returns its ID."""
    comparison_id = f"cmp_{uuid.uuid4().hex[:12]}"

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO comparisons (comparison_id) VALUES (%s)",
        (comparison_id,)
    )
    conn.commit()
    cursor.close()
    conn.close()

    return comparison_id


def save_site(comparison_id: str, site_id: str, url: str, title: str,
              text_summary: dict, screenshot_path: str = None) -> None:
    """Saves one site's metadata and summary into the sites table."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO sites (site_id, comparison_id, url, title, text_summary, screenshot_path)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (site_id, comparison_id, url, title, json.dumps(text_summary), screenshot_path)
    )
    conn.commit()
    cursor.close()
    conn.close()


def save_chunks(site_id: str, chunks: list[dict], chunk_type: str = "text") -> None:
    """
    Saves a list of text chunks (each with its embedding already computed)
    into the chunks table, linked to the given site.

    Each chunk dict is expected to have: chunk_id, content, source_label,
    and embedding (a list of floats).
    """
    if not chunks:
        return

    conn = get_connection()
    cursor = conn.cursor()

    for chunk in chunks:
        cursor.execute(
            """
            INSERT INTO chunks (chunk_id, site_id, type, content, source_section, embedding)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                chunk["chunk_id"],
                site_id,
                chunk_type,
                chunk["content"],
                chunk.get("source_label", ""),
                json.dumps(chunk["embedding"]),
            )
        )

    conn.commit()
    cursor.close()
    conn.close()


# ---------------------------------------------------------------------------
# Read functions
# ---------------------------------------------------------------------------

def get_sites_for_comparison(comparison_id: str) -> list[dict]:
    """Returns all sites (with their summaries) belonging to one comparison."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        "SELECT * FROM sites WHERE comparison_id = %s",
        (comparison_id,)
    )
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    for row in rows:
        if row.get("text_summary"):
            row["text_summary"] = json.loads(row["text_summary"]) if isinstance(row["text_summary"], str) else row["text_summary"]

    return rows


def get_chunks_for_comparison(comparison_id: str) -> list[dict]:
    """
    Returns all chunks (with their embeddings) across every site in a
    comparison — this is what retrieval will search through.
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        """
        SELECT chunks.*, sites.url AS site_url
        FROM chunks
        JOIN sites ON chunks.site_id = sites.site_id
        WHERE sites.comparison_id = %s
        """,
        (comparison_id,)
    )
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    for row in rows:
        if row.get("embedding"):
            row["embedding"] = json.loads(row["embedding"]) if isinstance(row["embedding"], str) else row["embedding"]

    return rows


# ---------------------------------------------------------------------------
# Manual test — run this file directly to check read/write functions work
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("Testing database write/read functions...")

    comparison_id = create_comparison()
    print(f"Created comparison: {comparison_id}")

    site_id = f"site_{uuid.uuid4().hex[:8]}"
    save_site(
        comparison_id=comparison_id,
        site_id=site_id,
        url="https://example.com",
        title="Example Test Site",
        text_summary={"topics": ["testing"], "key_claims": ["this is a test"], "tone": "neutral"},
    )
    print(f"Saved site: {site_id}")

    test_chunks = [
        {
            "chunk_id": f"{site_id}_c0_test",
            "content": "This is a test chunk of content.",
            "source_label": "Test page",
            "embedding": [0.1, 0.2, 0.3],  # fake embedding just for this test
        }
    ]
    save_chunks(site_id, test_chunks)
    print(f"Saved {len(test_chunks)} chunk(s)")

    sites = get_sites_for_comparison(comparison_id)
    print(f"\nRetrieved {len(sites)} site(s) for comparison {comparison_id}:")
    for s in sites:
        print(f"  - {s['url']}: {s['text_summary']}")

    chunks = get_chunks_for_comparison(comparison_id)
    print(f"\nRetrieved {len(chunks)} chunk(s):")
    for c in chunks:
        print(f"  - {c['chunk_id']}: {c['content'][:50]}... (embedding length: {len(c['embedding'])})")