"""arena_runner：对局编排与 Bot 客户端适配。"""
from .bot_client import BotClient, BotReply, HTTPBotClient, InProcessBotClient, is_legal
from .match import MatchResult, Seat, run_match, write_replay
from .isolation import MatchSandbox
from .schema import Action, Observation, You

__all__ = [
    "BotClient", "BotReply", "HTTPBotClient", "InProcessBotClient", "is_legal",
    "Observation", "Action", "You",
    "MatchResult", "Seat", "run_match", "write_replay",
    "MatchSandbox",
]
