"""
CivicAI — submit_complaint (citizen confirmation)

Route:  POST /complaints   (Cognito JWT authorizer required)
Body:   {
          "incident_id": "<uuid from /upload-url>",
          "userNote":   "optional text (<= 2000 chars)",
          "address":    "optional location text (<= 500 chars)",
          "latitude":   optional number,
          "longitude":  optional number
        }

The S3-triggered process_image Lambda has ALREADY created the complaint
record. This endpoint never creates a second record: it confirms the
existing one (sets submitted_at) and attaches the citizen's notes and
location. Ownership and identity come only from the verified JWT.
"""

import math
import os
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

from civic_constants import STATUS_PENDING
from http_utils import (
    error,
    get_logger,
    get_user,
    is_valid_incident_id,
    log_event,
    parse_json_body,
    preflight_or_method_check,
    respond,
)

REGION = os.environ.get("REGION") or os.environ.get("AWS_REGION") or "ap-southeast-2"
TABLE_NAME = os.environ.get("TABLE_NAME", "Complaints")

logger = get_logger()
table = boto3.resource("dynamodb", region_name=REGION).Table(TABLE_NAME)


def validate_coordinates(latitude, longitude):
    if latitude is None and longitude is None:
        return None, None
    if latitude is None or longitude is None:
        raise ValueError("Both latitude and longitude are required")
    try:
        lat, lng = float(latitude), float(longitude)
    except (TypeError, ValueError):
        raise ValueError("Invalid GPS coordinates")
    if not (math.isfinite(lat) and math.isfinite(lng)):
        raise ValueError("Invalid GPS coordinates")
    if not -90 <= lat <= 90 or not -180 <= lng <= 180:
        raise ValueError("GPS coordinates out of range")
    # Stored as strings to avoid float/Decimal issues; 6 dp ~ 0.1 m.
    return f"{lat:.6f}", f"{lng:.6f}"


def _text(data, name, limit):
    value = data.get(name, "")
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string")
    value = value.strip()
    if len(value) > limit:
        raise ValueError(f"{name} cannot exceed {limit} characters")
    return value


def lambda_handler(event, context):
    early = preflight_or_method_check(event, "POST")
    if early:
        return early

    user = get_user(event)
    if not user:
        return error(event, 401, "Authentication required")

    try:
        data = parse_json_body(event)
        incident_id = data.get("incident_id") or data.get("incidentId")
        if not is_valid_incident_id(incident_id):
            raise ValueError("A valid incident_id is required")
        incident_id = incident_id.lower()
        user_note = _text(data, "userNote", 2000)
        address = _text(data, "address", 500)
        latitude, longitude = validate_coordinates(data.get("latitude"), data.get("longitude"))
    except (ValueError, UnicodeDecodeError) as exc:
        return error(event, 400, str(exc))

    timestamp = datetime.now(timezone.utc).isoformat()

    set_parts = [
        "submitted_at = :now",
        "updated_at = :now",
        "user_name = :name",
        "status_history = list_append(if_not_exists(status_history, :empty), :history)",
    ]
    values = {
        ":now": timestamp,
        ":name": user["name"][:200],
        ":empty": [],
        ":history": [{
            "status": STATUS_PENDING,
            "timestamp": timestamp,
            "by": "citizen",
            "note": "Complaint confirmed and submitted by citizen",
        }],
        ":uid": user["user_id"],
        ":pending": STATUS_PENDING,
    }
    if user.get("email"):
        set_parts.append("user_email = :email")
        values[":email"] = user["email"]
    if user_note:
        set_parts.append("user_note = :note")
        values[":note"] = user_note
    if address:
        set_parts.append("address = :address")
        values[":address"] = address
    if latitude is not None:
        set_parts += ["latitude = :lat", "longitude = :lng"]
        values[":lat"] = latitude
        values[":lng"] = longitude

    try:
        result = table.update_item(
            Key={"incident_id": incident_id},
            UpdateExpression="SET " + ", ".join(set_parts),
            ConditionExpression=(
                "attribute_exists(incident_id) AND user_id = :uid "
                "AND #status = :pending AND attribute_not_exists(submitted_at)"
            ),
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            logger.exception("Complaint submission failed")
            return error(event, 500, "Failed to submit complaint")
        return _explain_condition_failure(event, incident_id, user["user_id"])

    item = result.get("Attributes", {})
    log_event(logger, "complaint_submitted", incident_id=incident_id, user_id=user["user_id"])

    return respond(event, 200, {
        "success": True,
        "incident_id": incident_id,
        "status": item.get("status", STATUS_PENDING),
        "submitted_at": item.get("submitted_at"),
        "department": item.get("department"),
        "message": "Complaint submitted successfully",
    })


def _explain_condition_failure(event, incident_id, user_id):
    item = table.get_item(Key={"incident_id": incident_id}).get("Item")
    if not item or item.get("user_id") != user_id:
        # Same answer for "missing" and "someone else's" to avoid leaking IDs.
        return error(event, 404, "Complaint not found. If you just uploaded the image, "
                                 "wait for processing to finish.")
    if item.get("submitted_at"):
        return error(event, 409, "Complaint has already been submitted")
    return error(event, 409, f"Complaint cannot be submitted (status: {item.get('status')})")
