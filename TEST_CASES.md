# Site Compare — Bug Fix List (from TEST_CASES.md run)

## Instructions for Claude Code

Work through the fixes below **in the exact order listed** — they're
ordered by real-world severity, not by discovery order. For each fix:

1. Apply the change described
2. Re-run the specific test case(s) referenced to confirm the fix works
3. Also re-run any "regression check" tests listed, to confirm the fix
   didn't break something that was previously passing
4. Report PASS/FAIL for both the fix verification and the regression
   check before moving to the next item

If a fix genuinely can't be applied cleanly as described (e.g. it would
require a larger architectural change), stop, explain why, and propose
an alternative rather than forcing a fragile patch.

At the end, produce a final updated summary table in the same format as
the original test report, and a short list of anything still unresolved.

---

## FIX 1 (CRITICAL) — PDF image analysis bypasses the pause flag

**Bug (from test 9.3):** `analyzers/pdf_analyzer.py`'s `analyze_pdf()`
unconditionally calls `extract_pdf_images()` and `analyze_image()` for
every embedded image in a PDF, regardless of
`config.ENABLE_IMAGE_ANALYSIS`. This means any PDF with embedded images
triggers real, live, billed calls to the Gemini API with no way to
prevent it — a scope/consent violation, not just a quality bug.

**Fix:**
- In `analyzers/pdf_analyzer.py`, remove the top-level
  `from analyzers.image_analyzer import analyze_image` import.
- Wrap the entire image-extraction-and-analysis block inside
  `analyze_pdf()` in `if config.ENABLE_IMAGE_ANALYSIS:` — only import
  `analyze_image` and only call `extract_pdf_images()` /
  `analyze_image()` inside that conditional block.
- When the flag is `False`, `analyzed_images` should simply remain an
  empty list — no PDF image extraction or Gemini calls should happen at
  all, not even the extraction step.

**Verify:** Re-run test 9.3 against a real PDF with embedded images
(e.g. `rbi1.pdf` or similar). Confirm in the output/logs that no network
call to `generativelanguage.googleapis.com` occurs, and that
`analyze_pdf()` completes successfully with `images: []`.

**Regression check:** Re-run 9.1 (PDF with real text layer, no images)
to confirm text extraction/summarization still works unaffected.

---

## FIX 2 (HIGH) — Model cites `[1]` instead of a real chunk_id

**Bug (from tests 7.1 / 7.5):** Despite the prompt providing real
`chunk_id` examples, `llama3.2:3b` sometimes cites answers using
sequential numbers like `[1]`, `[2]` instead of the actual chunk ID
strings. This causes `verify_citations()` to correctly flag these as
unverified — but the underlying answer was actually well-grounded, so
this creates false-negative "unverified" warnings on good answers.

**Fix, two layers:**

1. **Strengthen the prompt** in `chat.py`'s `build_grounded_prompt()`:
   make the citation instruction more explicit and repeat it. For
   example, restructure the rules section to include something like:
   `"Citations MUST use the exact ID shown in brackets before each
   source below (e.g. [{chunks[0]['chunk_id']}]). NEVER use plain
   numbers like [1] or [2] as citations."` — with a second reminder
   placed right before the `QUESTION:` line as well, since models often
   weight instructions closer to the actual task more heavily.

2. **Add a defensive repair step** in `utils/citations.py`, following the
   same philosophy as `json-repair` elsewhere in this project: if
   `extract_citations()` finds citations that are pure integers (e.g.
   `"1"`, `"2"`) and their count is less than or equal to the number of
   chunks that were actually provided to the model, remap them
   positionally — citation `"1"` maps to the first chunk in the list
   that was given to the model, `"2"` to the second, etc. — before
   running verification. Only apply this remapping when the citations
   are ALL pure integers within valid range (don't guess-fix a mix of
   real IDs and stray numbers).

