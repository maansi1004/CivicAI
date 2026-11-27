"""
civic_constants.py — Single source of truth for CivicAI vocabularies.

Shipped to every Lambda as the CivicAI shared layer.
Edit the values here (and src/constants/civic.js in the frontend)
to change categories, statuses or severity levels.
"""

# --------------------------------------------------
# Issue categories (stored in DynamoDB as the key, e.g. "pothole")
# --------------------------------------------------

CATEGORIES = {
    "pothole": "Pothole",
    "road_damage": "Road damage",
    "garbage": "Garbage accumulation",
    "waterlogging": "Waterlogging",
    "drainage": "Drainage issue",
    "streetlight": "Broken streetlight",
    "infrastructure": "Damaged public infrastructure",
    "other": "Other civic issue",
    "unknown": "Unclassified",
}

# Words a model (or YOLO class name) might return, mapped to our keys.
CATEGORY_ALIASES = {
    "pothole": "pothole",
    "potholes": "pothole",
    "road_damage": "road_damage",
    "road damage": "road_damage",
    "damaged road": "road_damage",
    "crack": "road_damage",
    "garbage": "garbage",
    "garbage accumulation": "garbage",
    "trash": "garbage",
    "waste": "garbage",
    "litter": "garbage",
    "waterlogging": "waterlogging",
    "water logging": "waterlogging",
    "water": "waterlogging",
    "flooding": "waterlogging",
    "drainage": "drainage",
    "drainage issue": "drainage",
    "drainage blockage": "drainage",
    "sewage": "drainage",
    "streetlight": "streetlight",
    "street light": "streetlight",
    "broken streetlight": "streetlight",
    "broken_streetlight": "streetlight",
    "infrastructure": "infrastructure",
    "damaged public infrastructure": "infrastructure",
    "other": "other",
    "unknown": "unknown",
}


def normalize_category(value):
    """Map any category string to a known key; unrecognised -> 'unknown'."""
    if not isinstance(value, str):
        return "unknown"
    cleaned = value.strip().lower().replace("-", " ")
    if cleaned in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[cleaned]
    cleaned = cleaned.replace(" ", "_")
    return cleaned if cleaned in CATEGORIES else "unknown"


# --------------------------------------------------
# Severity
# --------------------------------------------------

SEVERITY_LEVELS = ["Low", "Medium", "High", "Critical"]

# Used when no trustworthy classification exists.
SEVERITY_UNASSESSED = "Unassessed"


# --------------------------------------------------
# Complaint status workflow
# --------------------------------------------------

STATUS_PENDING = "Pending"
STATUS_UNDER_REVIEW = "Under Review"
STATUS_IN_PROGRESS = "In Progress"
STATUS_RESOLVED = "Resolved"
STATUS_REJECTED = "Rejected"

STATUSES = [
    STATUS_PENDING,
    STATUS_UNDER_REVIEW,
    STATUS_IN_PROGRESS,
    STATUS_RESOLVED,
    STATUS_REJECTED,
]

# Which status changes an administrator may make.
# Resolved/Rejected can be reopened to Under Review.
STATUS_TRANSITIONS = {
    STATUS_PENDING: [STATUS_UNDER_REVIEW, STATUS_IN_PROGRESS, STATUS_REJECTED],
    STATUS_UNDER_REVIEW: [STATUS_IN_PROGRESS, STATUS_RESOLVED, STATUS_REJECTED],
    STATUS_IN_PROGRESS: [STATUS_UNDER_REVIEW, STATUS_RESOLVED, STATUS_REJECTED],
    STATUS_RESOLVED: [STATUS_UNDER_REVIEW],
    STATUS_REJECTED: [STATUS_UNDER_REVIEW],
}


# --------------------------------------------------
# Result provenance labels (spec section 9)
# --------------------------------------------------

SOURCE_AI_VISION = "ai_vision"        # Amazon Nova Lite
SOURCE_YOLO = "yolo_model"            # optional YOLOv8 endpoint
SOURCE_REKOGNITION = "rekognition"    # Amazon Rekognition DetectLabels
SOURCE_FALLBACK = "fallback"          # no AI result; needs manual review
SOURCE_RULES = "rules"                # rule-based modules
SOURCE_AI_TEXT = "ai_text"            # Amazon Nova Micro
SOURCE_TEMPLATE = "template"          # template description
