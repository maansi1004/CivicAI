"""
rekognition_classifier.py — Amazon Rekognition image classifier for CivicAI.

Used when Amazon Bedrock (Nova Lite) is unavailable, e.g. on a new AWS
account that is still being verified or when Bedrock is throttled.

Rekognition DetectLabels returns generic labels ("Puddle", "Garbage",
"Street Light", ...). The configurable rules below map those labels to
CivicAI categories. The confidence stored is Rekognition's own score for
the label that decided the category — nothing is invented.

Results are labelled classification_source = "rekognition".
"""

import logging

from botocore.exceptions import BotoCoreError, ClientError

from aws_utils import rekognition_client
from civic_constants import SOURCE_REKOGNITION
from config import REKOGNITION_ENABLED, REKOGNITION_MIN_LABEL_CONFIDENCE

logger = logging.getLogger(__name__)

# --------------------------------------------------
# Label -> category rules (edit to tune behaviour)
# --------------------------------------------------
# The category whose matching label (name or alias, case-insensitive) has the
# highest Rekognition confidence wins.
CATEGORY_LABELS = {
    "pothole": ["Pothole"],
    "waterlogging": ["Flood", "Flooding", "Waterlogging", "Puddle"],
    "drainage": ["Manhole", "Sewer", "Drain", "Drainage", "Gutter", "Sewage",
                 "Storm Drain", "Drain Cover"],
    "garbage": ["Garbage", "Trash", "Litter", "Rubbish", "Waste", "Landfill", "Dump",
                "Dumpster", "Garbage Can", "Trash Can", "Bin", "Plastic Bag", "Garbage Bag"],
    "streetlight": ["Street Light", "Streetlight", "Lamp Post", "Lamppost", "Light Pole"],
    "road_damage": ["Crack", "Rubble", "Road Damage", "Asphalt Crack"],
    "infrastructure": ["Graffiti", "Vandalism", "Broken Glass", "Debris"],
}

# Road-surface context. On a road (and with no flood), some generic labels mean
# something more specific:
#   Puddle on a road -> water-filled pothole
#   Hole on a road   -> pothole
#   Crack on a road  -> road damage (already the default)
ROAD_SURFACE_LABELS = {"road", "tar", "tarmac", "asphalt", "pavement", "street", "highway",
                       "freeway", "lane", "zebra crossing", "crack"}

# If the deciding label has this many separate instances (bounding boxes),
# the problem is widespread (e.g. a road full of potholes).
WIDESPREAD_INSTANCE_COUNT = 3
ON_ROAD_OVERRIDES = {"puddle": "pothole", "hole": "pothole"}
FLOOD_LABELS = {"flood", "flooding", "waterlogging"}
APPLY_ROAD_RULES = True

# Labels that suggest a larger / more serious situation (feed severity rules).
WIDESPREAD_LABELS = {"flood", "flooding", "landfill"}
HAZARD_LABELS = {"flood", "flooding", "manhole", "rubble", "broken glass"}

_LOOKUP = {
    name.lower(): category
    for category, names in CATEGORY_LABELS.items()
    for name in names
}


def _names_of(label):
    """The label's own name plus its aliases (lower-case)."""
    names = [str(label.get("Name", "")).strip().lower()]
    names += [str(a.get("Name", "")).strip().lower() for a in label.get("Aliases", []) or []]
    return [n for n in names if n]


def map_labels(labels):
    """
    Map Rekognition labels to an analysis dict (without calling AWS).

    Args:
        labels: list of {"Name": str, "Confidence": float(0-100), "Aliases": [...]}.
    """
    all_names = {n for label in labels for n in _names_of(label)}
    road_surface = sorted(all_names & ROAD_SURFACE_LABELS)
    on_road = APPLY_ROAD_RULES and bool(road_surface) and not (all_names & FLOOD_LABELS)

    instances = {}   # label name -> number of bounding boxes Rekognition found
    for label in labels:
        instances[str(label.get("Name", "")).lower()] = len(label.get("Instances") or [])

    scores = {}   # category -> (confidence, deciding label, rule note)
    for label in labels:
        confidence = float(label.get("Confidence", 0.0)) / 100.0
        for name in _names_of(label):
            note = None
            if on_road and name in ON_ROAD_OVERRIDES:
                category = ON_ROAD_OVERRIDES[name]
                note = f"{label['Name']} on road surface ({', '.join(road_surface)})"
            else:
                category = _LOOKUP.get(name)
            if category and confidence > scores.get(category, (0.0, "", None))[0]:
                scores[category] = (confidence, label["Name"], note)

    top_labels = ", ".join(
        f"{l['Name']} ({float(l['Confidence']):.0f}%)" for l in labels[:6]
    )

    count = 0
    if scores:
        category, (confidence, deciding_label, note) = max(
            scores.items(), key=lambda kv: kv[1][0])
        count = instances.get(deciding_label.lower(), 0)
        observed = (f"Likely {category.replace('_', ' ')}: {note}" if note
                    else f"{deciding_label} detected")
        if count > 1:
            observed += f" ({count} instances)"
    else:
        category, confidence = "unknown", None   # no category -> no confidence
        observed = "No civic-issue label detected"
    widespread = bool(all_names & WIDESPREAD_LABELS) or count >= WIDESPREAD_INSTANCE_COUNT

    return {
        "category": category,
        "confidence": round(confidence, 3) if confidence is not None else None,
        "observed_issue": observed,
        "visual_description": (
            f"Labels detected by Amazon Rekognition: {top_labels}." if top_labels else ""
        ),
        "severity_indicators": {
            "size": "unknown",
            "extent": "widespread" if widespread else "unknown",
            "safety_hazard": bool(all_names & HAZARD_LABELS),
            "immediate_danger": False,
            "blocks_access": False,
        },
        "source": SOURCE_REKOGNITION,
        "model_id": "rekognition-detect-labels",
        "detected_labels": [
            {"name": l["Name"], "confidence": round(float(l["Confidence"]) / 100.0, 3)}
            for l in labels[:15]
        ],
    }


def classify_with_rekognition(bucket, key):
    """Return an analysis dict, or None if Rekognition is unavailable."""
    if not REKOGNITION_ENABLED:
        return None
    try:
        response = rekognition_client.detect_labels(
            Image={"S3Object": {"Bucket": bucket, "Name": key}},
            MaxLabels=100,   # busy street photos produce many vehicle/person labels
            MinConfidence=REKOGNITION_MIN_LABEL_CONFIDENCE,
        )
        labels = response.get("Labels", [])
        result = map_labels(labels)
        logger.info(
            "Rekognition classification: %s (%s) labels=%s",
            result["category"], result["confidence"],
            [f"{l['Name']}:{float(l['Confidence']):.0f}" for l in labels[:10]],
        )
        return result
    except (ClientError, BotoCoreError) as exc:
        code = getattr(exc, "response", {}).get("Error", {}).get("Code", type(exc).__name__)
        logger.warning("Rekognition unavailable: %s", code)
    except Exception:
        logger.exception("Unexpected Rekognition error")
    return None
