output "app_url" {
  description = "Public URL for the web UI and HTTP API"
  value       = aws_apigatewayv2_api.main.api_endpoint
}

output "s3_bucket_name" {
  description = "S3 bucket name (also supports direct `aws s3 cp` uploads)"
  value       = aws_s3_bucket.uploads.bucket
}

output "dynamodb_table_name" {
  description = "DynamoDB table storing image analysis results"
  value       = aws_dynamodb_table.uploads.name
}
