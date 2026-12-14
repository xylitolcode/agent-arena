"""arena_runner：对局编排与 Bot 客户端适配。"""
from .bot_client import BotClient, BotReply, HTTPBotClient, InProcessBotClient, is_legal
from .match import (
    MatchResult,
    Seat,
    rank_outcomes,
    resolve_teams,
    run_match,
    team_scores,
    winner_team_of,
    write_replay,
)
from .isolation import MatchSandbox
from .schema import Action, Observation, You

__all__ = [
    "BotClient", "BotReply", "HTTPBotClient", "InProcessBotClient", "is_legal",
    "Observation", "Action", "You",
    "MatchResult", "Seat", "run_match", "write_replay",
    "rank_outcomes", "resolve_teams", "team_scores", "winner_team_of",
    "MatchSandbox",
]
