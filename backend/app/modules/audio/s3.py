from typing import Any

import boto3
from botocore.exceptions import ClientError

from app.core.config import get_settings


class S3AudioService:
    """Small S3 adapter for presigned audio uploads and object verification."""

    def __init__(self, client: Any | None = None, bucket_name: str | None = None):
        settings = get_settings()
        self.bucket_name = bucket_name or settings.s3_bucket_name
        if not self.bucket_name:
            raise ValueError("S3_BUCKET_NAME must be configured to issue upload URLs")
        self.client = client or boto3.client("s3", region_name=settings.aws_region)

    def create_upload_url(
        self, key: str, content_type: str, file_size_bytes: int, expires_in: int
    ) -> str:
        return self.client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.bucket_name,
                "Key": key,
                "ContentType": content_type,
                "ContentLength": file_size_bytes,
                "Metadata": {"file-size-bytes": str(file_size_bytes)},
            },
            ExpiresIn=expires_in,
            HttpMethod="PUT",
        )

    def head_object(self, key: str) -> dict[str, Any]:
        return self.client.head_object(Bucket=self.bucket_name, Key=key)

    @staticmethod
    def is_missing_object_error(error: ClientError) -> bool:
        code = error.response.get("Error", {}).get("Code")
        return code in {"404", "NoSuchKey", "NotFound"}
