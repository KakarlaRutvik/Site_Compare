"""
analyzers/image_analyzer.py — analyzes images using the Gemini API.
Takes local image paths (already downloaded by scraper.py) and returns
structured descriptions. This is the cloud half of the hybrid pipeline.
"""
import os
import json
import re
from PIL import Image
from google import genai
from dotenv import load_dotenv
from json_repair import repair_json

import config

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise EnvironmentError("GEMINI_API_KEY not found in .env")

client = genai.Client(api_key=api_key)


ANALYSIS_PROMPT = """Look at this image from a website and respond with ONLY valid JSON,
no markdown fences, no extra text, in exactly this shape:

{
  "description": "one or two sentence description of what the image actually shows",
  "category": "one of: product photo, logo, screenshot, chart/infographic, people/team, banner/hero, icon, other",
  "detected_text": "any readable text visible in the image, or empty string if none"
}
"""


def extract_json_block(raw: str) -> str:
    idx = raw.find("{")
    return raw[idx:] if idx != -1 else raw


def analyze_image(image_path: str) -> dict:
    """
    Sends a single local image file to Gemini for analysis.
    Returns a dict with description, category, detected_text.
    Never raises — failures are returned as an error field so one bad
    image doesn't crash a whole site's analysis.
    """
    raw = None
    try:
        image = Image.open(image_path).convert("RGB")

        response = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=[ANALYSIS_PROMPT, image],
        )
        raw = response.text.strip()

        if raw.startswith("```"):
            raw = raw.strip("`")
            raw = raw.replace("json", "", 1).strip()

        raw = extract_json_block(raw)

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            repaired = repair_json(raw)
            parsed = json.loads(repaired)

        return {
            "description": parsed.get("description", ""),
            "category": parsed.get("category", "other"),
            "detected_text": parsed.get("detected_text", ""),
        }

    except Exception as e:
        return {
            "description": "",
            "category": "unknown",
            "detected_text": "",
            "error": f"image analysis failed: {e}",
        }


def analyze_site_images(images: list[dict]) -> list[dict]:
    """
    Takes the list of image dicts produced by scraper.py's
    download_and_filter_images() — each with local_path, src, alt, etc. —
    and returns the same list with an added "analysis" key per image.
    Partial failures don't stop the rest of the batch.
    """
    results = []
    for item in images:
        analysis = analyze_image(item["local_path"])
        results.append({
            **item,
            "analysis": analysis,
        })
    return results


# ---------------------------------------------------------------------------
# Manual test — run this file directly to check image analysis works
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    test_path = input("Enter path to a local image file to test: ").strip()

    if not os.path.exists(test_path):
        print(f"File not found: {test_path}")
    else:
        result = analyze_image(test_path)
        print(json.dumps(result, indent=2))