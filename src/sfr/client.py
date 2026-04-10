"""HTTP client for fetching listings from the American Avenue API."""

from __future__ import annotations

import gzip
import json
import logging
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from sfr.config import API_URL, DEFAULT_HEADERS, SNAPSHOTS_DIR

_log = logging.getLogger(__name__)

_MAX_RETRIES = 3
_RETRY_BASE_DELAY = 2.0  # seconds; doubled on each subsequent attempt


def _fetch_with_retry(url: str, headers: dict[str, str], timeout: float) -> httpx.Response:
    """GET url retrying up to _MAX_RETRIES times with exponential back-off on transient errors."""
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        for attempt in range(_MAX_RETRIES):
            try:
                response = client.get(url, headers=headers)
                response.raise_for_status()
                return response
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                is_last = attempt == _MAX_RETRIES - 1
                is_client_err = (
                    isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500
                )
                if is_last or is_client_err:
                    raise
                delay = _RETRY_BASE_DELAY * (2**attempt)
                _log.warning(
                    "Fetch attempt %d/%d failed, retrying in %.0fs: %s",
                    attempt + 1,
                    _MAX_RETRIES,
                    delay,
                    exc,
                )
                time.sleep(delay)
    raise AssertionError("unreachable")  # pragma: no cover


def fetch_listings(
    url: str = API_URL,
    headers: dict[str, str] | None = None,
    timeout: float = 60.0,
) -> tuple[dict[str, Any], Path]:
    """Fetch all listings from the API.

    Returns:
        A tuple of (parsed JSON data, path to saved snapshot file).
    """
    hdrs = headers or DEFAULT_HEADERS.copy()

    response = _fetch_with_retry(url, hdrs, timeout)
    data = response.json()

    # Save raw snapshot (gzipped)
    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    snapshot_path = SNAPSHOTS_DIR / f"{timestamp}.json.gz"
    with gzip.open(snapshot_path, "wt", encoding="utf-8") as f:
        json.dump(data, f)

    return data, snapshot_path


def load_from_file(file_path: str | Path) -> dict[str, Any]:
    """Load listings data from an existing JSON file.

    Supports both plain ``.json`` and gzipped ``.json.gz`` files.

    Args:
        file_path: Path to the JSON file.

    Returns:
        Parsed JSON data.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        return json.load(f)  # type: ignore[no-any-return]
