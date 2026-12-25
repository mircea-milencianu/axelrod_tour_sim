"""Public goods game with a hidden ending that players can pay to learn."""
from .engine import Config, GameResult, View, play
from .strategies import ROSTER, Strategy

__all__ = ["Config", "GameResult", "ROSTER", "Strategy", "View", "play"]
