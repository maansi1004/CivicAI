"""
complaint_utils.py — Shared DynamoDB access for the complaint APIs.

Shipped to the Lambdas as the CivicAI shared layer.

Required Global Secondary Indexes on the Complaints table:
    user_id-timestamp-index   PK user_id (S), SK timestamp (S)
    status-timestamp-index    PK status  (S), SK timestamp (S)
"""

import os

import boto3

REGION = os.environ.get("REGION") or os.environ.get("AWS_REGION") or "ap-southeast-2"
TABLE_NAME = os.environ.get("TABLE_NAME", "Complaints")
BUCKET_NAME = os.environ.get("BUCKET_NAME", "civicai-images-cloud")
USER_INDEX = os.environ.get("USER_INDEX", "user_id-timestamp-index")
STATUS_INDEX = os.environ.get("STATUS_INDEX", "status-timestamp-index")
IMAGE_URL_EXPIRY = int(os.environ.get("IMAGE_URL_EXPIRY", "300"))

_table = None
_s3 = None


def get_table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb", region_name=REGION).Table(TABLE_NAME)
    return _table


def _get_s3():
    global _s3
    if _s3 is None:
        from botocore.config import Config
        _s3 = boto3.client(
            "s3",
            region_name=REGION,
            endpoint_url=f"https://s3.{REGION}.amazonaws.com",
            config=Config(signature_version="s3v4"),
        )
    return _s3


def image_url_for(item):
    """Short-lived presigned GET URL for a private complaint image."""
    key = item.get("s3_key")
    if not key:
        return None
    return _get_s3().generate_presigned_url(
        ClientMethod="get_object",
        Params={"Bucket": item.get("bucket") or BUCKET_NAME, "Key": key},
        ExpiresIn=IMAGE_URL_EXPIRY,
    )


# Fields returned in list views (detail view returns the whole record).
SUMMARY_FIELDS = [
    "incident_id", "user_id", "category", "suggested_category", "confidence",
    "classification_source", "severity", "department", "description",
    "description_source", "status", "timestamp", "updated_at", "submitted_at",
    "priorityScore", "priority_level", "needs_review", "address", "user_name",
    "resolved_at",
]


def summarize(item):
    return {k: item[k] for k in SUMMARY_FIELDS if k in item}
