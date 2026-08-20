# Site Compare — Project Overview & Verification Runbook

## What This Project Does

Site Compare is a locally-run tool that lets a user enter up to 5 website
URLs, scrapes and analyzes their text content using a local AI model
(Ollama), stores everything in MySQL, and lets the user ask questions
about the compared sites. Every answer is grounded in the actual scraped
content and includes verifiable citations back to the source text, to
minimize hallucination.

**Current scope: TEXT ONLY.** Image analysis (via Gemini API) exists in
the codebase but is intentionally paused — `ENABLE_IMAGE_ANALYSIS` must
remain `False` in `config.py` for this test. Do not enable it or attempt
to call `analyzers/image_analyzer.py` as part of this verification.

---

## Core Pipeline (in order)

1. **Scrape** (`scraper.py`) — Selenium loads the page, `trafilatura`
   extracts clean text, `BeautifulSoup4` finds image/PDF links (links are
   discovered but images are NOT analyzed in this phase).
2. **Bot-block detection** (`scraper.py: looks_like_bot_block()`) — flags
   pages that are actually verification/CAPTCHA/error screens instead of
   real content, so those fail cleanly instead of polluting the database.
3. **Summarize** (`analyzers/text_analyzer.py`) — sends scraped text to a
   local Ollama model (`llama3.2:3b`), returns structured JSON (topics,
   key_claims, tone). Uses `json-repair` as a safety net since small local
   models sometimes stop generating before closing valid JSON.
4. **Chunk** (`utils/chunking.py`) — splits long text into overlapping,
   uniquely-ID'd pieces (default: 200 words per chunk, 30-word overlap).
5. **Embed** (`retrieval.py: embed()`) — each chunk gets converted to a
   vector via Ollama's `nomic-embed-text` model. Uses `search_document:` /
   `search_query:` prefixes, which this model requires for reliable
   similarity scoring.
6. **Store** (`db.py`) — comparison, site, and chunk (+ embedding) records
   are written to MySQL.
7. **Retrieve** (`retrieval.py: retrieve_relevant_chunks()`) — given a
   question, embeds it and ranks all stored chunks by cosine similarity.
8. **Answer with citations** (`chat.py` + `utils/citations.py`) — builds a
   prompt that restricts the model to ONLY the retrieved chunks, requires
   citation markers like `[chunk_id]` for every claim, then verifies each
   citation actually corresponds to a real retrieved chunk (catches
   fabricated citations).
9. **UI** (`app.py`) — Streamlit interface tying all of the above together.

---

## Tech Stack

| Layer | Technology |
|---|---|
| UI | Streamlit |
| Scraping | Selenium, webdriver-manager, BeautifulSoup4, trafilatura |
| PDF (text only for this test) | pdfplumber, PyMuPDF, pytesseract + Tesseract OCR |
| Local LLM | Ollama (`llama3.2:3b`, `nomic-embed-text`) |
| Image analysis | Google Gemini API — **PAUSED, do not test** |
| Database | MySQL (via mysql-connector-python) |
| Retrieval | Hand-written cosine similarity (no vector DB library) |
| Supporting | Pillow, python-dotenv, json-repair, requests |

---

## Prerequisites Checklist (verify before running anything)

- [ ] Python 3.11 virtual environment active (`.venv`)
- [ ] `pip install -r requirements.txt` completes with no errors
- [ ] MySQL server running (`brew services list` shows `mysql` started)
- [ ] `.env` file exists with valid `MYSQL_HOST`, `MYSQL_USER`,
      `MYSQL_PASSWORD`, `MYSQL_DATABASE` (Gemini key not required for
      this test since image analysis is paused)
- [ ] Ollama installed and running
- [ ] Required Ollama models pulled:
  ```bash
  ollama pull llama3.2:3b
  ollama pull nomic-embed-text
  ```
- [ ] `config.py` has `ENABLE_IMAGE_ANALYSIS = False`
- [ ] Google Chrome installed (Selenium/ChromeDriver requirement)

---

## Recommended Test Websites

Use these two for verification — both are simple, text-heavy, unlikely to
trigger bot-detection, and produce genuinely comparable content (good for
testing multi-site chunking and retrieval, not just single-page scraping):

1. `https://en.wikipedia.org/wiki/Artificial_intelligence`
2. `https://en.wikipedia.org/wiki/Machine_learning`

These are a good pair because they're topically related (so cross-site
questions make sense), text-rich (so chunking actually produces multiple
chunks, not just one), and stable/public (no login, no aggressive anti-bot
protection).

If either of these happens to be unavailable or blocked at test time, an
acceptable fallback pair is:
- `https://www.python.org`
- `https://www.djangoproject.com`

---

## Step-by-Step Verification Procedure

### Step 1 — Confirm environment
```bash
python -c "import streamlit, selenium, bs4, trafilatura, ollama, mysql.connector; print('imports OK')"
mysql -u root -p -e "SHOW DATABASES;" 2>&1 | grep site_compare
ollama list | grep -E "llama3.2|nomic-embed-text"
```
Expected: no import errors, `site_compare` database listed, both models
listed by `ollama list`.

### Step 2 — Test the scraper in isolation
```bash
python scraper.py
```
Input: `https://en.wikipedia.org/wiki/Artificial_intelligence`

Expected: `Blocked/verification page detected: False`, non-trivial
`Clean text length` (should be well over 1000 characters for a real
Wikipedia article), a screenshot saved under `data/screenshots/`.

### Step 3 — Test the full pipeline via the orchestrator
```bash
python orchestrator.py
```
Input:
```
https://en.wikipedia.org/wiki/Artificial_intelligence,https://en.wikipedia.org/wiki/Machine_learning
```

