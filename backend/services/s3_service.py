import logging
import re
import shutil
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from config import get_settings

logger = logging.getLogger(__name__)

MAX_VIDEO_UPLOAD_BYTES = 200 * 1024 * 1024  # 200 MB MVP limit
MIN_PRESIGNED_TTL_SEC = 60
MAX_PRESIGNED_TTL_SEC = 3600
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm"}
ALLOWED_VIDEO_CONTENT_TYPES = {"video/mp4", "video/quicktime", "video/webm"}


def _clamp_ttl(expires_in: int) -> int:
    return max(MIN_PRESIGNED_TTL_SEC, min(int(expires_in), MAX_PRESIGNED_TTL_SEC))


def _redact_url_for_log(url: str) -> str:
    parsed = urlsplit(url)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"


def validate_video_upload(
    filename: str,
    content_type: str = "video/mp4",
    file_size_bytes: Optional[int] = None,
    max_bytes: int = MAX_VIDEO_UPLOAD_BYTES,
    allowed_extensions: Optional[set[str]] = None,
    allowed_content_types: Optional[set[str]] = None,
) -> tuple[str, str]:
    """Validate upload filename, MIME type, and optional byte size."""
    clean_name = Path(filename or "").name.strip()
    if not clean_name:
        raise ValueError("Video filename cannot be empty.")

    ext = Path(clean_name).suffix.lower()
    valid_exts = allowed_extensions or ALLOWED_VIDEO_EXTENSIONS
    if ext not in valid_exts:
        allowed_label = ", ".join(sorted(valid_exts))
        raise ValueError(
            f"Unsupported video format '{ext or 'unknown'}'. Allowed: {allowed_label}."
        )

    normalized_ct = (content_type or "video/mp4").split(";")[0].strip().lower()
    valid_cts = allowed_content_types or ALLOWED_VIDEO_CONTENT_TYPES
    if normalized_ct not in valid_cts:
        allowed_ct_label = ", ".join(sorted(valid_cts))
        raise ValueError(
            f"Unsupported content type '{normalized_ct}'. Allowed: {allowed_ct_label}."
        )

    if file_size_bytes is not None:
        if file_size_bytes <= 0:
            raise ValueError("Uploaded video file cannot be empty.")
        if file_size_bytes > max_bytes:
            max_mb = round(max_bytes / (1024 * 1024))
            raise ValueError(
                f"Video size exceeds the {max_mb} MB limit."
            )

    return clean_name, normalized_ct


def build_safe_s3_key(job_id: str, filename: str, prefix: str = "uploads") -> str:
    """Construct a traversal-safe S3 object key scoped under prefix/job_id."""
    safe_job = re.sub(r"[^A-Za-z0-9._-]+", "_", (job_id or "").strip()).strip("._")
    if not safe_job:
        raise ValueError("Invalid job_id for S3 key.")

    base = Path(filename or "").name
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "cooking_video.mp4"
    safe_prefix = re.sub(r"[^A-Za-z0-9/_-]+", "", prefix).strip("/")
    return f"{safe_prefix}/{safe_job}/{safe_name}" if safe_prefix else f"{safe_job}/{safe_name}"


def validate_s3_key(s3_key: str, expected_prefix: Optional[str] = None) -> str:
    """Reject empty keys, leading slashes, null bytes, and path traversal segments."""
    if not s3_key or "\x00" in s3_key:
        raise ValueError("Invalid S3 object key.")
    normalized = s3_key.strip()
    if normalized.startswith("/") or ".." in normalized.split("/"):
        raise ValueError(f"Unsafe S3 object key rejected: '{s3_key}'.")
    if expected_prefix and not normalized.startswith(expected_prefix):
        raise ValueError(
            f"S3 object key '{s3_key}' must start with '{expected_prefix}'."
        )
    return normalized


def resolve_service_region(service_name: str, settings_obj: object | None = None) -> str:
    """Resolve the configured AWS region for a given service with fallback to AWS_REGION."""
    cfg = settings_obj or get_settings()
    svc = (service_name or "").lower()
    if svc == "s3":
        return getattr(cfg, "s3_region", "") or getattr(cfg, "aws_region", "ap-southeast-2")
    if svc == "transcribe":
        return (
            getattr(cfg, "transcribe_region", "")
            or getattr(cfg, "s3_region", "")
            or getattr(cfg, "aws_region", "ap-southeast-2")
        )
    if svc in {"bedrock", "bedrock-runtime"}:
        return getattr(cfg, "bedrock_region", "") or getattr(cfg, "aws_region", "us-west-2")
    return getattr(cfg, "aws_region", "ap-southeast-2")


def get_boto3_client(
    service_name: str,
    require_bucket: bool = True,
    region_name: Optional[str] = None,
):
    """Build a bounded Boto3 client using static keys, AWS_PROFILE, or default SDK chain."""
    settings = get_settings()
    if require_bucket and not settings.s3_bucket_name:
        raise RuntimeError("S3_BUCKET_NAME is not configured.")

    target_region = region_name or resolve_service_region(service_name, settings)
    boto_config = Config(
        signature_version="s3v4",
        connect_timeout=10,
        read_timeout=60,
        retries={"max_attempts": 3, "mode": "standard"},
    )

    if settings.aws_access_key_id and settings.aws_secret_access_key:
        client_kwargs: dict[str, object] = {
            "region_name": target_region,
            "aws_access_key_id": settings.aws_access_key_id,
            "aws_secret_access_key": settings.aws_secret_access_key,
            "config": boto_config,
        }
        if getattr(settings, "aws_session_token", ""):
            client_kwargs["aws_session_token"] = settings.aws_session_token
        return boto3.client(service_name, **client_kwargs)

    session_kwargs: dict[str, str] = {"region_name": target_region}
    if getattr(settings, "aws_profile", ""):
        session_kwargs["profile_name"] = settings.aws_profile

    session = boto3.Session(**session_kwargs)
    if session.get_credentials() is None:
        raise RuntimeError(
            "AWS credentials not found in .env or default Boto3 credential chain."
        )
    return session.client(service_name, config=boto_config)


