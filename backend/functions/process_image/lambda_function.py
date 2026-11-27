"""
CivicAI — S3-triggered image processing Lambda (process_image).

Trigger:  S3 ObjectCreated:* on prefix "complaints/"
Key:      complaints/{cognito_user_id}/{incident_id}.{jpg|jpeg|png|webp}

Pipeline:
    1. Parse + validate the S3 key           (malformed -> log and skip)
    2. Idempotency check                     (duplicate event -> skip)
    3. Validate the image                    (invalid -> "Rejected" record)
    4. AI classification (Nova Lite -> Rekognition -> YOLO; else labelled fallback)
    5. Rule-based severity
    6. Department mapping
    7. Complaint description (Nova Micro / template)
    8. Rule-based priority
    9. Conditional write to DynamoDB
   10. Optional SES notification

Transient AWS errors are re-raised so S3's async invocation retries;
permanent problems (bad key, bad image) are recorded and not retried.
"""

import json
import logging
import math
import os
import re
import urllib.parse
from datetime import datetime, timezone
from decimal import Decimal

from botocore.exceptions import ClientError

from aws_utils import dynamodb_resource, s3_client, ses_client
from civic_constants import (
    CATEGORIES,
    SEVERITY_UNASSESSED,
    SOURCE_AI_TEXT,
    SOURCE_FALLBACK,
    SOURCE_RULES,
    SOURCE_TEMPLATE,
    STATUS_PENDING,
    STATUS_REJECTED,
)
from config import (
    BUCKET_NAME,
    MAX_IMAGE_SIZE,
    MIN_CONFIDENCE,
    REGION,
    SES_ADMIN_EMAIL,
    SES_SOURCE_EMAIL,
    TABLE_NAME,
)
from department_mapper import get_department
from inference_client import classify_with_nova, classify_with_yolo, generate_text
from rekognition_classifier import classify_with_rekognition
from priority_calculator import calculate_priority
from prompt_builder import build_description_prompt
from severity_rules import calculate_severity
from vision_fallback import fallback_analysis, template_description

logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

table = dynamodb_resource.Table(TABLE_NAME)

EXTENSION_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

_UUID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
_USER_ID = re.compile(r"^[A-Za-z0-9-]{1,128}$")


class InvalidImageError(Exception):
    """Permanent problem with the uploaded file (do not retry)."""


class TableConfigurationError(Exception):
    """The Lambda is pointed at a table whose key schema is not incident_id."""


def log_event(event_name, level=logging.INFO, **fields):
    logger.log(level, json.dumps({"event": event_name, **fields}, default=str))


# --------------------------------------------------
# DynamoDB key-schema diagnostics
# --------------------------------------------------
# "ValidationException: Missing the key X in the item" means the table the
# request actually reached has a partition key named X that the item does
# not contain. The item always contains incident_id, so the request is
# reaching a table with a different key schema — most often a same-named
# table in another region (REGION env var) or a different TABLE_NAME.
# We log the real table ARN + key schema once per cold start so this is
# visible in CloudWatch, and fail with a clear message.

_key_names = None


def get_table_key_names():
    global _key_names
    if _key_names is not None:
        return _key_names
    try:
        key_schema = table.key_schema  # triggers DescribeTable
        _key_names = [k["AttributeName"] for k in key_schema]
        log_event(
            "dynamodb_table_metadata",
            region=REGION,
            table_name=TABLE_NAME,
            table_arn=table.table_arn,
            key_schema=key_schema,
        )
    except ClientError as exc:
        log_event(
            "dynamodb_describe_failed",
            logging.WARNING,
            region=REGION,
            table_name=TABLE_NAME,
            error=exc.response.get("Error", {}).get("Code"),
            hint="Grant dynamodb:DescribeTable to see the key schema in logs",
        )
        _key_names = ["incident_id"]
    return _key_names


def check_item_keys(item):
    key_names = get_table_key_names()
    if key_names != ["incident_id"]:
        raise TableConfigurationError(
            f"Table '{TABLE_NAME}' in region '{REGION}' has key schema {key_names}, "
            "expected ['incident_id']. Check the REGION and TABLE_NAME environment "
            "variables of this Lambda."
        )
    missing = [k for k in key_names if not item.get(k)]
    if missing:
        raise TableConfigurationError(f"Item is missing key attribute(s): {missing}")


# --------------------------------------------------
# Helpers
# --------------------------------------------------

