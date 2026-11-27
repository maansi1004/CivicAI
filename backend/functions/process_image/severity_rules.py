"""
severity_rules.py — Configurable rule-based severity engine.

Severity is derived from the issue category and the visible
characteristics reported by the vision model (size, extent, safety
hazard, immediate danger, blocked access) — NOT from model confidence.

To tune behaviour, edit BASE_SEVERITY and the RULES list below.
"""

from civic_constants import SEVERITY_LEVELS, SEVERITY_UNASSESSED

# Starting level for each category before indicators are applied.
BASE_SEVERITY = {
    "pothole": "Medium",
    "road_damage": "Low",
    "garbage": "Low",
    "waterlogging": "Medium",
    "drainage": "Medium",
    "streetlight": "Medium",
    "infrastructure": "Low",
    "other": "Low",
}

# Each rule: (description, predicate(indicators) -> bool, action)
# action is ("raise", n) / ("lower", n) / ("at_least", level)
RULES = [
    ("Large visible size",
     lambda i: i.get("size") == "large", ("raise", 1)),
    ("Widespread extent",
     lambda i: i.get("extent") == "widespread", ("raise", 1)),
    ("Small, localized issue",
     lambda i: i.get("size") == "small" and i.get("extent") == "localized", ("lower", 1)),
    ("Blocks road, lane or footpath",
     lambda i: i.get("blocks_access") is True, ("raise", 1)),
    ("Visible safety hazard",
     lambda i: i.get("safety_hazard") is True, ("at_least", "High")),
    ("Immediate danger visible",
     lambda i: i.get("immediate_danger") is True, ("at_least", "Critical")),
]


def _index(level):
    return SEVERITY_LEVELS.index(level)


def calculate_severity(category, indicators, classified):
    """
    Args:
        category: normalised category key.
        indicators: severity_indicators dict from the analysis.
        classified: True only if a model produced a trusted classification.

    Returns:
        (severity, reasons) — severity is one of SEVERITY_LEVELS or
        "Unassessed"; reasons is a list of the rules that fired.
    """
    if not classified or category in (None, "unknown") or category not in BASE_SEVERITY:
        return SEVERITY_UNASSESSED, ["No trusted classification; manual review required"]

    indicators = indicators or {}
    level = _index(BASE_SEVERITY[category])
    reasons = [f"Base severity for {category}: {BASE_SEVERITY[category]}"]

    for description, predicate, (action, value) in RULES:
        if not predicate(indicators):
            continue
        if action == "raise":
            level += value
        elif action == "lower":
            level -= value
        elif action == "at_least":
            level = max(level, _index(value))
        reasons.append(description)

    level = max(0, min(level, len(SEVERITY_LEVELS) - 1))
    return SEVERITY_LEVELS[level], reasons
