"""
CivicAI — admin_list_complaints

Route:  GET /admin/complaints   (JWT required + member of the "admin" group)

Query parameters (all optional):
    status       one of the workflow statuses
    category     category key, e.g. "pothole"
    department   exact department name
    minPriority  integer 0-100
    needsReview  "true" to show only complaints needing manual review
    limit        page size (default 100, max 200)
    nextToken    pagination token (only when status is given)

Uses the status-timestamp-index GSI (Query, not Scan):
- with status:    one paginated Query
- without status: one Query per status, merged newest-first, capped at
                  MAX_ALL_ITEMS (response has "truncated": true if capped)
"""

from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError

from civic_constants import STATUSES
from complaint_utils import STATUS_INDEX, get_table, summarize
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

MAX_ALL_ITEMS = 500

logger = get_logger()


def build_filter(query):
    expr = Attr("submitted_at").exists()
    if query.get("category"):
        expr = expr & Attr("category").eq(query["category"][:50])
    if query.get("department"):
        expr = expr & Attr("department").eq(query["department"][:100])
    if query.get("minPriority"):
        try:
            min_priority = int(query["minPriority"])
        except ValueError:
            raise ValueError("minPriority must be an integer")
        expr = expr & Attr("priorityScore").gte(min_priority)
    if str(query.get("needsReview", "")).lower() == "true":
        expr = expr & Attr("needs_review").eq(True)
    return expr


def query_status(status, filter_expr, limit, start_key=None, max_pages=5):
    kwargs = {
        "IndexName": STATUS_INDEX,
        "KeyConditionExpression": Key("status").eq(status),
        "FilterExpression": filter_expr,
        "ScanIndexForward": False,
        "Limit": limit,
    }
    items, last_key = [], start_key
    for _ in range(max_pages):
        if last_key:
            kwargs["ExclusiveStartKey"] = last_key
        response = get_table().query(**kwargs)
        items.extend(response.get("Items", []))
        last_key = response.get("LastEvaluatedKey")
        if not last_key or len(items) >= limit:
            break
    return items, last_key


def lambda_handler(event, context):
    early = preflight_or_method_check(event, "GET")
    if early:
        return early

    user = get_user(event)
    if not user:
        return error(event, 401, "Authentication required")
    if not user["is_admin"]:
        return error(event, 403, "Administrator access required")

    query = get_query(event)
    status = query.get("status")
    try:
        if status and status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        limit = parse_limit(query, default=100, maximum=200)
        filter_expr = build_filter(query)
        start_key = decode_token(query.get("nextToken")) if status else None
    except ValueError as exc:
        return error(event, 400, str(exc))

    try:
        if status:
            items, last_key = query_status(status, filter_expr, limit, start_key)
            return respond(event, 200, {
                "success": True,
                "complaints": [summarize(i) for i in items[:limit]],
                "nextToken": encode_token(last_key),
                "truncated": False,
            })

        items, truncated = [], False
        per_status = max(limit, 50)
        for each_status in STATUSES:
            found, last_key = query_status(each_status, filter_expr, per_status)
            items.extend(found)
            truncated = truncated or bool(last_key)
            if len(items) >= MAX_ALL_ITEMS:
                truncated = True
                break
    except ClientError:
        logger.exception("Query on %s failed", STATUS_INDEX)
        return error(event, 500, "Could not load complaints")

    items.sort(key=lambda i: i.get("timestamp", ""), reverse=True)
    return respond(event, 200, {
        "success": True,
        "complaints": [summarize(i) for i in items[:MAX_ALL_ITEMS]],
        "nextToken": None,
        "truncated": truncated,
    })
