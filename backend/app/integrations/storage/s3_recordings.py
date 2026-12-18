"""Call recording & consent audio storage with 90-day retention & S3 signed URL support."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings


def _get_boto3_client(region_name: str):
    try:
        import boto3  # type: ignore

        return boto3.client("s3", region_name=region_name)
    except Exception:
        return None


class RecordingStorageService:
    def __init__(self, local_dir: str | None = None, *, s3_client: Any = None) -> None:
        if local_dir:
            self.local_root = Path(local_dir)
        else:
            self.local_root = Path(__file__).resolve().parents[3] / "data" / "recordings"
        self.local_root.mkdir(parents=True, exist_ok=True)
        self._s3_client = s3_client

    def save_local_recording(self, tenant_id: str, call_id: str, content: bytes, ext: str = "mp3") -> str:
        rel_key = f"{tenant_id}/calls/{call_id}.{ext}"
        target = self.local_root / rel_key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        if settings.s3_bucket.strip():
            client = self._s3_client or _get_boto3_client(settings.s3_region)
            if client is not None:
                client.put_object(
                    Bucket=settings.s3_bucket.strip(),
                    Key=rel_key,
                    Body=content,
                    ContentType=f"audio/{ext}",
                )
        return rel_key

    async def download_and_store_url(
        self,
        *,
        tenant_id: str,
        call_id: str,
        recording_url: str,
        ext: str = "mp3",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> str | None:
        if not recording_url.strip():
            return None
        async with httpx.AsyncClient(transport=transport, timeout=20.0, follow_redirects=True) as client:
            res = await client.get(recording_url.strip())
            if res.status_code >= 400 or not res.content:
                return None
            return self.save_local_recording(tenant_id, call_id, res.content, ext=ext)

    def is_within_retention(self, started_at: datetime, retention_days: int | None = None) -> bool:
        days = retention_days or settings.recording_retention_days
        started_utc = started_at if started_at.tzinfo else started_at.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) <= (started_utc + timedelta(days=days))

    def get_signed_playback_url(self, object_key: str, *, started_at: datetime | None = None, expires_seconds: int = 900) -> str | None:
        if started_at and not self.is_within_retention(started_at):
            return None
        if settings.s3_bucket.strip():
            client = self._s3_client or _get_boto3_client(settings.s3_region)
            if client is not None and hasattr(client, "generate_presigned_url"):
                return client.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": settings.s3_bucket.strip(), "Key": object_key},
                    ExpiresIn=expires_seconds,
                )
        expires = int((datetime.now(timezone.utc) + timedelta(seconds=expires_seconds)).timestamp())
        sig = hmac.new(
            settings.jwt_secret.encode("utf-8"),
            f"{object_key}:{expires}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:24]
        if settings.s3_bucket:
            return f"https://{settings.s3_bucket}.s3.{settings.s3_region}.amazonaws.com/{object_key}?expires={expires}&sig={sig}"
        return f"/api/v1/calls/recordings/{object_key}?expires={expires}&sig={sig}"
