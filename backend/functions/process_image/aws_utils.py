"""
aws_utils.py — Reusable boto3 clients for process_image.

Clients are created once per cold start and reused across invocations.
The Bedrock client uses BEDROCK_REGION, which may differ from REGION.
"""

import boto3
from botocore.config import Config

from config import REGION, BEDROCK_REGION

s3_client = boto3.client("s3", region_name=REGION)

dynamodb_resource = boto3.resource("dynamodb", region_name=REGION)

ses_client = boto3.client("ses", region_name=REGION)

# Rekognition reads the image straight from S3, so it must use the bucket's region.
rekognition_client = boto3.client("rekognition", region_name=REGION)

bedrock_client = boto3.client(
    "bedrock-runtime",
    region_name=BEDROCK_REGION,
    config=Config(
        connect_timeout=5,
        read_timeout=40,
        retries={"max_attempts": 2, "mode": "standard"},
    ),
)
