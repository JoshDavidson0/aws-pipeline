# AWS Image Label Pipeline

A minimal, 100% serverless AWS data pipeline provisioned with Terraform. Upload an image in the browser (or via the AWS CLI) and AWS Rekognition automatically detects labels and confidence scores, stores them in DynamoDB, and displays them at a public HTTPS URL.

## Architecture

```text
Browser / CLI ──▶ S3 (private bucket, presigned PUT)
                    │  S3 ObjectCreated event
                    ▼
           Lambda (process_image) ──▶ AWS Rekognition (DetectLabels)
                    │
                    ▼
                DynamoDB (uploads table)
                    ▲
                    │
Browser ──▶ API Gateway (HTTP API) ──▶ Lambda (api + web UI)
```

- **Zero idle cost**: Pay-per-request DynamoDB, serverless Lambda, and HTTP API Gateway — no EC2, RDS, VPC, or Docker.
- **Zero Python dependencies**: Uses only `boto3` (built into the AWS Lambda runtime).
- **Clean teardown**: `terraform destroy` removes everything in ~20 seconds (including any uploaded S3 objects).

## Project Structure

```text
.
├── lambda/
│   ├── process_image.py   # S3 trigger -> Rekognition -> DynamoDB
│   ├── api.py             # Serves web UI, presigned upload URLs, and results API
│   └── index.html         # Single-file web UI
└── terraform/
    ├── main.tf            # Providers & default tags
    ├── variables.tf       # Region and project name
    ├── storage.tf         # Private S3 bucket + DynamoDB table
    ├── lambdas.tf         # Lambda functions, zip packaging, IAM roles, S3 trigger
    ├── api.tf             # Public HTTP API Gateway + routes + throttling
    └── outputs.tf         # Public app URL and resource names
```

## Quick Start

**Prerequisites:** AWS account, [AWS CLI](https://aws.amazon.com/cli/) (`aws configure`), and [Terraform](https://developer.hashicorp.com/terraform) (`>= 1.5`).

### 1. Deploy
```bash
cd terraform
terraform init
terraform apply
```

Terraform outputs the public `app_url`:
```text
app_url = "https://<api-id>.execute-api.us-east-1.amazonaws.com"
```

### 2. Use It
- **Web UI:** Open `app_url` in any browser, choose a JPEG or PNG, and click **Upload & Analyze**.
- **CLI upload (optional):**
  ```bash
  aws s3 cp /path/to/photo.jpg s3://<s3_bucket_name>/photo.jpg
  ```
- **JSON API endpoints:**
  - `GET /uploads` — list recent analyzed images and labels
  - `GET /uploads/{id}` — get a single image's labels
  - `POST /upload-url` — generate a presigned S3 upload URL

### 3. Tear Down
```bash
cd terraform
terraform destroy
```

---
