"""
department_mapper.py — Configurable category -> department mapping.
"""

DEPARTMENT_MAP = {
    "pothole": "Roads Department",
    "road_damage": "Roads Department",
    "garbage": "Sanitation Department",
    "streetlight": "Electrical Department",
    "waterlogging": "Drainage Department",
    "drainage": "Drainage Department",
    "infrastructure": "Public Works Department",
}

# Used for "other" / "unknown" or any unmapped category.
FALLBACK_DEPARTMENT = "Municipal Grievance Cell"


def get_department(category):
    if not isinstance(category, str):
        return FALLBACK_DEPARTMENT
    return DEPARTMENT_MAP.get(category.strip().lower(), FALLBACK_DEPARTMENT)
