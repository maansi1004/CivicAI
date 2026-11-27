"""
CivicAI — get_my_complaints

Route:  GET /complaints/my?status=&limit=&nextToken=   (JWT required)

Returns the caller's submitted complaints, newest first, using the
user_id-timestamp-index GSI (Query, not Scan). The user id comes from
the verified token — a user id in the query string is ignored.
"""

from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError

from civic_constants import STATUSES
from complaint_utils import USER_INDEX, get_table, summarize
from http_utils import (
    decode_token,
    encode_token,
    error,
    get_logger,
    get_query,
    get_user,
    parse_limit,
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

    query = get_query(event)
    try:
        limit = parse_limit(query, default=50)
        start_key = decode_token(query.get("nextToken"))
    except ValueError as exc:
        return error(event, 400, str(exc))

    status = query.get("status")
    if status and status not in STATUSES:
        return error(event, 400, f"status must be one of {STATUSES}")

    filter_expr = Attr("submitted_at").exists()
    if status:
        filter_expr = filter_expr & Attr("status").eq(status)

    kwargs = {
        "IndexName": USER_INDEX,
        "KeyConditionExpression": Key("user_id").eq(user["user_id"]),
        "FilterExpression": filter_expr,
        "ScanIndexForward": False,
        "Limit": limit,
    }

    items, last_key = [], start_key
    try:
        # Filters apply after Limit, so read a few pages to fill the page.
        for _ in range(5):
            if last_key:
                kwargs["ExclusiveStartKey"] = last_key
            response = get_table().query(**kwargs)
            items.extend(response.get("Items", []))
            last_key = response.get("LastEvaluatedKey")
            if not last_key or len(items) >= limit:
                break
    except ClientError:
        logger.exception("Query on %s failed", USER_INDEX)
        return error(event, 500, "Could not load complaints")

    return respond(event, 200, {
        "success": True,
        "complaints": [summarize(i) for i in items[:limit]],
        "nextToken": encode_token(last_key),
    })