def to_dynamo(value):
    """Convert floats to Decimal and drop None values (DynamoDB-safe)."""
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: to_dynamo(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [to_dynamo(v) for v in value if v is not None]
    return value


def now_iso():
    return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------
# 1. S3 key parsing
# --------------------------------------------------

def extract_s3_metadata(record):
    s3_data = record["s3"]
    bucket = s3_data["bucket"]["name"]
    key = urllib.parse.unquote_plus(s3_data["object"]["key"])

    if bucket != BUCKET_NAME:
        raise ValueError(f"Unexpected bucket {bucket}")

    parts = key.split("/")
    if len(parts) != 3 or parts[0] != "complaints":
        raise ValueError("Key is not complaints/{user_id}/{incident_id}.{ext}")

    user_id, filename = parts[1], parts[2]
    if not _USER_ID.match(user_id):
        raise ValueError("Invalid user id in key")

    incident_id, extension = os.path.splitext(filename)
    extension = extension.lower()
    if extension not in EXTENSION_CONTENT_TYPES:
        raise ValueError("Unsupported extension")
    if not _UUID.match(incident_id):
        raise ValueError("Incident id is not a UUID")

    return bucket, key, user_id, incident_id, extension


# --------------------------------------------------
# 2. Idempotency
# --------------------------------------------------

def complaint_exists(incident_id):
    response = table.get_item(
        Key={"incident_id": incident_id},
        ProjectionExpression="incident_id",
    )
    return "Item" in response


# --------------------------------------------------
# 3. Image validation
# --------------------------------------------------

def _matches_signature(header, content_type):
    if content_type == "image/jpeg":
        return header[:3] == b"\xff\xd8\xff"
    if content_type == "image/png":
        return header[:8] == b"\x89PNG\r\n\x1a\n"
    if content_type == "image/webp":
        return header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False


def validate_image(bucket, key, extension):
    """Return (image_bytes, content_type, size) or raise InvalidImageError."""
    try:
        head = s3_client.head_object(Bucket=bucket, Key=key)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
            raise InvalidImageError("Uploaded object no longer exists")
        raise

    content_type = (head.get("ContentType") or "").lower()
    size = int(head.get("ContentLength", 0))

    if content_type != EXTENSION_CONTENT_TYPES[extension]:
        raise InvalidImageError("File extension and content type do not match")
    if size <= 0:
        raise InvalidImageError("Uploaded image is empty")
    if size > MAX_IMAGE_SIZE:
        raise InvalidImageError("Uploaded image exceeds the size limit")

    image_bytes = s3_client.get_object(Bucket=bucket, Key=key)["Body"].read()

    if not _matches_signature(image_bytes[:16], content_type):
        raise InvalidImageError("File content is not a readable image of the declared type")

    return image_bytes, content_type, size


# --------------------------------------------------
# 4. Classification
# --------------------------------------------------

def classify(bucket, key, image_bytes, content_type):
    """
    Returns (analysis, classified). classified is True only when a model
    produced a confident, supported category.
    """
    # Order: Bedrock Nova Lite -> Amazon Rekognition -> optional YOLO.
    analysis = classify_with_nova(image_bytes, content_type)
    if analysis is None:
        analysis = classify_with_rekognition(bucket, key)
    if analysis is None:
        analysis = classify_with_yolo(bucket, key)
    if analysis is None:
        return fallback_analysis("AI inference unavailable"), False

    if analysis["category"] == "unknown":
        analysis["needs_review_reason"] = "AI did not recognise a civic issue in the photo"
        return analysis, False

    if analysis["confidence"] < MIN_CONFIDENCE:
        # Keep the model's guess, but do not act on it.
        analysis["suggested_category"] = analysis["category"]
        analysis["category"] = "unknown"
        analysis["needs_review_reason"] = (
            f"Low model confidence ({analysis['confidence']:.2f} < {MIN_CONFIDENCE})"
        )
        return analysis, False

    return analysis, True


# --------------------------------------------------
# 7. Description
# --------------------------------------------------

def generate_description(analysis, severity, department, classified):
    if classified:
        text = generate_text(build_description_prompt(analysis, severity, department))
        if text:
            return text, SOURCE_AI_TEXT
    return template_description(analysis, severity, department), SOURCE_TEMPLATE


# --------------------------------------------------
# 9. Persistence
# --------------------------------------------------

def save_complaint(item):
    """Conditional create. Returns False on a duplicate event."""
    item = to_dynamo(item)
    check_item_keys(item)
    log_event("dynamodb_put", incident_id=item["incident_id"], fields=sorted(item))
    try:
        table.put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(incident_id)",
        )
        return True
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            log_event("duplicate_event_ignored", incident_id=item["incident_id"])
            return False
        log_event(
            "dynamodb_put_failed",
            logging.ERROR,
            incident_id=item["incident_id"],
            region=REGION,
            table_name=TABLE_NAME,
            error=exc.response.get("Error", {}),
        )
        raise


def base_record(incident_id, user_id, bucket, key, timestamp):
    return {
        "incident_id": incident_id,
        "user_id": user_id,
        "bucket": bucket,
        "s3_key": key,
        "timestamp": timestamp,
        "updated_at": timestamp,
    }


