"""
CivicAI — update_complaint_status

Route:  PATCH /admin/complaints/{incident_id}/status
        (JWT required + member of the "admin" group)
Body:   { "status": "In Progress", "note": "Crew assigned" }

Enforces the workflow in civic_constants.STATUS_TRANSITIONS, uses an
optimistic-concurrency condition on the current status, never creates
new items, and appends to status_history for the citizen's timeline.
"""

from datetime import datetime, timezone

from botocore.exceptions import ClientError

from civic_constants import STATUS_RESOLVED, STATUS_TRANSITIONS, STATUSES
from complaint_utils import get_table
from http_utils import (
    error,
    get_logger,
    get_path_param,
    get_user,
    is_valid_incident_id,
    log_event,
    parse_json_body,
    preflight_or_method_check,
    respond,
)

logger = get_logger()


def lambda_handler(event, context):
    early = preflight_or_method_check(event, "PATCH")
    if early:
        return early

    user = get_user(event)
    if not user:
        return error(event, 401, "Authentication required")
    if not user["is_admin"]:
        return error(event, 403, "Administrator access required")

    incident_id = get_path_param(event, "incident_id") or get_path_param(event, "id")
    if not is_valid_incident_id(incident_id):
        return error(event, 400, "Invalid complaint id")
    incident_id = incident_id.lower()

    try:
        body = parse_json_body(event)
    except (ValueError, UnicodeDecodeError):
        return error(event, 400, "Invalid JSON body")

    new_status = body.get("status")
    if new_status not in STATUSES:
        return error(event, 400, f"status must be one of {STATUSES}")

    note = body.get("note") or body.get("notes") or ""
    if not isinstance(note, str) or len(note) > 1000:
        return error(event, 400, "note must be a string of at most 1000 characters")

    table = get_table()
    try:
        item = table.get_item(
            Key={"incident_id": incident_id},
            ProjectionExpression="incident_id, #s, submitted_at",
            ExpressionAttributeNames={"#s": "status"},
        ).get("Item")
    except ClientError:
        logger.exception("DynamoDB read failed")
        return error(event, 500, "Could not read complaint")

    if not item or not item.get("submitted_at"):
        return error(event, 404, "Complaint not found")

    current = item.get("status")
    if new_status == current:
        return error(event, 409, f"Complaint is already {current}")
    allowed = STATUS_TRANSITIONS.get(current, [])
    if new_status not in allowed:
        return error(event, 409, f"Cannot change status from {current} to {new_status}",
                     allowed=allowed)

    timestamp = datetime.now(timezone.utc).isoformat()
    update = "SET #s = :new, updated_at = :now, status_history = " \
             "list_append(if_not_exists(status_history, :empty), :entry)"
    values = {
        ":new": new_status,
        ":old": current,
        ":now": timestamp,
        ":empty": [],
        ":entry": [{
            "status": new_status,
            "timestamp": timestamp,
            "by": user.get("email") or "admin",
            "note": note.strip(),
        }],
    }
    if new_status == STATUS_RESOLVED:
        update += ", resolved_at = :now"

    try:
        result = table.update_item(
            Key={"incident_id": incident_id},
            UpdateExpression=update,
            # attribute_exists prevents update_item from creating a new item;
            # #s = :old rejects concurrent edits.
            ConditionExpression="attribute_exists(incident_id) AND #s = :old",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return error(event, 409, "Complaint was changed by someone else; reload and retry")
        logger.exception("Status update failed")
        return error(event, 500, "Failed to update complaint status")

    log_event(logger, "status_updated", incident_id=incident_id,
              old=current, new=new_status, by=user["user_id"])

    return respond(event, 200, {
        "success": True,
        "complaint": result.get("Attributes", {}),
    })
