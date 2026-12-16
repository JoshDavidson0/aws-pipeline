"""S3-triggered Lambda that analyzes uploaded images with AWS Rekognition
and stores the detected labels in DynamoDB.
"""

from datetime import datetime, timezone
from decimal import Decimal
import os
from urllib.parse import unquote_plus
import uuid

import boto3

rekognition = boto3.client("rekognition")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["TABLE_NAME"])

SUPPORTED_EXTENSIONS = (".jpg", ".jpeg", ".png")


def parse_s3_key(key: str) -> tuple[str, str]:
    """Extract (upload_id, filename) from an S3 object key.

    Web UI uploads use `uploads/<upload_id>/<filename>`.
    Direct CLI uploads (e.g. `photo.jpg`) get a generated upload_id.
    """
    parts = key.split("/")
    if len(parts) >= 3 and parts[0] == "uploads":
        return parts[1], parts[-1]
    return str(uuid.uuid4()), parts[-1]


def lambda_handler(event, context):
    processed = 0

    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = unquote_plus(record["s3"]["object"]["key"])

        if not key.lower().endswith(SUPPORTED_EXTENSIONS):
            print(f"Skipping unsupported file type: {key}")
            continue

        upload_id, filename = parse_s3_key(key)

        response = rekognition.detect_labels(
            Image={"S3Object": {"Bucket": bucket, "Name": key}},
            MaxLabels=10,
            MinConfidence=75.0,
        )

        labels = [
            {
                "name": label["Name"],
                "confidence": Decimal(str(round(label["Confidence"], 1))),
            }
            for label in response.get("Labels", [])
        ]

        table.put_item(
            Item={
                "upload_id": upload_id,
                "filename": filename,
                "s3_key": key,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "labels": labels,
            }
        )
        processed += 1
        print(f"Processed {key} -> {len(labels)} labels saved (id={upload_id})")

    return {"statusCode": 200, "processed": processed}
