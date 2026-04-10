import os
from pathlib import Path

from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

# ── Paths ────────────────────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
SNAPSHOTS_DIR = DATA_DIR / "snapshots"
MARKETS_DIR = DATA_DIR / "markets"
DB_PATH = DATA_DIR / "sfr.db"


def ensure_dirs() -> None:
    """Create required runtime directories. Call once at CLI startup."""
    DATA_DIR.mkdir(exist_ok=True)
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    MARKETS_DIR.mkdir(parents=True, exist_ok=True)


# ── API ──────────────────────────────────────────────────────────────────────

API_URL = "https://www.americanave.com/api/metro/all"

# RentCast API
RENTCAST_API_KEY = os.getenv("RENTCAST_API_KEY", "")
RENTCAST_API_URL = "https://api.rentcast.io/v1/markets"


DEFAULT_HEADERS = {
    "accept": "*/*",
    "accept-language": "en-US,en;q=0.9",
    "dnt": "1",
    "priority": "u=1, i",
    "referer": "https://www.americanave.com/",
    "sec-ch-ua": '"Chromium";v="146", "Not-A.Brand";v="24", "Google Chrome";v="146"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"macOS"',
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "user-agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/146.0.0.0 Safari/537.36"
    ),
}

# ── Diff tracking ────────────────────────────────────────────────────────────

# Fields compared during diff (flat column names from the listings table)
TRACKED_FIELDS = [
    "rent",
    "available_date",
    "listing_date",
    "is_available",
    "is_reserved",
    "is_tourable",
    "is_pending_rfta",
    "has_promotion",
    "price_drop",
    "discount",
    "features",
    "photo_count",
    "metro_code",
    "bedrooms",
    "bathrooms",
    "unit_size",
    "address_line1",
    "city",
    "state",
    "postal_code",
]
