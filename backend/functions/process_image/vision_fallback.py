"""
vision_fallback.py — Non-AI fallback used when AI inference is unavailable.

The fallback NEVER pretends to have analysed the image:
- category is "unknown", confidence is None (not fabricated),
- source is labelled "fallback",
- the complaint is flagged for manual review,
- the description is a clearly worded template.
"""

from civic_constants import SOURCE_FALLBACK

# Grammatical opening phrase for each category in template descriptions.
ISSUE_PHRASES = {
    "pothole": "A pothole",
    "road_damage": "Road surface damage",
    "garbage": "Garbage accumulation",
    "waterlogging": "Waterlogging",
    "drainage": "A drainage problem",
    "streetlight": "A broken or non-functional streetlight",
    "infrastructure": "Damage to public infrastructure",
    "other": "A civic issue",
}


def fallback_analysis(reason):
    return {
        "category": "unknown",
        "confidence": None,
        "observed_issue": "",
        "visual_description": "",
        "severity_indicators": {
            "size": "unknown",
            "extent": "unknown",
            "safety_hazard": False,
            "immediate_danger": False,
            "blocks_access": False,
        },
        "source": SOURCE_FALLBACK,
        "model_id": None,
        "fallback_reason": reason,
    }


def template_description(analysis, severity, department, location=None):
    """Template description; wording depends on whether AI classified it."""
    category = analysis.get("category", "unknown")
    where = f" at {location}" if location else ""

    if category == "unknown":
        return (
            f"A civic issue has been reported{where} with a supporting photograph. "
            "Automated image analysis was not available or not conclusive, so the "
            "issue type and severity have not been assessed. "
            f"The {department} is requested to review the photograph and take "
            "appropriate action."
        )

    phrase = ISSUE_PHRASES.get(category, "A civic issue")
    observed = analysis.get("visual_description")
    observed_text = f" {observed}" if observed else ""
    return (
        f"{phrase} has been reported{where}.{observed_text} "
        f"The issue has been assessed as {severity.lower()} severity. "
        f"The {department} is requested to inspect the site and take "
        "appropriate action."
    )
