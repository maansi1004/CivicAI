"""
CivicAI — generate_upload_url

Route:  POST /upload-url   (Cognito JWT authorizer required)
Body:   { "fileType": "image/jpeg", "fileSize": 123456 }

Returns a short-lived presigned S3 PUT URL for
complaints/{cognito_sub}/{incident_id}.{ext}.

The S3 key embeds the verified Cognito user id, which is how the
process_image Lambda learns who owns the complaint.
"""

import os
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from http_utils import (
    error,
    get_logger,
    get_user,
    log_event,
    parse_json_body,
    preflight_or_method_check,
    respond,
)

REGION = os.environ.get("REGION") or os.environ.get("AWS_REGION") or "ap-southeast-2"
BUCKET_NAME = os.environ.get("BUCKET_NAME", "civicai-images-cloud")
URL_EXPIRY = min(max(int(os.environ.get("URL_EXPIRY", "300")), 60), 900)
MAX_FILE_SIZE = int(os.environ.get("MAX_IMAGE_SIZE", str(10 * 1024 * 1024)))

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

logger = get_logger()

# Regional endpoint + SigV4 so the URL works immediately for new buckets.
s3_client = boto3.client(
    "s3",
    region_name=REGION,
    endpoint_url=f"https://s3.{REGION}.amazonaws.com",
    config=Config(signature_version="s3v4"),
)


def lambda_handler(event, context):
    early = preflight_or_method_check(event, "POST")
    if early:
        return early

    user = get_user(event)
    if not user:
        return error(event, 401, "Authentication required")

    try:
        body = parse_json_body(event)
    except (ValueError, UnicodeDecodeError):
        return error(event, 400, "Invalid JSON body")

    file_type = str(body.get("fileType", "")).strip().lower()
    if file_type not in ALLOWED_IMAGE_TYPES:
        return error(event, 400, "Unsupported image format. Use JPEG, PNG or WebP.")

    file_size = body.get("fileSize")
    if file_size is not None:
        try:
            file_size = int(file_size)
        except (TypeError, ValueError):
            return error(event, 400, "fileSize must be an integer")
        if file_size <= 0 or file_size > MAX_FILE_SIZE:
            return error(event, 400, f"Image must be between 1 byte and {MAX_FILE_SIZE} bytes")

    incident_id = str(uuid.uuid4())
    s3_key = f"complaints/{user['user_id']}/{incident_id}{ALLOWED_IMAGE_TYPES[file_type]}"

    try:
        upload_url = s3_client.generate_presigned_url(
            ClientMethod="put_object",
            Params={"Bucket": BUCKET_NAME, "Key": s3_key, "ContentType": file_type},
            ExpiresIn=URL_EXPIRY,
            HttpMethod="PUT",
        )
    except (ClientError, BotoCoreError):
        logger.exception("Presigned URL generation failed")
        return error(event, 500, "Could not generate upload URL")

    # Never log the presigned URL itself.
    log_event(logger, "upload_url_issued", incident_id=incident_id, user_id=user["user_id"])

    return respond(event, 200, {
        "success": True,
        "incident_id": incident_id,
        "upload_url": upload_url,
        "s3_key": s3_key,
        "content_type": file_type,
        "method": "PUT",
        "expires_in": URL_EXPIRY,
        "max_file_size": MAX_FILE_SIZE,
    })
