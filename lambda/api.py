"""HTTP API Lambda serving presigned S3 upload POSTs (with server-side size
limits), an atomic DynamoDB daily upload cap, and Rekognition results.
"""

from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import uuid

import boto3
from botocore.exceptions import ClientError

s3 = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["TABLE_NAME"])
BUCKET_NAME = os.environ["BUCKET_NAME"]

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
DAILY_UPLOAD_LIMIT = int(os.environ.get("DAILY_UPLOAD_LIMIT", "50"))
RATE_LIMIT_PREFIX = "RATE_LIMIT#"

ALLOWED_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
}


class DecimalEncoder(json.JSONEncoder):
    """Convert DynamoDB Decimal values to floats for JSON serialization."""

    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)


def json_response(status_code: int, body: dict | list) -> dict:
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, cls=DecimalEncoder),
    }


def consume_daily_quota() -> bool:
    """Atomically increment today's upload counter; return False if cap reached."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        table.update_item(
            Key={"upload_id": f"{RATE_LIMIT_PREFIX}{today}"},
            UpdateExpression="SET upload_count = if_not_exists(upload_count, :zero) + :one",
            ConditionExpression="attribute_not_exists(upload_count) OR upload_count < :limit",
            ExpressionAttributeValues={
                ":zero": 0,
                ":one": 1,
                ":limit": DAILY_UPLOAD_LIMIT,
            },
        )
        return True
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def attach_image_url(item: dict) -> dict:
    """Attach a short-lived presigned GET URL so the browser can preview the image."""
    item = dict(item)
    if item.get("s3_key"):
        item["image_url"] = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": BUCKET_NAME, "Key": item["s3_key"]},
            ExpiresIn=300,
        )
    return item


def handle_create_upload_url(event: dict) -> dict:
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return json_response(400, {"error": "Invalid JSON body"})

    content_type = body.get("content_type", "")
    if content_type not in ALLOWED_TYPES:
        return json_response(
            400,
            {"error": "Only JPEG and PNG images are supported."},
        )

    if not consume_daily_quota():
        return json_response(
            429,
            {"error": f"Daily upload limit ({DAILY_UPLOAD_LIMIT}/day) reached. Try again tomorrow."},
        )

    raw_name = Path(body.get("filename", "image")).name
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", raw_name)
    if not safe_name.lower().endswith((".jpg", ".jpeg", ".png")):
        safe_name += ALLOWED_TYPES[content_type]

    upload_id = str(uuid.uuid4())
    key = f"uploads/{upload_id}/{safe_name}"

    presigned = s3.generate_presigned_post(
        Bucket=BUCKET_NAME,
        Key=key,
        Fields={"Content-Type": content_type},
        Conditions=[
            {"Content-Type": content_type},
            ["content-length-range", 1, MAX_UPLOAD_BYTES],
        ],
        ExpiresIn=300,
    )

    return json_response(
        200,
        {
            "upload_id": upload_id,
            "key": key,
            "upload_url": presigned["url"],
            "fields": presigned["fields"],
        },
    )


def handle_list_uploads() -> dict:
    items = [
        item
        for item in table.scan().get("Items", [])
        if not item.get("upload_id", "").startswith(RATE_LIMIT_PREFIX)
    ]
    items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return json_response(200, [attach_image_url(item) for item in items[:25]])


def handle_get_upload(upload_id: str) -> dict:
    if upload_id.startswith(RATE_LIMIT_PREFIX):
        return json_response(404, {"error": "Upload not found"})
    result = table.get_item(Key={"upload_id": upload_id})
    item = result.get("Item")
    if not item:
        return json_response(404, {"error": "Upload not found"})
    return json_response(200, attach_image_url(item))


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")

    if method == "POST" and path == "/upload-url":
        return handle_create_upload_url(event)

    if method == "GET" and path == "/uploads":
        return handle_list_uploads()

    if method == "GET" and path.startswith("/uploads/"):
        upload_id = path.removeprefix("/uploads/").strip("/")
        if upload_id:
            return handle_get_upload(upload_id)

    return json_response(404, {"error": "Not found"})
