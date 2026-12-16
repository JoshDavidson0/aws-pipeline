# --- Shared Lambda Assume-Role Policy ---

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

# =====================================================================
# 1. Image Processor Lambda (S3 -> Rekognition -> DynamoDB)
# =====================================================================

data "archive_file" "process_image" {
  type        = "zip"
  source_file = "${path.module}/../lambda/process_image.py"
  output_path = "${path.module}/process_image.zip"
}

resource "aws_iam_role" "process_image" {
  name               = "${var.project_name}-process-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "process_logs" {
  role       = aws_iam_role.process_image.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "process_image" {
  name = "${var.project_name}-process-policy"
  role = aws_iam_role.process_image.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = "${aws_s3_bucket.uploads.arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = ["rekognition:DetectLabels"]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["dynamodb:PutItem"]
        Resource = aws_dynamodb_table.uploads.arn
      }
    ]
  })
}

resource "aws_lambda_function" "process_image" {
  function_name    = "${var.project_name}-process-image"
  role             = aws_iam_role.process_image.arn
  runtime          = "python3.12"
  handler          = "process_image.lambda_handler"
  filename         = data.archive_file.process_image.output_path
  source_code_hash = data.archive_file.process_image.output_base64sha256
  timeout          = 30

  environment {
    variables = {
      TABLE_NAME = aws_dynamodb_table.uploads.name
    }
  }
}

resource "aws_lambda_permission" "allow_s3" {
  statement_id  = "AllowExecutionFromS3"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.process_image.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.uploads.arn
}

resource "aws_s3_bucket_notification" "uploads" {
  bucket = aws_s3_bucket.uploads.id

  lambda_function {
    lambda_function_arn = aws_lambda_function.process_image.arn
    events              = ["s3:ObjectCreated:*"]
  }

  depends_on = [aws_lambda_permission.allow_s3]
}

# =====================================================================
# 2. Public API + Web UI Lambda
# =====================================================================

data "archive_file" "api" {
  type        = "zip"
  output_path = "${path.module}/api.zip"

  source {
    content  = file("${path.module}/../lambda/api.py")
    filename = "api.py"
  }

  source {
    content  = file("${path.module}/../lambda/index.html")
    filename = "index.html"
  }
}

resource "aws_iam_role" "api" {
  name               = "${var.project_name}-api-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "api_logs" {
  role       = aws_iam_role.api.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "api" {
  name = "${var.project_name}-api-policy"
  role = aws_iam_role.api.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:GetObject"]
        Resource = "${aws_s3_bucket.uploads.arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = ["dynamodb:GetItem", "dynamodb:Scan"]
        Resource = aws_dynamodb_table.uploads.arn
      }
    ]
  })
}

resource "aws_lambda_function" "api" {
  function_name    = "${var.project_name}-api"
  role             = aws_iam_role.api.arn
  runtime          = "python3.12"
  handler          = "api.lambda_handler"
  filename         = data.archive_file.api.output_path
  source_code_hash = data.archive_file.api.output_base64sha256
  timeout          = 15

  environment {
    variables = {
      BUCKET_NAME = aws_s3_bucket.uploads.bucket
      TABLE_NAME  = aws_dynamodb_table.uploads.name
    }
  }
}
