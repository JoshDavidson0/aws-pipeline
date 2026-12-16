# AWS Image Label Pipeline

A minimal, 100% serverless AWS data pipeline provisioned with Terraform. Upload an image in the browser (or via the AWS CLI) and AWS Rekognition automatically detects labels and confidence scores, stores them in DynamoDB, and displays them behind a public CloudFront HTTPS URL.

## Architecture

```text
Browser ──▶ CloudFront (HTTPS CDN)
              ├── /                 ──▶ S3 (private frontend bucket via OAC)
              └── /upload-url,
                  /uploads*         ──▶ API Gateway (HTTP API) ──▶ Lambda (api)
                                                                       │
Browser / CLI ──▶ S3 (private uploads bucket, presigned POST ≤ 5 MB)   │
                    │  S3 ObjectCreated event                          │
                    ▼                                                  │
           Lambda (process_image) ──▶ AWS Rekognition (DetectLabels)   │
                    │                                                  │
                    ▼                                                  ▼
                DynamoDB (uploads table) ◀─────────────────────────────┘
```

- **Zero idle cost**: CloudFront, S3, Lambda, HTTP API Gateway, and pay-per-request DynamoDB — no EC2, RDS, VPC, or Docker.
- **Private S3 buckets**: Frontend bucket is accessible only via CloudFront Origin Access Control (OAC); uploads bucket is private and enforces a 5 MB max upload size server-side via presigned POST policies.
- **Built-in cost guardrails**: Atomic DynamoDB daily upload cap (default 50/day), API Gateway throttling (`5 req/s`), and 7-day S3 object expiration.
- **Zero Python dependencies**: Uses only `boto3` (built into the AWS Lambda runtime).
- **Clean teardown**: `terraform destroy` removes everything (including uploaded S3 objects).

## Project Structure

```text
.
├── frontend/
│   └── index.html         # Single-file web UI hosted in S3 behind CloudFront
├── lambda/
│   ├── process_image.py   # S3 trigger -> Rekognition -> DynamoDB
│   └── api.py             # Presigned upload URLs and results JSON API
└── terraform/
    ├── main.tf            # Providers & default tags
    ├── variables.tf       # Region and project name
    ├── storage.tf         # Private S3 uploads bucket + DynamoDB table
    ├── lambdas.tf         # Lambda functions, zip packaging, IAM roles, S3 trigger
    ├── api.tf             # HTTP API Gateway + routes + throttling
    ├── cdn.tf             # Private S3 frontend bucket + CloudFront distribution (OAC)
    └── outputs.tf         # Public CloudFront URL and resource names
```

## Quick Start

### Option 1: Try the Live App
Open **[https://dj5zxrim5s0rt.cloudfront.net](https://dj5zxrim5s0rt.cloudfront.net)** in your browser, choose any JPEG or PNG (up to 5 MB), and click **Upload & Analyze** — no setup or AWS account required.

### Option 2: Deploy Your Own Copy with Terraform

**Prerequisites:** AWS account, [AWS CLI](https://aws.amazon.com/cli/) (`aws configure`), and [Terraform](https://developer.hashicorp.com/terraform) (`>= 1.5`).

1. **Deploy**
   ```bash
   cd terraform
   terraform init
   terraform apply
   ```
   Terraform outputs your own public CloudFront `app_url` *(initial CloudFront creation takes ~3–5 minutes)*.

2. **Use It**
   - **Web UI:** Open `app_url` in any browser, choose a JPEG or PNG, and click **Upload & Analyze**.
   - **CLI upload (optional):**
     ```bash
     aws s3 cp /path/to/photo.jpg s3://<s3_bucket_name>/photo.jpg
     ```
   - **JSON API endpoints (via CloudFront or API Gateway):**
     - `GET /uploads` — list recent analyzed images and labels
     - `GET /uploads/{id}` — get a single image's labels
     - `POST /upload-url` — generate a presigned S3 upload POST policy

3. **Tear Down**
   ```bash
   cd terraform
   terraform destroy
   ```

---