def save_rejected(incident_id, user_id, bucket, key, reason):
    timestamp = now_iso()
    record = {
        **base_record(incident_id, user_id, bucket, key, timestamp),
        "status": STATUS_REJECTED,
        "rejection_reason": reason,
        "category": "unknown",
        "severity": SEVERITY_UNASSESSED,
        "department": get_department("unknown"),
        "description": f"The uploaded file could not be processed: {reason}.",
        "description_source": SOURCE_TEMPLATE,
        "classification_source": SOURCE_FALLBACK,
        "priorityScore": 0,
        "priority_level": "Low",
        "needs_review": False,
        "status_history": [{
            "status": STATUS_REJECTED,
            "timestamp": timestamp,
            "by": "system",
            "note": reason,
        }],
    }
    save_complaint(record)


# --------------------------------------------------
# 10. Notification
# --------------------------------------------------

def notify_admin(record):
    if not SES_SOURCE_EMAIL or not SES_ADMIN_EMAIL:
        return
    body = (
        "A new civic complaint has been processed.\n\n"
        f"Complaint ID: {record['incident_id']}\n"
        f"Category: {CATEGORIES.get(record['category'], record['category'])}\n"
        f"Severity: {record['severity']}\n"
        f"Priority: {record['priorityScore']} ({record['priority_level']})\n"
        f"Department: {record['department']}\n"
        f"Classification source: {record['classification_source']}\n\n"
        f"{record['description']}\n"
    )
    try:
        ses_client.send_email(
            Source=SES_SOURCE_EMAIL,
            Destination={"ToAddresses": [SES_ADMIN_EMAIL]},
            Message={
                "Subject": {"Data": f"New CivicAI complaint {record['incident_id']}"},
                "Body": {"Text": {"Data": body}},
            },
        )
    except Exception:
        # Notification failure must not fail the complaint.
        logger.exception("SES notification failed")


# --------------------------------------------------
# Record processing
# --------------------------------------------------

def process_record(record):
    try:
        bucket, key, user_id, incident_id, extension = extract_s3_metadata(record)
    except (KeyError, ValueError) as exc:
        log_event("s3_key_ignored", logging.WARNING, reason=str(exc))
        return {"status": "Ignored", "reason": str(exc)}

    log_event("processing_started", incident_id=incident_id, user_id=user_id)

    if complaint_exists(incident_id):
        log_event("duplicate_event_ignored", incident_id=incident_id)
        return {"status": "Duplicate", "incident_id": incident_id}

    try:
        image_bytes, content_type, size = validate_image(bucket, key, extension)
    except InvalidImageError as exc:
        log_event("image_rejected", logging.WARNING, incident_id=incident_id, reason=str(exc))
        save_rejected(incident_id, user_id, bucket, key, str(exc))
        return {"status": "Rejected", "incident_id": incident_id}

    analysis, classified = classify(bucket, key, image_bytes, content_type)
    category = analysis["category"]
    indicators = analysis.get("severity_indicators") or {}

    severity, severity_reasons = calculate_severity(category, indicators, classified)
    department = get_department(category)
    description, description_source = generate_description(
        analysis, severity, department, classified
    )
    priority_score, priority_level = calculate_priority(severity, category, indicators)

    timestamp = now_iso()
    complaint = {
        **base_record(incident_id, user_id, bucket, key, timestamp),
        "status": STATUS_PENDING,

        "category": category,
        "suggested_category": analysis.get("suggested_category"),
        "confidence": analysis.get("confidence"),
        "classification_source": analysis["source"],
        "model_id": analysis.get("model_id"),
        "observed_issue": analysis.get("observed_issue") or None,
        "visual_description": analysis.get("visual_description") or None,
        "severity_indicators": indicators,
        "detected_labels": analysis.get("detected_labels"),

        "severity": severity,
        "severity_source": SOURCE_RULES,
        "severity_reasons": severity_reasons,
        "department": department,

        "description": description,
        "description_source": description_source,

        "priorityScore": priority_score,
        "priority_level": priority_level,

        "needs_review": not classified,
        "needs_review_reason": analysis.get("needs_review_reason")
        or analysis.get("fallback_reason"),

        "image_content_type": content_type,
        "image_size": size,

        "status_history": [{
            "status": STATUS_PENDING,
            "timestamp": timestamp,
            "by": "system",
            "note": "Complaint created from uploaded image",
        }],
    }

    created = save_complaint(complaint)
    if created:
        notify_admin(complaint)

    log_event(
        "processing_completed",
        incident_id=incident_id,
        category=category,
        severity=severity,
        classification_source=analysis["source"],
        priority=priority_score,
        duplicate=not created,
    )
    return {"status": "Processed", "incident_id": incident_id, "duplicate": not created}


def lambda_handler(event, context):
    records = event.get("Records") or []
    results = []
    for record in records:
        event_name = record.get("eventName", "")
        if event_name and not event_name.startswith("ObjectCreated:"):
            continue
        # Unexpected exceptions propagate so S3 retries the event.
        results.append(process_record(record))
    return {"status": "Processed", "count": len(results), "results": results}
