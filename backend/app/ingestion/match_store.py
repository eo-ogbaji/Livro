"""
Persists normalized ingestion data to PostgreSQL.
Acts as the bridge between the API clients and the database.
"""
from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import logger
from app.db.models import (
    Match, Team, League, LiveStatsSnapshot, OddsSnapshot,
    MatchEvent, MatchStatus,
)
from app.ingestion.normalizer import (
    NormalizedMatch, NormalizedOdds, NormalizedMatchEvent,
)


async def upsert_team(session: AsyncSession, team_data) -> Team:
    result = await session.execute(select(Team).where(Team.id == team_data.external_id))
    team = result.scalar_one_or_none()
    if team is None:
        team = Team(
            id=team_data.external_id,
            name=team_data.name,
            short_name=team_data.short_name,
            country=team_data.country,
            logo_url=team_data.logo_url,
        )
        session.add(team)
    else:
        team.name = team_data.name
        if team_data.logo_url:
            team.logo_url = team_data.logo_url
    return team


async def upsert_league(session: AsyncSession, league_data) -> League:
    result = await session.execute(select(League).where(League.id == league_data.external_id))
    league = result.scalar_one_or_none()
    if league is None:
        league = League(
            id=league_data.external_id,
            name=league_data.name,
            country=league_data.country,
            logo_url=league_data.logo_url,
            season=league_data.season,
        )
        session.add(league)
    return league


async def upsert_match(session: AsyncSession, norm: NormalizedMatch) -> Match:
    """Insert or update a match record. Returns the Match ORM instance."""
    await upsert_team(session, norm.home_team)
    await upsert_team(session, norm.away_team)
    await upsert_league(session, norm.league)

    result = await session.execute(
        select(Match).where(Match.external_id == norm.external_id)
    )
    match = result.scalar_one_or_none()

    if match is None:
        match = Match(
            external_id=norm.external_id,
            home_team_id=norm.home_team.external_id,
            away_team_id=norm.away_team.external_id,
            league_id=norm.league.external_id,
            scheduled_at=norm.scheduled_at,
            status=MatchStatus(norm.status),
            minute=norm.minute,
            home_score=norm.home_score,
            away_score=norm.away_score,
            venue=norm.venue,
            referee=norm.referee,
            season=norm.season,
            round=norm.round,
            raw_status=norm.raw_status,
        )
        session.add(match)
        await session.flush()
        logger.info("match_created", external_id=norm.external_id)
    else:
        match.status = MatchStatus(norm.status)
        match.minute = norm.minute
        match.home_score = norm.home_score
        match.away_score = norm.away_score
        match.raw_status = norm.raw_status
        match.updated_at = datetime.now(timezone.utc)

    return match


async def store_stats_snapshot(
    session: AsyncSession, match: Match, norm: NormalizedMatch
) -> Optional[LiveStatsSnapshot]:
    if norm.stats is None:
        return None

    stats = norm.stats
    snapshot = LiveStatsSnapshot(
        match_id=match.id,
        minute=norm.minute,
        home_possession=stats.home_possession,
        away_possession=stats.away_possession,
        home_shots=stats.home_shots,
        away_shots=stats.away_shots,
        home_shots_on_target=stats.home_shots_on_target,
        away_shots_on_target=stats.away_shots_on_target,
        home_attacks=stats.home_attacks,
        away_attacks=stats.away_attacks,
        home_dangerous_attacks=stats.home_dangerous_attacks,
        away_dangerous_attacks=stats.away_dangerous_attacks,
        home_corners=stats.home_corners,
        away_corners=stats.away_corners,
        home_fouls=stats.home_fouls,
        away_fouls=stats.away_fouls,
        home_yellow_cards=stats.home_yellow_cards,
        away_yellow_cards=stats.away_yellow_cards,
        home_red_cards=stats.home_red_cards,
        away_red_cards=stats.away_red_cards,
        home_xg=stats.home_xg,
        away_xg=stats.away_xg,
        home_passes=stats.home_passes,
        away_passes=stats.away_passes,
        home_pass_accuracy=stats.home_pass_accuracy,
        away_pass_accuracy=stats.away_pass_accuracy,
        home_offsides=stats.home_offsides,
        away_offsides=stats.away_offsides,
        home_score=norm.home_score,
        away_score=norm.away_score,
    )
    session.add(snapshot)
    return snapshot


async def store_odds_snapshot(
    session: AsyncSession, match: Match, norm_odds: NormalizedOdds
) -> OddsSnapshot:
    snapshot = OddsSnapshot(
        match_id=match.id,
        minute=match.minute,
        bookmaker=norm_odds.bookmaker,
        home_win=norm_odds.home_win,
        draw=norm_odds.draw,
        away_win=norm_odds.away_win,
        over_25=norm_odds.over_25,
        under_25=norm_odds.under_25,
        over_35=norm_odds.over_35,
        under_35=norm_odds.under_35,
        btts_yes=norm_odds.btts_yes,
        btts_no=norm_odds.btts_no,
        asian_handicap_home=norm_odds.asian_handicap_home,
        asian_handicap_away=norm_odds.asian_handicap_away,
        asian_handicap_line=norm_odds.asian_handicap_line,
    )
    session.add(snapshot)
    return snapshot


async def store_match_events(
    session: AsyncSession, match: Match, events: List[NormalizedMatchEvent]
) -> None:
    for ev in events:
        existing = await session.execute(
            select(MatchEvent).where(
                MatchEvent.match_id == match.id,
                MatchEvent.minute == ev.minute,
                MatchEvent.event_type == ev.event_type,
                MatchEvent.team_id == ev.team_id,
            )
        )
        if existing.scalar_one_or_none() is None:
            session.add(MatchEvent(
                match_id=match.id,
                minute=ev.minute,
                extra_minute=ev.extra_minute,
                event_type=ev.event_type,
                team_id=ev.team_id,
                player_name=ev.player_name,
                player_assist=ev.player_assist,
                detail=ev.detail,
                comments=ev.comments,
            ))
