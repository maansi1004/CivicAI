"""
prompt_builder.py — Builds the prompts sent to Amazon Nova.

Kept separate from inference so prompts can be tuned without touching
the API-calling code.
"""

from civic_constants import CATEGORIES

_CATEGORY_LINES = {
    "pothole": "a hole or depression in a road surface",
    "road_damage": "cracked, broken or uneven road or footpath surface (not a distinct pothole)",
    "garbage": "accumulated waste, overflowing bins, litter or illegal dumping",
    "waterlogging": "standing or flooded water on roads or public areas",
    "drainage": "blocked, broken or overflowing drains, sewers or manholes",
    "streetlight": "broken, damaged, fallen or non-functional streetlights",
    "infrastructure": "damaged public property such as railings, benches, signs, walls, bus stops",
    "other": "a visible civic problem that fits none of the above",
    "unknown": "no civic issue is clearly visible, or the image is unclear",
}


def build_vision_prompt():
    category_text = "\n".join(
        f'- "{key}": {_CATEGORY_LINES[key]}' for key in CATEGORIES
    )
    return f"""You are an image analyst for a municipal civic complaint system.

Look at the photograph and describe ONLY what is clearly visible.
Do not guess about things you cannot see (cause, location, date, injuries,
exact measurements). If the image does not clearly show a civic issue,
use the category "unknown".

Choose exactly one category key:
{category_text}

Return ONLY a JSON object with this exact structure and no other text:
{{
  "category": "<one category key from the list>",
  "confidence": <number 0.0-1.0, how sure you are of the category>,
  "observed_issue": "<short phrase naming the visible problem>",
  "visual_description": "<1-2 factual sentences about what is visible>",
  "severity_indicators": {{
    "size": "small" | "medium" | "large" | "unknown",
    "extent": "localized" | "widespread" | "unknown",
    "safety_hazard": true | false,
    "immediate_danger": true | false,
    "blocks_access": true | false
  }}
}}

Guidance for severity_indicators:
- safety_hazard: the issue could plausibly injure people or damage vehicles.
- immediate_danger: an urgent hazard is visible right now (e.g. exposed live
  wires, an open manhole, deep flooding across a road, a fallen pole).
- blocks_access: the issue visibly blocks a road, lane, footpath or entrance.
"""


def build_description_prompt(analysis, severity, department, location=None):
    """
    Prompt for a formal complaint description.

    Location is included only when the citizen supplied one.
    """
    category_label = CATEGORIES.get(analysis.get("category"), "Civic issue")
    observed = analysis.get("observed_issue") or category_label
    visual = analysis.get("visual_description") or ""

    location_line = (
        f"- Location reported by the citizen: {location[:300]}"
        if location
        else "- Location: not provided (do NOT mention or invent any location)"
    )

    return f"""You write formal complaint descriptions for municipal officials.

Write a concise complaint description using ONLY these facts:
- Issue category: {category_label}
- Observed issue: {observed[:200]}
- What the photo shows: {visual[:600]}
- Assessed severity: {severity}
- Responsible department: {department}
{location_line}

Rules:
1. 2-4 sentences, plain text, no headings, bullet points or greetings.
2. Formal, neutral and factual. Do not exaggerate.
3. Do not invent measurements, dates, causes, injuries or locations.
4. Do not claim anyone inspected the site in person.
5. End with a request for the department to inspect and take action.
"""
