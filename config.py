"""
config.py — central place for every constant used across the project.
Nothing site-specific or secret lives here (that's .env) — just tunable
values that other files import instead of hardcoding.
"""

# --- Comparison limits ---
MAX_SITES = 5
MIN_SITES = 1

# --- Scraping ---
PAGE_LOAD_WAIT_SECONDS = 3          # time to let JS render before scraping
MIN_IMAGE_DIMENSION_PX = 120        # skip icons/decorative images smaller than this
MAX_IMAGES_PER_SITE = 6             # cap Gemini calls per site
REQUEST_TIMEOUT_SECONDS = 15
MAX_IMAGES_PER_PDF = 15
GEMINI_RATE_LIMIT_DELAY_SECONDS = 13


# --- Text chunking (for retrieval later) ---
CHUNK_SIZE_WORDS = 200
CHUNK_OVERLAP_WORDS = 30

# --- Ollama models ---
OLLAMA_TEXT_MODEL = "llama3.2:3b"
OLLAMA_EMBED_MODEL = "nomic-embed-text"
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_MAX_OUTPUT_TOKENS = 1024
OLLAMA_CONTEXT_WINDOW = 4096
OLLAMA_TEMPERATURE = 0.2

# --- Gemini ---
GEMINI_MODEL = "gemini-2.5-flash"

# --- Retrieval ---
TOP_N_CHUNKS = 8                    # how many chunks to retrieve per question

# --- Storage paths ---
DATA_DIR = "data"
IMAGES_DIR = "data/images"
SCREENSHOTS_DIR = "data/screenshots"
PDFS_DIR = "data/pdfs"
ENABLE_IMAGE_ANALYSIS = False