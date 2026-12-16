output "app_url" {
  description = "Public CloudFront HTTPS URL for the web UI and API"
  value       = "https://${aws_cloudfront_distribution.main.domain_name}"
}

output "api_gateway_url" {
  description = "Direct API Gateway endpoint"
  value       = aws_apigatewayv2_api.main.api_endpoint
}

output "s3_bucket_name" {
  description = "S3 uploads bucket name (also supports direct `aws s3 cp` uploads)"
  value       = aws_s3_bucket.uploads.bucket
}

output "dynamodb_table_name" {
  description = "DynamoDB table storing image analysis results"
  value       = aws_dynamodb_table.uploads.name
}
