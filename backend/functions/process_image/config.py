"""
config.py — Centralized environment configuration for process_image.

Every infrastructure setting comes from Lambda environment variables.
Defaults match the project's AWS setup (ap-southeast-2).
"""

import os


def _bool(name, default):
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# --------------------------------------------------
# AWS region
# --------------------------------------------------
# AWS_REGION is set automatically by the Lambda runtime to the region the
# function runs in. Using it as the fallback means DynamoDB/S3 calls go to
# the same region as the function unless REGION is set explicitly.
REGION = os.environ.get("REGION") or os.environ.get("AWS_REGION") or "ap-southeast-2"

# --------------------------------------------------
# Amazon S3
# --------------------------------------------------
BUCKET_NAME = os.environ.get("BUCKET_NAME", "civicai-images-cloud")
MAX_IMAGE_SIZE = int(os.environ.get("MAX_IMAGE_SIZE", str(10 * 1024 * 1024)))

# --------------------------------------------------
# Amazon DynamoDB
# --------------------------------------------------
TABLE_NAME = os.environ.get("TABLE_NAME", "Complaints")

# --------------------------------------------------
# AI inference
# --------------------------------------------------
# Set AI_ENABLED=false to run the pipeline with the labelled fallback only
# (useful when Bedrock model access has not been granted yet).
AI_ENABLED = _bool("AI_ENABLED", True)

# Bedrock region. Nova Lite / Micro are available on-demand in us-east-1.
# If you enable the APAC cross-region inference profile, set
# BEDROCK_REGION=ap-southeast-2 and use the "apac." model IDs instead.
BEDROCK_REGION = os.environ.get("BEDROCK_REGION") or os.environ.get("NOVA_REGION") or "us-east-1"
NOVA_VISION_MODEL_ID = os.environ.get("NOVA_VISION_MODEL_ID", "amazon.nova-lite-v1:0")
NOVA_TEXT_MODEL_ID = os.environ.get("NOVA_TEXT_MODEL_ID", "amazon.nova-micro-v1:0")

# Bedrock Converse accepts images up to 3.75 MB.
MAX_AI_IMAGE_SIZE = int(os.environ.get("MAX_AI_IMAGE_SIZE", str(3_750_000)))

# Classifications below this confidence are stored as "unknown" and
# flagged for manual review (the model's suggestion is kept separately).
MIN_CONFIDENCE = float(os.environ.get("MIN_CONFIDENCE", "0.5"))

# Amazon Rekognition DetectLabels: used when Bedrock is unavailable.
REKOGNITION_ENABLED = _bool("REKOGNITION_ENABLED", True)
REKOGNITION_MIN_LABEL_CONFIDENCE = float(os.environ.get("REKOGNITION_MIN_LABEL_CONFIDENCE", "50"))

# Optional YOLOv8 HTTP endpoint. Empty = disabled (recommended: no EC2 cost).
YOLO_ENDPOINT = os.environ.get("YOLO_ENDPOINT") or os.environ.get("EC2_ENDPOINT", "")
YOLO_TIMEOUT = int(os.environ.get("YOLO_TIMEOUT", "10"))

# --------------------------------------------------
# Amazon SES (optional admin notification)
# --------------------------------------------------
SES_SOURCE_EMAIL = os.environ.get("SES_SOURCE_EMAIL", "")
SES_ADMIN_EMAIL = os.environ.get("SES_ADMIN_EMAIL", "")