Expected: both sites show `[done]` with a chunk count greater than 1 for
each (since these are long articles), a `Comparison ID` printed at the
end. **Record this comparison_id for the next steps.**

If either site shows `[failed]`, capture the exact error message — this
is a genuine test failure and should be reported, not silently retried
with different URLs unless both recommended pairs fail.

### Step 4 — Verify data actually landed in MySQL
```bash
mysql -u root -p site_compare -e "SELECT COUNT(*) AS site_count FROM sites;"
mysql -u root -p site_compare -e "SELECT COUNT(*) AS chunk_count FROM chunks;"
```
Expected: `site_count` = 2, `chunk_count` > 2 (multiple chunks per site
given article length).

### Step 5 — Test retrieval in isolation
```bash
python retrieval.py
```
Enter the `comparison_id` from Step 3, then ask:
```
What is the difference between artificial intelligence and machine learning?
```
Expected: multiple chunks returned, sorted by similarity score, with the
top result(s) genuinely relevant to the question (not a random/unrelated
chunk).

### Step 6 — Test grounded Q&A with citations
```bash
python chat.py
```
Enter the same `comparison_id`. Ask two questions:

1. A genuinely answerable one, e.g.: `"How does machine learning relate to AI?"`
   Expected: a real answer citing at least one `[chunk_id]`, and the
   citation should be verifiable (appear under "Sources cited", not under
   "Unverified citations").

2. A question clearly NOT answerable from these two pages, e.g.:
   `"What is the capital of France?"`
   Expected: the model should respond with something equivalent to "I
   don't have that information from the sites analyzed" — NOT a
   confidently invented answer. This is the key hallucination-resistance
   check.

### Step 7 — UI startup test (AUTOMATED PORTION ONLY)

**Important scope note:** Claude Code operates through the terminal and
cannot click buttons, type into browser input fields, or interact with a
rendered Streamlit page the way a human does. Automated testing here is
limited to confirming the app *launches and initializes correctly* — it
is NOT a substitute for a human clicking through the actual interface.

Automated check:
```bash
streamlit run app.py --server.headless true &
sleep 8
curl -s http://localhost:8501 > /dev/null && echo "App responded on port 8501" || echo "App did not respond"
kill %1
```
Expected: "App responded on port 8501", and no Python tracebacks printed
to the terminal during startup (import errors, MySQL connection failures,
or missing environment variables would show up here).

**This confirms the app starts cleanly — it does NOT confirm that
clicking "Add site," "Compare," or asking a chat question actually works
correctly in the browser.** Since Steps 3–6 already directly test the
exact same functions that power those buttons (`orchestrator.run_comparison()`
and `chat.ask_question()`), a pass on Steps 3–6 is strong evidence the UI
buttons will work — but it is not a direct confirmation.

### Step 8 — Manual UI walkthrough (HUMAN REQUIRED, not automatable)

Claude Code should report that this step requires the user to verify by
hand, rather than attempting to simulate it:

1. Run `streamlit run app.py` normally (no headless flag) and open the
   browser tab that appears
2. Confirm the sidebar shows "MySQL connected + schema ready"
3. Enter the two test URLs, click "Compare," confirm both show green
   success messages
4. Ask both questions from Step 6 in the chat box
5. Confirm citations appear as an expandable "sources cited" section with
   real, matching chunk content displayed
6. Try the "➕ Add site" / "➖ Remove site" buttons to confirm they
   correctly add/remove input fields

---

## Pass/Fail Criteria Summary

The project should be considered **working** if:
- [ ] Both test sites scrape successfully (no false bot-block, no actual
      bot-block on these specific URLs)
- [ ] Chunks and embeddings are correctly stored in MySQL
- [ ] Retrieval returns genuinely relevant chunks for a real question
- [ ] The grounded answer correctly cites real, verifiable chunk IDs
- [ ] The "not answerable" test question correctly triggers a refusal
      rather than a fabricated answer
- [ ] The Streamlit UI starts cleanly with no errors on launch (Step 7)
- [ ] Manual walkthrough (Step 8) is explicitly flagged to the user as
      requiring their own verification, not marked "passed" by Claude Code
      on the user's behalf

Any step that fails should be reported with the exact error message or
unexpected output — do not silently work around failures by changing test
URLs or skipping verification steps.

---

## Explicitly Out of Scope for This Test

- Image analysis (`analyzers/image_analyzer.py`, image half of
  `analyzers/pdf_analyzer.py`) — paused, do not enable or test
- Multi-page crawling — not yet implemented, single-page scraping only
- PDF testing — not required for this verification pass (optional, text
  extraction only, no images)
- Deep faithfulness/paraphrase-accuracy verification beyond citation
  existence checking
- Session history browsing across multiple past comparisons
- Automated browser-UI interaction (button clicks, form input) — see
  Step 8, this requires manual human verification

---

## How to Run This With Claude Code

From this project's root folder, open a terminal and start Claude Code,
then give it a prompt referencing this file directly, for example:

```
claude
```

Then, inside the Claude Code session, prompt it with:

```
Read PROJECT.md in this directory and run through the verification
procedure step by step (Steps 1–7). Actually execute each command,
report the real output, and mark each step pass/fail against the
criteria listed. Do not skip steps or substitute different test URLs
unless both the primary and fallback URLs fail. For Step 8, do not
attempt to simulate it — just print the manual checklist for me to
follow myself in the browser.
```

Claude Code will then work through Steps 1–7 autonomously (checking
imports, starting Ollama if needed, pulling models, running each script,
querying MySQL, and confirming the Streamlit app launches cleanly),
report real command output at each step, and stop short of Step 8 with
a clear list of what to check by hand in the browser.

If any step fails, ask Claude Code directly, for example:

```
Step 3 failed with [paste the error]. Investigate the cause and propose
a fix.
```

