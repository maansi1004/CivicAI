"""
priority_calculator.py — Rule-based complaint priority (0-100).

Pure function: no AI calls and no database access. Inputs are the
already-computed severity, category and safety indicators.
"""

SEVERITY_POINTS = {
    "Critical": 80,
    "High": 60,
    "Medium": 40,
    "Low": 20,
    "Unassessed": 35,   # needs a human look; not buried at the bottom
}

CATEGORY_POINTS = {
    "waterlogging": 10,
    "pothole": 10,
    "drainage": 8,
    "streetlight": 8,
    "road_damage": 6,
    "infrastructure": 6,
    "garbage": 5,
    "other": 3,
    "unknown": 0,
}

INDICATOR_POINTS = {
    "safety_hazard": 8,
    "immediate_danger": 10,
    "blocks_access": 5,
}

PRIORITY_LEVELS = [   # (minimum score, label)
    (80, "Urgent"),
    (60, "High"),
    (40, "Normal"),
    (0, "Low"),
]


def calculate_priority(severity, category, indicators=None):
    """Return (score, level)."""
    indicators = indicators or {}
    score = SEVERITY_POINTS.get(severity, 35) + CATEGORY_POINTS.get(category, 0)
    for name, points in INDICATOR_POINTS.items():
        if indicators.get(name) is True:
            score += points
    score = max(0, min(100, int(score)))
    level = next(label for minimum, label in PRIORITY_LEVELS if score >= minimum)
    return score, level
