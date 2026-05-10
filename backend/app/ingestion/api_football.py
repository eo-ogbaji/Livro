"""
API-Football v3 integration (https://www.api-football.com/).
Implements live match data ingestion with rate-limiting awareness.
"""
import asyncio
from datetime import datetime, date, timezone
from typing import Any, Dict, List, Optional

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.core.config import settings
from app.core.logging import logger
from app.ingestion.normalizer import (
    NormalizedMatch, NormalizedTeam, NormalizedLeague,
    NormalizedMatchStats, NormalizedMatchEvent, NormalizedOdds,
    API_FOOTBALL_STATUS_MAP,
)


class APIFootballClient:
    BASE_URL = settings.API_FOOTBALL_BASE_URL
    HEADERS = {
        "x-apisports-key": settings.API_FOOTBALL_KEY,
        "x-apisports-host": "v3.football.api-sports.io",
    }
    # Free tier: 100 requests/day; Paid: much higher
    REQUEST_DELAY = 1.0  # seconds between requests

    def __init__(self):
        self._client: Optional[httpx.AsyncClient] = None
        self._last_request_at = 0.0

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.BASE_URL,
                headers=self.HEADERS,
                timeout=httpx.Timeout(30.0),
            )
        return self._client

    async def _request(self, endpoint: str, params: Dict[str, Any]) -> Dict:
        """Rate-limited HTTP GET with retry."""
        elapsed = asyncio.get_event_loop().time() - self._last_request_at
        if elapsed < self.REQUEST_DELAY:
            await asyncio.sleep(self.REQUEST_DELAY - elapsed)

        client = await self._get_client()
        try:
            resp = await client.get(endpoint, params=params)
            resp.raise_for_status()
            self._last_request_at = asyncio.get_event_loop().time()
            data = resp.json()

            if data.get("errors"):
                logger.warning("api_football_error", endpoint=endpoint, errors=data["errors"])

            return data
        except httpx.HTTPStatusError as e:
            logger.error("api_football_http_error", status=e.response.status_code, endpoint=endpoint)
            raise

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        retry=retry_if_exception_type(httpx.HTTPError),
    )
    async def get_live_matches(self, league_ids: Optional[List[int]] = None) -> List[NormalizedMatch]:
        """Fetch all currently live matches, optionally filtered by league."""
        params: Dict[str, Any] = {"live": "all"}
        if league_ids:
            params["league"] = "-".join(str(x) for x in league_ids)

        data = await self._request("/fixtures", params)
        matches = []
        for fixture in data.get("response", []):
            try:
                matches.append(self._parse_fixture(fixture))
            except Exception as e:
                logger.warning("parse_fixture_error", fixture_id=fixture.get("fixture", {}).get("id"), error=str(e))
        return matches

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        retry=retry_if_exception_type(httpx.HTTPError),
    )
    async def get_fixture_stats(self, fixture_id: int) -> Optional[NormalizedMatchStats]:
        data = await self._request("/fixtures/statistics", {"fixture": fixture_id})
        responses = data.get("response", [])
        if not responses:
            return None
        return self._parse_statistics(responses)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        retry=retry_if_exception_type(httpx.HTTPError),
    )
    async def get_fixture_events(self, fixture_id: int) -> List[NormalizedMatchEvent]:
        data = await self._request("/fixtures/events", {"fixture": fixture_id})
        events = []
        for ev in data.get("response", []):
            try:
                events.append(self._parse_event(ev))
            except Exception:
                pass
        return events

    async def get_todays_fixtures(self, league_id: Optional[int] = None) -> List[NormalizedMatch]:
        params: Dict[str, Any] = {"date": date.today().isoformat()}
        if league_id:
            params["league"] = league_id
            params["season"] = datetime.now().year
        data = await self._request("/fixtures", params)
        return [self._parse_fixture(f) for f in data.get("response", [])]

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    # ─── Parsers ──────────────────────────────────────────────────────────────

    def _parse_fixture(self, fixture: Dict) -> NormalizedMatch:
        f = fixture["fixture"]
        teams = fixture["teams"]
        goals = fixture.get("goals", {}) or {}
        league = fixture["league"]
        score = fixture.get("score", {})

        raw_status = f["status"]["short"]
        status = API_FOOTBALL_STATUS_MAP.get(raw_status, "scheduled")

        minute = f["status"].get("elapsed") or 0
        home_score = goals.get("home") or 0
        away_score = goals.get("away") or 0

        scheduled_at = datetime.fromisoformat(f["date"].replace("Z", "+00:00"))
        if scheduled_at.tzinfo is None:
            scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)

        home_team = NormalizedTeam(
            external_id=teams["home"]["id"],
            name=teams["home"]["name"],
            logo_url=teams["home"].get("logo"),
        )
        away_team = NormalizedTeam(
            external_id=teams["away"]["id"],
            name=teams["away"]["name"],
            logo_url=teams["away"].get("logo"),
        )
        norm_league = NormalizedLeague(
            external_id=league["id"],
            name=league["name"],
            country=league.get("country"),
            logo_url=league.get("logo"),
            season=league.get("season"),
        )

        return NormalizedMatch(
            external_id=f["id"],
            home_team=home_team,
            away_team=away_team,
            league=norm_league,
            scheduled_at=scheduled_at,
            status=status,
            raw_status=raw_status,
            minute=minute,
            home_score=home_score,
            away_score=away_score,
            venue=f.get("venue", {}).get("name"),
            referee=f.get("referee"),
            season=league.get("season"),
            round=league.get("round"),
        )

    def _parse_statistics(self, responses: List[Dict]) -> NormalizedMatchStats:
        stats = NormalizedMatchStats()
        for team_data in responses:
            is_home = team_data.get("team", {}).get("id") == responses[0]["team"]["id"]
            prefix = "home" if is_home else "away"

            for stat in team_data.get("statistics", []):
                t = stat["type"]
                v = stat["value"]
                if v is None:
                    continue
                # Parse percentage values
                if isinstance(v, str) and "%" in v:
                    v = float(v.replace("%", ""))
                elif isinstance(v, str):
                    try:
                        v = float(v)
                    except ValueError:
                        continue

                mapping = {
                    "Ball Possession": f"{prefix}_possession",
                    "Total Shots": f"{prefix}_shots",
                    "Shots on Goal": f"{prefix}_shots_on_target",
                    "Total attacks": f"{prefix}_attacks",
                    "Dangerous Attacks": f"{prefix}_dangerous_attacks",
                    "Corner Kicks": f"{prefix}_corners",
                    "Fouls": f"{prefix}_fouls",
                    "Yellow Cards": f"{prefix}_yellow_cards",
                    "Red Cards": f"{prefix}_red_cards",
                    "expected_goals": f"{prefix}_xg",
                    "Total passes": f"{prefix}_passes",
                    "Passes accurate": f"{prefix}_passes",  # will use pass %
                    "Passes %": f"{prefix}_pass_accuracy",
                    "Offsides": f"{prefix}_offsides",
                }
                attr = mapping.get(t)
                if attr and hasattr(stats, attr):
                    setattr(stats, attr, v)

        return stats

    def _parse_event(self, ev: Dict) -> NormalizedMatchEvent:
        time = ev.get("time", {})
        return NormalizedMatchEvent(
            external_id=None,
            minute=time.get("elapsed", 0),
            extra_minute=time.get("extra"),
            event_type=ev.get("type", "").lower(),
            team_id=ev.get("team", {}).get("id", 0),
            player_name=ev.get("player", {}).get("name"),
            player_assist=ev.get("assist", {}).get("name"),
            detail=ev.get("detail"),
            comments=ev.get("comments"),
        )
