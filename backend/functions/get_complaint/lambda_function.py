"""
CivicAI — get_complaint

Route:  GET /complaints/{incident_id}   (Cognito JWT authorizer required)

Returns one complaint if the caller owns it or is an administrator.
Also used by the frontend to poll for process_image results right after
upload (returns 404 until the record exists).
Includes a short-lived presigned image URL; the bucket stays private.
"""

from botocore.exceptions import BotoCoreError, ClientError

from complaint_utils import get_table, image_url_for
from http_utils import (
    error,
    get_logger,
    get_path_param,
    get_user,
    is_valid_incident_id,
    preflight_or_method_check,
    respond,
)

logger = get_logger()


def lambda_handler(event, context):
    early = preflight_or_method_check(event, "GET")
    if early:
        return early

    user = get_user(event)
    if not user:
        return error(event, 401, "Authentication required")

    incident_id = get_path_param(event, "incident_id") or get_path_param(event, "id")
    if not is_valid_incident_id(incident_id):
        return error(event, 400, "Invalid complaint id")
    incident_id = incident_id.lower()

    try:
        item = get_table().get_item(Key={"incident_id": incident_id}).get("Item")
    except ClientError:
        logger.exception("DynamoDB read failed")
        return error(event, 500, "Could not read complaint")

    # Same 404 for "missing" and "not yours" so IDs cannot be probed.
    if not item or (item.get("user_id") != user["user_id"] and not user["is_admin"]):
        return error(event, 404, "Complaint not found")

    complaint = dict(item)
    try:
        complaint["image_url"] = image_url_for(item)
    except (ClientError, BotoCoreError):
        logger.exception("Could not presign image URL")
        complaint["image_url"] = None

    if not user["is_admin"]:
        complaint.pop("bucket", None)

    return respond(event, 200, {"success": True, "complaint": complaint})
