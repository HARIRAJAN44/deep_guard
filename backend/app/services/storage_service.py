"""
Storage Service — abstraction layer over local/S3 storage.
Handles image file lifecycle, including immediate deletion.
"""
import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from app.config import get_settings

logger = logging.getLogger(__name__)


def _upload_path(file_id: str, ext: str = ".jpg") -> Path:
    settings = get_settings()
    return settings.upload_dir / f"{file_id}{ext}"


def get_image_path(file_id: Optional[str]) -> Optional[Path]:
    """Return local Path for a stored image file_id if it exists."""
    if not file_id or Path(file_id).name != file_id:
        return None
    settings = get_settings()
    if settings.storage_type != "local":
        return None
    for ext in [".jpg", ".jpeg", ".png", ".webp"]:
        path = _upload_path(file_id, ext)
        if path.exists():
            return path
    return None


async def save_image(raw_bytes: bytes, content_type: str) -> str:
    """
    Save image bytes to configured storage.
    Returns a file_id (UUID). Does NOT store original filename.
    """
    ext_map = {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }
    ext = ext_map.get(content_type, ".jpg")
    file_id = str(uuid.uuid4())

    settings = get_settings()
    if settings.storage_type == "local":
        path = _upload_path(file_id, ext)
        path.write_bytes(raw_bytes)
        logger.debug("Saved image %s (%d bytes)", file_id, len(raw_bytes))
    else:
        # S3 stub — implement when S3 credentials are configured
        _upload_to_s3(raw_bytes, file_id, ext, settings)

    return file_id


async def delete_image(file_id: str) -> None:
    """Delete only server-generated image IDs."""
    if str(uuid.UUID(file_id)) != file_id:
        raise ValueError("Invalid upload id")
    settings = get_settings()
    if settings.storage_type == "local":
        for ext in [".jpg", ".jpeg", ".png", ".webp"]:
            path = _upload_path(file_id, ext)
            if path.exists():
                path.unlink(missing_ok=True)
                logger.debug("Deleted image file: %s", path)
                return
    else:
        _delete_from_s3(file_id, settings)


async def delete_image_immediately(file_id: Optional[str]) -> None:
    """Called right after analysis when policy is 'delete_immediately'."""
    if not file_id:
        return
    await delete_image(file_id)
    logger.info("Immediate deletion completed for file_id=%s", file_id)


RETENTION_DAYS = {"delete_immediately": 0, "retain_7d": 7, "retain_30d": 30, "retain_90d": 90}


def expired(row: dict, now: datetime) -> bool:
    days = RETENTION_DAYS.get(row.get("retention_policy"), 0)
    created = row["created_at"]
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return now >= created + timedelta(days=days)


def retained_path(row: dict) -> Optional[Path]:
    if not row.get("storage_path") or row.get("deleted_at") or expired(row, datetime.now(timezone.utc)):
        return None
    return get_image_path(row["storage_path"])


async def cleanup_expired_files() -> int:
    """Use policy captured at upload time. Never sweep unrelated files."""
    from app.db.memory_store import analyses, store_analysis
    if get_settings().storage_type != "local":
        return 0
    now = datetime.now(timezone.utc)
    deleted = 0
    for request_id, row in list(analyses.items()):
        file_id = row.get("storage_path")
        if not file_id or not expired(row, now):
            continue
        try:
            await delete_image(file_id)
        except (ValueError, OSError):
            logger.exception("Could not remove expired upload %s", request_id)
            continue
        store_analysis(request_id, {**row, "storage_path": None})
        deleted += 1
    return deleted


def _upload_to_s3(raw_bytes: bytes, file_id: str, ext: str, settings) -> None:
    """S3 upload stub — implement with boto3 when S3 is configured."""
    raise NotImplementedError("S3 storage not yet configured. Set STORAGE_TYPE=local for development.")


def _delete_from_s3(file_id: str, settings) -> None:
    """S3 delete stub."""
    raise NotImplementedError("S3 storage not yet configured.")
