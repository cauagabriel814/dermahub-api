"""Upload images to MinIO and return public URLs."""
import io
import uuid
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, File, UploadFile
from minio import Minio

from app.core.config import settings
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/uploads", tags=["uploads"])


def _get_minio_client() -> Minio:
    parsed = urlparse(settings.MINIO_ENDPOINT)
    host = parsed.hostname or settings.MINIO_ENDPOINT.replace("https://", "").replace("http://", "")
    port = parsed.port
    secure = parsed.scheme == "https"
    endpoint = f"{host}:{port}" if port else host

    return Minio(
        endpoint,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=secure,
    )


def _ensure_bucket(client: Minio) -> None:
    bucket = settings.MINIO_BUCKET
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
    # Set public read policy so WhatsApp can fetch images
    import json
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"AWS": ["*"]},
                "Action": ["s3:GetObject"],
                "Resource": [f"arn:aws:s3:::{bucket}/*"],
            }
        ],
    }
    client.set_bucket_policy(bucket, json.dumps(policy))


@router.post("")
async def upload_file(
    file: UploadFile = File(...),
    _current_user: User = Depends(get_current_user),
):
    client = _get_minio_client()
    _ensure_bucket(client)

    ext = file.filename.rsplit(".", 1)[-1] if file.filename and "." in file.filename else "jpg"
    object_name = f"images/{uuid.uuid4().hex}.{ext}"

    content = await file.read()
    content_type = file.content_type or "image/jpeg"

    client.put_object(
        settings.MINIO_BUCKET,
        object_name,
        io.BytesIO(content),
        length=len(content),
        content_type=content_type,
    )

    public_url = f"{settings.MINIO_PUBLIC_URL.rstrip('/')}/{settings.MINIO_BUCKET}/{object_name}"

    return {"url": public_url, "object_name": object_name}
