"""Register PhotoBooth URLs and publish completed Dropbox links to Cloudflare."""

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .config import CLOUDFLARE_API_SECRET, CLOUDFLARE_WORKER_URL
from .logging_utils import log

_REQUEST_TIMEOUT_SECONDS = 15
_PHOTO_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{6,64}$")


def _request_json(path: str, payload: dict) -> dict:
    if not CLOUDFLARE_API_SECRET:
        raise RuntimeError("PHOTOBOOTH_CLOUDFLARE_API_SECRET is not configured")

    request = Request(
        f"{CLOUDFLARE_WORKER_URL}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {CLOUDFLARE_API_SECRET}",
            "User-Agent": "PhotoBooth/1.0",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=_REQUEST_TIMEOUT_SECONDS) as response:
            body = response.read().decode("utf-8")
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Cloudflare request {path} failed with HTTP {exc.code}: {detail}"
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Cloudflare request {path} failed: {exc}") from exc

    try:
        result = json.loads(body)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Cloudflare returned invalid JSON for {path}") from exc

    if not isinstance(result, dict) or not result.get("success"):
        raise RuntimeError(f"Cloudflare rejected {path}: {result}")

    return result


def register_photo(photo_id: str) -> str:
    """Register a photo as uploading and return its permanent visitor URL."""
    if not _PHOTO_ID_PATTERN.fullmatch(photo_id):
        raise ValueError("Invalid PhotoBooth photo ID")

    _request_json("/api/register", {"id": photo_id})
    return f"{CLOUDFLARE_WORKER_URL}/p/{photo_id}"


def mark_photo_ready(photo_id: str, dropbox_url: str) -> None:
    """Publish the Dropbox shared URL for a previously registered photo."""
    if not _PHOTO_ID_PATTERN.fullmatch(photo_id):
        raise ValueError("Invalid PhotoBooth photo ID")
    if not isinstance(dropbox_url, str) or not dropbox_url.startswith("https://"):
        raise ValueError("Invalid Dropbox shared URL")

    _request_json(
        "/api/ready",
        {"id": photo_id, "dropbox_url": dropbox_url},
    )