**Verify:** Re-run test 7.1 (`"How does machine learning relate to
AI?"`) at least 3 times (small models are non-deterministic — one clean
pass isn't enough evidence). Confirm citations now land in `citations`
(verified) rather than `unverified_citations` in every run, whether the
model uses real IDs or falls back to numbers (which the repair step
should now catch).

**Regression check:** Re-run 7.2 (unanswerable question) and 7.3
(ambiguous question) to confirm the prompt changes didn't break the
refusal behavior or produce different (worse) answers.

---

## FIX 3 (HIGH) — Bot-block detection misses Tesla-style and login-wall pages

**Bug (from tests 1.4 / 1.8):**
- Tesla's Akamai "Access Denied" block page isn't caught —
  `looks_like_bot_block()` only scans `clean_text`, and the word
  "Access Denied" appeared in the page `<title>`, not the body text
  extracted by trafilatura. There's also no "Reference #" pattern in the
  phrase list.
- LinkedIn's login wall isn't caught at all — no login-page signature
  exists in the current detection logic, so it gets treated as valid
  scraped content.

**Fix:**
- In `scraper.py`, update `looks_like_bot_block()` to accept and check
  the page `title` in addition to `clean_text` — pass `driver.title`
  into the function (or refactor `scrape_site()` to check both title and
  text together).
- Add these phrases to the block-detection list: `"access denied"`
  (checked against title too), `"reference #"`.
- Add a distinct login-wall heuristic: if the title contains patterns
  like `"sign in"`, `"log in"`, or `"login"` AND the body text is short
  and contains phrases like `"join now"`, `"continue with google"`,
  `"forgot password"` — flag as blocked. Be conservative here: don't
  flag on `"sign in"` alone, since that phrase can legitimately appear in
  normal page content (e.g. a footer link) — require the combination of
  title pattern + short text + at least one login-specific body phrase.

**Verify:** Re-run 1.4 (Tesla) and 1.8 (LinkedIn) — both should now
return `Blocked: True`.

**Regression check:** Re-run 1.1 (Wikipedia), 1.2 (Apple), and 1.3
(ChatGPT — should still correctly show `Blocked: True`) to confirm no
false positives were introduced on legitimate content, and that the
already-working ChatGPT detection still works.

---

## FIX 4 (MEDIUM) — Unhandled connection error during live query embedding

**Bug (from test 4.4):** `embed()` in `retrieval.py` raises an uncaught
`ConnectionError` if Ollama is unreachable. Document-time embedding
(inside `orchestrator.py`) is already wrapped in try/except and degrades
gracefully — but query-time embedding (inside
`retrieve_relevant_chunks()` and `chat.ask_question()`) has no equivalent
guard, meaning an Ollama outage during a live question would crash
uncaught instead of showing a clean error in the UI.

**Fix:**
- In `retrieval.py`'s `retrieve_relevant_chunks()`, wrap the
  `embed(question, task="query")` call in try/except. On failure, return
  an empty list (consistent with the existing "no chunks found" path) —
  or better, raise a custom, clearly-named exception (e.g.
  `OllamaUnavailableError`) that `chat.py` can catch specifically.
- In `chat.py`'s `ask_question()`, catch that exception and return a
  clean dict matching the existing response shape, e.g.:
  `{"answer": "Could not reach the local AI model — please confirm
  Ollama is running.", "citations": [], "unverified_citations": []}`
  instead of letting the exception propagate.
- In `app.py`, confirm the chat interface displays this message
  normally in the chat bubble (it should, if `ask_question()` always
  returns the same dict shape) rather than showing a Streamlit crash
  screen.

**Verify:** Stop Ollama, ask a question through `chat.py` directly.
Confirm a clean, readable message is returned — no raw traceback.
Restart Ollama afterward and confirm normal operation resumes.

**Regression check:** Re-run 7.1 and 7.2 with Ollama running normally to
confirm the new try/except doesn't swallow or alter successful responses.

---

## FIX 5 (LOW / OPTIONAL — apply only if the above all succeed cleanly)

**Gap (from test 7.4):** `verify_citations()` can detect a *wrong*
citation but has no way to flag an answer with *zero* citations at all,
even when the answer sounds factual/grounded.

**Fix (optional, lower priority):** In `chat.py`'s `ask_question()`,
after getting the model's answer, check if `extract_citations()` returned
an empty list. If so, add a new field to the returned dict, e.g.
`"no_citations_warning": True`, and have `app.py` display a mild warning
("This answer may not be fully grounded — no sources were cited") when
that field is present. Do not block or replace the answer — just
surface the signal to the user.

**Verify:** Re-run 7.4's follow-up question flow and confirm the
no-citation case is now visibly flagged in the output.

**Regression check:** Re-run 7.1, 7.2, 7.3 to confirm properly-cited
answers do NOT trigger this warning (no false positives).

---

## Final Step

After all fixes (or as many as could be safely applied) are done, run:

- The full STAGE 1 test set again (1.1–1.8)
- The full STAGE 7 test set again (7.1–7.5)
- Test 9.3 one more time

Then produce a final summary table in the same format as the original
report, plus a short "still unresolved" list for anything that couldn't
be fixed cleanly (e.g. 5.2/10.2's sudo-blocked MySQL-down tests remain
untestable — that's expected and fine, not a new problem).