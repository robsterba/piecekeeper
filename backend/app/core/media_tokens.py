"""Signed media URLs (build plan §8: "signed URLs when S3").

Photos are private (workspace-scoped), but ``<img>`` tags cannot send an
Authorization header. So media is served by signature: the API issues a
short-lived HMAC-signed URL (same shape as an S3 presigned URL), and the media
route validates the signature instead of the bearer token. This keeps local
volume and future S3 serving identical from the client's point of view.

Not custom crypto: standard HMAC-SHA256 keyed with the configured JWT secret.
"""

import base64
import hmac
import time
from hashlib import sha256

# Signed URLs are refreshed by the app on every render; 10 minutes is far
# longer than a gallery view needs but short enough to bound exposure.
MEDIA_URL_TTL_SECONDS = 600


def _sign(photo_id: str, expires_at: int) -> str:
    from app.core.config import get_settings

    key = get_settings().jwt_secret.encode("utf-8")
    return (
        base64.urlsafe_b64encode(
            hmac.new(key, f"{photo_id}:{expires_at}".encode(), sha256).digest()
        )
        .decode("ascii")
        .rstrip("=")
    )


def sign_photo_url(
    photo_id: str,
    *,
    variant: str,
    base_path: str,
    ttl_seconds: int = MEDIA_URL_TTL_SECONDS,
) -> str:
    """Build a GET URL for a photo variant with an embedded expiring signature."""
    expires_at = int(time.time()) + ttl_seconds
    sig = _sign(photo_id, expires_at)
    return f"{base_path}?variant={variant}&exp={expires_at}&sig={sig}"


def verify_photo_signature(photo_id: str, expires_at: int, signature: str) -> bool:
    """Constant-time check that a media URL signature is valid and unexpired."""
    if expires_at < int(time.time()):
        return False
    return hmac.compare_digest(_sign(photo_id, expires_at), signature)