def generate_presigned_put_url(
    s3_key: str,
    content_type: str = "video/mp4",
    expires_in: int = 900,
    content_length: Optional[int] = None,
) -> str:
    """Generate a short-lived private S3 presigned PUT URL with bounded TTL."""
    settings = get_settings()
    safe_key = validate_s3_key(s3_key)
    ttl = _clamp_ttl(expires_in)
    s3 = get_boto3_client("s3")

    params: dict[str, object] = {
        "Bucket": settings.s3_bucket_name,
        "Key": safe_key,
        "ContentType": content_type,
    }
    if content_length is not None:
        if content_length <= 0 or content_length > MAX_VIDEO_UPLOAD_BYTES:
            raise ValueError("Content length is outside allowed upload bounds.")
        params["ContentLength"] = content_length

    try:
        logger.info(
            "Generating presigned PUT URL for s3://%s/%s (ttl=%ds)",
            settings.s3_bucket_name,
            safe_key,
            ttl,
        )
        return s3.generate_presigned_url(
            ClientMethod="put_object",
            Params=params,
            ExpiresIn=ttl,
        )
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to generate presigned PUT URL for %s", safe_key)
        raise RuntimeError(f"S3 presigned PUT generation failed: {exc}") from exc


def generate_presigned_get_url(
    s3_key: str,
    expires_in: int = 900,
) -> str:
    """Generate a short-lived private S3 presigned GET URL without persisting it."""
    settings = get_settings()
    safe_key = validate_s3_key(s3_key)
    ttl = _clamp_ttl(expires_in)
    s3 = get_boto3_client("s3")
    try:
        url = s3.generate_presigned_url(
            ClientMethod="get_object",
            Params={
                "Bucket": settings.s3_bucket_name,
                "Key": safe_key,
            },
            ExpiresIn=ttl,
        )
        logger.debug(
            "Generated short-lived GET URL for %s (ttl=%ds)",
            _redact_url_for_log(url),
            ttl,
        )
        return url
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to generate presigned GET URL for %s", safe_key)
        raise RuntimeError(f"S3 presigned GET generation failed: {exc}") from exc


def ensure_s3_object_exists(
    s3_key: str,
    max_bytes: Optional[int] = MAX_VIDEO_UPLOAD_BYTES,
) -> dict[str, object]:
    """Verify the uploaded object exists in private S3 and meets size limits."""
    settings = get_settings()
    safe_key = validate_s3_key(s3_key)
    s3 = get_boto3_client("s3")
    try:
        logger.info(
            "Checking S3 object existence: s3://%s/%s",
            settings.s3_bucket_name,
            safe_key,
        )
        head = s3.head_object(Bucket=settings.s3_bucket_name, Key=safe_key)
    except (BotoCoreError, ClientError) as exc:
        logger.exception("S3 object not found or inaccessible: %s", safe_key)
        raise FileNotFoundError(
            f"Uploaded video not found in S3 at '{safe_key}'. Ensure the PUT upload completed."
        ) from exc

    size_bytes = head.get("ContentLength")
    if isinstance(size_bytes, int):
        if size_bytes <= 0:
            raise ValueError(f"Uploaded S3 object '{safe_key}' is empty.")
        if max_bytes is not None and size_bytes > max_bytes:
            raise ValueError(
                f"Uploaded S3 object '{safe_key}' ({size_bytes} bytes) exceeds limit ({max_bytes} bytes)."
            )

    return {
        "s3_key": safe_key,
        "content_length": size_bytes,
        "content_type": head.get("ContentType"),
        "etag": head.get("ETag"),
    }


def download_file_from_s3(s3_key: str, destination: Path) -> Path:
    settings = get_settings()
    safe_key = validate_s3_key(s3_key)
    s3 = get_boto3_client("s3")
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        logger.info(
            "Downloading s3://%s/%s -> %s",
            settings.s3_bucket_name,
            safe_key,
            destination,
        )
        s3.download_file(settings.s3_bucket_name, safe_key, str(destination))
        return destination
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to download s3://%s/%s", settings.s3_bucket_name, safe_key)
        raise RuntimeError(f"S3 download failed for '{safe_key}': {exc}") from exc


def upload_file_to_s3(
    local_path: Path,
    s3_key: str,
    content_type: Optional[str] = "image/jpeg",
    return_presigned_url: bool = True,
    expires_in: int = 900,
) -> str:
    """Upload a local file to private S3. Returns short-lived URL or s3_key."""
    settings = get_settings()
    safe_key = validate_s3_key(s3_key)
    s3 = get_boto3_client("s3")
    extra_args = {"ContentType": content_type} if content_type else {}
    try:
        logger.info(
            "Uploading %s -> s3://%s/%s",
            local_path,
            settings.s3_bucket_name,
            safe_key,
        )
        s3.upload_file(
            str(local_path),
            settings.s3_bucket_name,
            safe_key,
            ExtraArgs=extra_args,
        )
        if return_presigned_url:
            return generate_presigned_get_url(safe_key, expires_in=expires_in)
        return safe_key
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to upload %s to S3", local_path)
        raise RuntimeError(f"S3 upload failed for '{safe_key}': {exc}") from exc


def cleanup_temp_dir(path: Path) -> None:
    """Safely remove temporary job media files."""
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
