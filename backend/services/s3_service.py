import logging
from pathlib import Path
from typing import Optional

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from config import get_settings

logger = logging.getLogger(__name__)


def get_boto3_client(service_name: str):
    settings = get_settings()
    if not settings.aws_configured():
        raise RuntimeError(
            "AWS credentials or S3_BUCKET_NAME are not configured in root .env."
        )
    return boto3.client(
        service_name,
        region_name=settings.aws_region,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
        config=Config(signature_version="s3v4", retries={"max_attempts": 3}),
    )


def generate_presigned_put_url(
    s3_key: str,
    content_type: str,
    expires_in: int = 900,
) -> str:
    settings = get_settings()
    s3 = get_boto3_client("s3")
    try:
        logger.info("Generating presigned PUT URL for s3://%s/%s", settings.s3_bucket_name, s3_key)
        return s3.generate_presigned_url(
            ClientMethod="put_object",
            Params={
                "Bucket": settings.s3_bucket_name,
                "Key": s3_key,
                "ContentType": content_type,
            },
            ExpiresIn=expires_in,
        )
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to generate presigned PUT URL for %s", s3_key)
        raise RuntimeError(f"S3 presigned PUT generation failed: {exc}") from exc


def generate_presigned_get_url(
    s3_key: str,
    expires_in: int = 3600,
) -> str:
    settings = get_settings()
    s3 = get_boto3_client("s3")
    try:
        return s3.generate_presigned_url(
            ClientMethod="get_object",
            Params={
                "Bucket": settings.s3_bucket_name,
                "Key": s3_key,
            },
            ExpiresIn=expires_in,
        )
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to generate presigned GET URL for %s", s3_key)
        raise RuntimeError(f"S3 presigned GET generation failed: {exc}") from exc


def ensure_s3_object_exists(s3_key: str) -> None:
    settings = get_settings()
    s3 = get_boto3_client("s3")
    try:
        logger.info("Checking S3 object existence: s3://%s/%s", settings.s3_bucket_name, s3_key)
        s3.head_object(Bucket=settings.s3_bucket_name, Key=s3_key)
    except (BotoCoreError, ClientError) as exc:
        logger.exception("S3 object not found or inaccessible: %s", s3_key)
        raise FileNotFoundError(
            f"Uploaded video not found in S3 at '{s3_key}'. Ensure the PUT upload completed."
        ) from exc


def download_file_from_s3(s3_key: str, destination: Path) -> Path:
    settings = get_settings()
    s3 = get_boto3_client("s3")
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        logger.info(
            "Downloading s3://%s/%s -> %s",
            settings.s3_bucket_name,
            s3_key,
            destination,
        )
        s3.download_file(settings.s3_bucket_name, s3_key, str(destination))
        return destination
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to download s3://%s/%s", settings.s3_bucket_name, s3_key)
        raise RuntimeError(f"S3 download failed for '{s3_key}': {exc}") from exc


def upload_file_to_s3(
    local_path: Path,
    s3_key: str,
    content_type: Optional[str] = "image/jpeg",
) -> str:
    settings = get_settings()
    s3 = get_boto3_client("s3")
    extra_args = {"ContentType": content_type} if content_type else {}
    try:
        logger.info(
            "Uploading %s -> s3://%s/%s",
            local_path,
            settings.s3_bucket_name,
            s3_key,
        )
        s3.upload_file(
            str(local_path),
            settings.s3_bucket_name,
            s3_key,
            ExtraArgs=extra_args,
        )
        return generate_presigned_get_url(s3_key)
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to upload %s to S3", local_path)
        raise RuntimeError(f"S3 upload failed for '{s3_key}': {exc}") from exc
