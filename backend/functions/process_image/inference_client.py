"""
inference_client.py — AI inference integration for CivicAI.

- classify_image(): Amazon Nova Lite vision (primary), optional YOLOv8
  endpoint as a second opinion when configured.
- generate_text(): Amazon Nova Micro complaint description.

Every function returns None when AI is unavailable (no access, throttling,
quota, region, timeout, invalid output). The caller then uses the labelled
fallback in vision_fallback.py — AI results are never fabricated here.
"""

import json
import logging
import math
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from botocore.exceptions import BotoCoreError, ClientError

from aws_utils import bedrock_client
from civic_constants import (
    CATEGORIES,
    SOURCE_AI_VISION,
    SOURCE_YOLO,
    normalize_category,
)
from config import (
    AI_ENABLED,
    MAX_AI_IMAGE_SIZE,
    NOVA_TEXT_MODEL_ID,
    NOVA_VISION_MODEL_ID,
    YOLO_ENDPOINT,
    YOLO_TIMEOUT,
)
from prompt_builder import build_vision_prompt

logger = logging.getLogger(__name__)

# Bedrock Converse image formats.
CONVERSE_FORMATS = {
    "image/jpeg": "jpeg",
    "image/png": "png",
    "image/webp": "webp",
}

_SIZES = {"small", "medium", "large", "unknown"}
_EXTENTS = {"localized", "widespread", "unknown"}


# --------------------------------------------------
# Output validation
# --------------------------------------------------

def _extract_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        raise ValueError("No JSON object in model output")
    return json.loads(match.group(0))


def _clean_text(value, limit):
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]


def validate_vision_output(raw):
    """
    Validate and normalise the model's structured output.
    Raises ValueError if the output cannot be trusted.
    """
    if not isinstance(raw, dict):
        raise ValueError("Model output is not an object")

    raw_category = raw.get("category")
    category = normalize_category(raw_category)
    if category == "unknown" and str(raw_category).strip().lower() not in ("unknown", ""):
        # Model invented a category we do not support.
        category = "other"

    try:
        confidence = float(raw.get("confidence"))
    except (TypeError, ValueError):
        raise ValueError("Confidence is not a number")
    if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
        raise ValueError("Confidence outside 0-1")

    indicators = raw.get("severity_indicators") or {}
    if not isinstance(indicators, dict):
        indicators = {}

    size = str(indicators.get("size", "unknown")).lower()
    extent = str(indicators.get("extent", "unknown")).lower()

    return {
        "category": category,
        "confidence": round(confidence, 3),
        "observed_issue": _clean_text(raw.get("observed_issue"), 200),
        "visual_description": _clean_text(raw.get("visual_description"), 600),
        "severity_indicators": {
            "size": size if size in _SIZES else "unknown",
            "extent": extent if extent in _EXTENTS else "unknown",
            "safety_hazard": indicators.get("safety_hazard") is True,
            "immediate_danger": indicators.get("immediate_danger") is True,
            "blocks_access": indicators.get("blocks_access") is True,
        },
    }


def _response_text(response):
    blocks = response.get("output", {}).get("message", {}).get("content", [])
    return " ".join(b["text"] for b in blocks if "text" in b).strip()


# --------------------------------------------------
# Nova Lite vision
# --------------------------------------------------

def classify_with_nova(image_bytes, content_type):
    """Return a validated analysis dict, or None."""
    if not AI_ENABLED:
        logger.info("AI disabled by configuration")
        return None

    image_format = CONVERSE_FORMATS.get(content_type)
    if image_format is None:
        logger.warning("Content type %s not supported by Nova", content_type)
        return None
    if len(image_bytes) > MAX_AI_IMAGE_SIZE:
        logger.warning("Image too large for Bedrock (%d bytes)", len(image_bytes))
        return None

    try:
        response = bedrock_client.converse(
            modelId=NOVA_VISION_MODEL_ID,
            messages=[{
                "role": "user",
                "content": [
                    {"image": {"format": image_format, "source": {"bytes": image_bytes}}},
                    {"text": build_vision_prompt()},
                ],
            }],
            inferenceConfig={"temperature": 0.0, "maxTokens": 400},
        )
        result = validate_vision_output(_extract_json(_response_text(response)))
        result["source"] = SOURCE_AI_VISION
        result["model_id"] = NOVA_VISION_MODEL_ID
        logger.info(
            "Nova classification: %s (%.2f)", result["category"], result["confidence"]
        )
        return result

    except (ClientError, BotoCoreError) as exc:
        # AccessDenied (model access not granted), Throttling, region issues...
        code = getattr(exc, "response", {}).get("Error", {}).get("Code", type(exc).__name__)
        logger.warning("Nova vision unavailable: %s", code)
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        logger.warning("Nova returned invalid output: %s", exc)
    except Exception:
        logger.exception("Unexpected Nova vision error")
    return None


# --------------------------------------------------
# Optional YOLOv8 endpoint
# --------------------------------------------------

def classify_with_yolo(bucket, key):
    """
    Call an optional YOLO HTTP endpoint that returns
    {"category": "...", "confidence": 0.0-1.0}. Returns None if disabled/failed.
    """
    if not YOLO_ENDPOINT:
        return None
    try:
        request = Request(
            YOLO_ENDPOINT,
            data=json.dumps({"bucket": bucket, "key": key}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=YOLO_TIMEOUT) as response:
            raw = json.loads(response.read().decode("utf-8"))

        category = normalize_category(raw.get("category"))
        confidence = float(raw.get("confidence"))
        if category == "unknown" or not 0.0 <= confidence <= 1.0:
            return None
        return {
            "category": category,
            "confidence": round(confidence, 3),
            "observed_issue": CATEGORIES[category],
            "visual_description": "",
            "severity_indicators": {
                "size": "unknown",
                "extent": "unknown",
                "safety_hazard": False,
                "immediate_danger": False,
                "blocks_access": False,
            },
            "source": SOURCE_YOLO,
            "model_id": "yolov8",
        }
    except (HTTPError, URLError, TimeoutError, ValueError, TypeError) as exc:
        logger.warning("YOLO endpoint unavailable: %s", exc)
    except Exception:
        logger.exception("Unexpected YOLO error")
    return None


# --------------------------------------------------
# Nova Micro text generation
# --------------------------------------------------

def generate_text(prompt, max_tokens=250):
    """Return generated text, or None if Bedrock is unavailable."""
    if not AI_ENABLED:
        return None
    try:
        response = bedrock_client.converse(
            modelId=NOVA_TEXT_MODEL_ID,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"temperature": 0.2, "maxTokens": max_tokens},
        )
        text = _clean_text(_response_text(response), 1500)
        return text or None
    except (ClientError, BotoCoreError) as exc:
        code = getattr(exc, "response", {}).get("Error", {}).get("Code", type(exc).__name__)
        logger.warning("Nova text unavailable: %s", code)
    except Exception:
        logger.exception("Unexpected Nova text error")
    return None
