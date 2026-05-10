"""
The Odds API integration (https://the-odds-api.com/).
Fetches live and pre-match odds from multiple bookmakers.
"""
from typing import Any, Dict, List, Optional
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.core.config import settings
from app.core.logging import logger
from app.ingestion.normalizer import NormalizedOdds


SPORT_KEY = "soccer"
REGIONS = "uk,eu,us"
MARKETS = "h2h,totals,btts"


class OddsAPIClient:
    BASE_URL = settings.ODDS_API_BASE_URL

    def __init__(self):
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.BASE_URL,
                timeout=httpx.Timeout(30.0),
            )
        return self._client

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        retry=retry_if_exception_type(httpx.HTTPError),
    )
    async def get_live_odds(self, sport_key: str = SPORT_KEY) -> List[Dict]:
        """Get all live odds for a sport. Returns raw API response."""
        client = await self._get_client()
        try:
            resp = await client.get(
                f"/sports/{sport_key}/odds",
                params={
                    "apiKey": settings.ODDS_API_KEY,
                    "regions": REGIONS,
                    "markets": MARKETS,
                    "oddsFormat": "decimal",
                    "commenceTimeFrom": None,
                },
            )
            resp.raise_for_status()
            remaining = resp.headers.get("x-requests-remaining", "?")
            used = resp.headers.get("x-requests-used", "?")
            logger.debug("odds_api_quota", remaining=remaining, used=used)
            return resp.json()
        except httpx.HTTPStatusError as e:
            logger.error("odds_api_http_error", status=e.response.status_code)
            raise

    def normalize_odds(self, raw_event: Dict, match_external_id: int) -> List[NormalizedOdds]:
        """Convert a single Odds API event into normalized odds per bookmaker."""
        results: List[NormalizedOdds] = []

        for bookmaker in raw_event.get("bookmakers", []):
            bm_key = bookmaker["key"]
            norm = NormalizedOdds(match_external_id=match_external_id, bookmaker=bm_key)

            for market in bookmaker.get("markets", []):
                key = market["key"]
                outcomes = {o["name"]: o["price"] for o in market.get("outcomes", [])}

                if key == "h2h":
                    norm.home_win = outcomes.get(raw_event.get("home_team"))
                    norm.away_win = outcomes.get(raw_event.get("away_team"))
                    norm.draw = outcomes.get("Draw")

                elif key == "totals":
                    for outcome in market.get("outcomes", []):
                        if outcome["name"] == "Over":
                            point = outcome.get("point", 0)
                            if point == 2.5:
                                norm.over_25 = outcome["price"]
                            elif point == 3.5:
                                norm.over_35 = outcome["price"]
                        elif outcome["name"] == "Under":
                            point = outcome.get("point", 0)
                            if point == 2.5:
                                norm.under_25 = outcome["price"]
                            elif point == 3.5:
                                norm.under_35 = outcome["price"]

                elif key == "btts":
                    norm.btts_yes = outcomes.get("Yes")
                    norm.btts_no = outcomes.get("No")

            results.append(norm)

        return results

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()
