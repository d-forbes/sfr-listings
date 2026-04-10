"""Client for fetching market data from the RentCast API."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from sfr.config import RENTCAST_API_KEY, RENTCAST_API_URL

_log = logging.getLogger(__name__)

_MAX_RETRIES = 3
_RETRY_BASE_DELAY = 1.0


class RentCastClient:
    """HTTP client for the RentCast Market API."""

    def __init__(
        self,
        api_key: str = RENTCAST_API_KEY,
        base_url: str = RENTCAST_API_URL,
        timeout: float = 30.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url
        self.timeout = timeout
        self.headers = {
            "X-Api-Key": self.api_key,
            "Accept": "application/json",
        }

    def _fetch_with_retry(self, params: dict[str, str]) -> httpx.Response:
        """Fetch market data with retry logic and rate limiting."""
        with httpx.Client(timeout=self.timeout) as client:
            for attempt in range(_MAX_RETRIES):
                try:
                    response = client.get(self.base_url, headers=self.headers, params=params)
                    response.raise_for_status()
                    return response
                except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                    is_last = attempt == _MAX_RETRIES - 1
                    is_client_err = (
                        isinstance(exc, httpx.HTTPStatusError)
                        and exc.response.status_code < 500
                        and exc.response.status_code != 429
                    )

                    if is_last or is_client_err:
                        _log.error("RentCast API error: %s", exc)
                        raise

                    delay = _RETRY_BASE_DELAY * (2**attempt)
                    _log.warning(
                        "RentCast fetch failed (attempt %d/%d), retrying in %.1fs...",
                        attempt + 1,
                        _MAX_RETRIES,
                        delay,
                    )
                    time.sleep(delay)
        raise RuntimeError("Unreachable")

    def get_market_averages(self, zip_code: str) -> list[dict[str, Any]]:
        """Fetch rental averages for a specific zip code.

        Returns a list of records with keys: zip_code, bedrooms, average_rent.
        """
        params = {
            "zipCode": zip_code,
            "dataType": "Rental",
        }

        try:
            response = self._fetch_with_retry(params)
            data = response.json()
            rental_data = data.get("rentalData", {})
            data_by_bedrooms = rental_data.get("dataByBedrooms", [])

            if not data_by_bedrooms:
                _log.warning("[%s] No rental bedroom data found.", zip_code)
                return []

            results = []
            for room_data in data_by_bedrooms:
                bedrooms = room_data.get("bedrooms")
                avg_rent = room_data.get("averageRent", room_data.get("averagePrice"))

                results.append(
                    {
                        "zip_code": zip_code,
                        "bedrooms": "Studio" if bedrooms == 0 else f"{bedrooms} Bed",
                        "average_rent": avg_rent,
                    }
                )

            # Respect rate limit (matching user's original script idiom)
            time.sleep(0.2)
            return results

        except Exception as e:
            _log.error("[%s] Error fetching RentCast data: %r", zip_code, e)
            return []
