"""HTTP API Lambda serving the web UI, presigned S3 upload URLs,
and Rekognition results stored in DynamoDB.
"""

from decimal import Decimal
import json
import os
from pathlib import Path
import re
import uuid

import boto3

s3 = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["TABLE_NAME"])
BUCKET_NAME = os.environ["BUCKET_NAME"]

INDEX_HTML = (Path(__file__).parent / "index.html").read_text(encoding="utf-8")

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

    raw_name = Path(body.get("filename", "image")).name
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", raw_name)
    if not safe_name.lower().endswith((".jpg", ".jpeg", ".png")):
        safe_name += ALLOWED_TYPES[content_type]

    upload_id = str(uuid.uuid4())
    key = f"uploads/{upload_id}/{safe_name}"

    upload_url = s3.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": BUCKET_NAME,
            "Key": key,
            "ContentType": content_type,
        },
        ExpiresIn=300,
    )

    return json_response(
        200,
        {
            "upload_id": upload_id,
            "key": key,
            "upload_url": upload_url,
        },
    )


def handle_list_uploads() -> dict:
    items = table.scan().get("Items", [])
    items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return json_response(200, [attach_image_url(item) for item in items[:25]])


def handle_get_upload(upload_id: str) -> dict:
    result = table.get_item(Key={"upload_id": upload_id})
    item = result.get("Item")
    if not item:
        return json_response(404, {"error": "Upload not found"})
    return json_response(200, attach_image_url(item))


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")

    if method == "GET" and path == "/":
        return {
            "statusCode": 200,
            "headers": {"Content-Type": "text/html; charset=utf-8"},
            "body": INDEX_HTML,
        }

    if method == "POST" and path == "/upload-url":
        return handle_create_upload_url(event)

    if method == "GET" and path == "/uploads":
        return handle_list_uploads()

    if method == "GET" and path.startswith("/uploads/"):
        upload_id = path.removeprefix("/uploads/").strip("/")
        if upload_id:
            return handle_get_upload(upload_id)

    return json_response(404, {"error": "Not found"})
