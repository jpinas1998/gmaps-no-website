"""Image downloads: complete, or nothing at all."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import requests

from ..utils.logging import get_logger

logger = get_logger()

_MAX_BYTES = 15_000_000
_EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def upgrade_resolution(url: str, size: int = 1600) -> str:
    """Rewrite the size carried by Google photo URLs."""
    url = re.sub(r"=w\d+-h\d+(-[a-z0-9-]+)?$", f"=w{size}-h{size}", url)
    return re.sub(r"=s\d+(-[a-z0-9-]+)?$", f"=s{size}", url)


def download_image(url: str, dest_dir: Path, timeout: float = 20.0) -> Path | None:
    """Return the local path, or ``None`` on failure."""
    if not url.startswith("https://"):
        return None
    digest = hashlib.sha256(url.encode()).hexdigest()[:16]
    for done in dest_dir.glob(f"{digest}.*"):
        if done.suffix != ".part":
            return done
    dest_dir.mkdir(parents=True, exist_ok=True)
    partial = dest_dir / f"{digest}.part"
    try:
        with requests.get(upgrade_resolution(url), timeout=timeout, stream=True) as resp:
            resp.raise_for_status()
            kind = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
            if kind not in _EXTENSIONS:
                raise ValueError(f"not an image ({kind or 'no type'})")
            size = 0
            with partial.open("wb") as fh:
                for chunk in resp.iter_content(chunk_size=65536):
                    size += len(chunk)
                    if size > _MAX_BYTES:
                        raise ValueError("image too large")
                    fh.write(chunk)
        return partial.replace(dest_dir / f"{digest}{_EXTENSIONS[kind]}")
    except (requests.RequestException, OSError, ValueError) as exc:
        logger.warning("Could not download an image (%s)", exc)
        partial.unlink(missing_ok=True)
        return None
