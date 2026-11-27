"""
http_utils.py — Shared helpers for the API Gateway Lambdas.

Shipped to the Lambdas as the CivicAI shared layer.

Identity ALWAYS comes from the JWT claims that API Gateway's Cognito
JWT authorizer has already verified. Nothing in the request body or
query string is trusted for identity or role.
"""

import base64
import json
import logging
import os
import re
from decimal import Decimal


ADMIN_GROUP = os.environ.get("ADMIN_GROUP", "admin")

CORS_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]

# Cognito "sub" values are UUIDs; keep the check a little looser.
_SAFE_ID = re.compile(r"^[A-Za-z0-9-]{1,128}$")
_UUID = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


# --------------------------------------------------
# Structured logging
# --------------------------------------------------

def get_logger(name="civicai"):
    logger = logging.getLogger(name)
    logging.getLogger().setLevel(os.environ.get("LOG_LEVEL", "INFO"))
    return logger


def log_event(logger, event_name, level=logging.INFO, **fields):
    """Emit one JSON log line. Never pass tokens, OTPs or presigned URLs."""
    logger.log(level, json.dumps({"event": event_name, **fields}, default=str))


# --------------------------------------------------
# JSON helpers
# --------------------------------------------------

class _Encoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return int(o) if o == o.to_integral_value() else float(o)
        if isinstance(o, set):
            return list(o)
        return super().default(o)


def to_json(value):
    return json.dumps(value, cls=_Encoder)


# --------------------------------------------------
# Request helpers
# --------------------------------------------------

def get_method(event):
    return (
        event.get("httpMethod")
        or (event.get("requestContext") or {}).get("http", {}).get("method", "")
    ).upper()


def parse_json_body(event):
    """Return a dict or raise ValueError."""
    body = event.get("body")
    if body in (None, ""):
        return {}
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("Request body must be a JSON object")
    return data


def get_path_param(event, name):
    return (event.get("pathParameters") or {}).get(name)


def get_query(event):
    return event.get("queryStringParameters") or {}


def is_valid_incident_id(value):
    return isinstance(value, str) and bool(_UUID.match(value))


def is_safe_user_id(value):
    return isinstance(value, str) and bool(_SAFE_ID.match(value))


# --------------------------------------------------
# Identity
# --------------------------------------------------

def _parse_groups(raw):
    """
    REST API authorizers give a list or comma string; HTTP API JWT
    authorizers give a string like "[admin citizen]".
    """
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(g) for g in raw]
    text = str(raw).strip().strip("[]")
    return [g for g in re.split(r"[,\s]+", text) if g]


def get_claims(event):
    authorizer = (event.get("requestContext") or {}).get("authorizer") or {}
    # HTTP API JWT authorizer
    claims = (authorizer.get("jwt") or {}).get("claims")
    if claims:
        return claims
    # REST API Cognito authorizer
    return authorizer.get("claims") or {}


def get_user(event):
    """
    Return the verified caller, or None if the request was not authorized.
    """
    claims = get_claims(event)
    user_id = claims.get("sub")
    if not is_safe_user_id(user_id):
        return None
    groups = _parse_groups(claims.get("cognito:groups"))
    return {
        "user_id": user_id,
        "email": claims.get("email"),
        "name": claims.get("name") or claims.get("email") or "Citizen",
        "groups": groups,
        "is_admin": ADMIN_GROUP in groups,
    }


# --------------------------------------------------
# Responses
# --------------------------------------------------

def cors_headers(event):
    headers = event.get("headers") or {}
    origin = headers.get("origin") or headers.get("Origin") or ""
    allowed = origin if origin in CORS_ORIGINS else (CORS_ORIGINS[0] if CORS_ORIGINS else "")
    return {
        "Access-Control-Allow-Origin": allowed,
        "Access-Control-Allow-Headers": "Content-Type,Authorization",
        "Access-Control-Allow-Methods": "GET,POST,PATCH,OPTIONS",
        "Vary": "Origin",
        "Content-Type": "application/json",
    }


def respond(event, status_code, body):
    return {
        "statusCode": status_code,
        "headers": cors_headers(event),
        "body": to_json(body),
    }


def error(event, status_code, message, **extra):
    return respond(event, status_code, {"success": False, "error": message, **extra})


def preflight_or_method_check(event, allowed_method):
    """Return a response for OPTIONS / wrong method, else None."""
    method = get_method(event)
    if method == "OPTIONS":
        return respond(event, 204, {})
    if method != allowed_method:
        return error(event, 405, "Method not allowed")
    return None


# --------------------------------------------------
# Pagination tokens (opaque to the client)
# --------------------------------------------------

def encode_token(last_evaluated_key):
    if not last_evaluated_key:
        return None
    raw = to_json(last_evaluated_key).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_token(token):
    """Return an ExclusiveStartKey dict, or raise ValueError."""
    if not token:
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(token.encode("ascii")))
    except Exception:
        raise ValueError("Invalid nextToken")
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise ValueError("Invalid nextToken")
    return data


def parse_limit(query, default=50, maximum=100):
    try:
        value = int(query.get("limit", default))
    except (TypeError, ValueError):
        raise ValueError("limit must be an integer")
    return max(1, min(value, maximum))
