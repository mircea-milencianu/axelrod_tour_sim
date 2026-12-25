"""Game engine. Standard library only, no dependency on Axelrod.

Each round has two stages:
1. Information: players who do not know the ending may pay to learn it.
2. Contribution: everyone simultaneously puts money in the pot, which is
   multiplied and split equally. Contributions are then revealed.
"""
from __future__ import annotations

import csv
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, NamedTuple, Optional, Sequence

ENDINGS = ("hidden", "known", "buyable")


@dataclass(frozen=True)
class Config:
    multiplier: float = 2.0
    min_rounds: int = 5
    max_rounds: int = 15
    stake_cap: float = 10.0  # most a player may contribute in one round
    min_budget: float = 80.0  # starting budgets are drawn from this range
    max_budget: float = 120.0
    ending: str = "buyable"  # one of ENDINGS
    info_price: float = 3.0
    purchases_visible: bool = True  # False hides who bought

    def __post_init__(self):
        if self.ending not in ENDINGS:
            raise ValueError(f"ending must be one of {ENDINGS}")
        if not 1 <= self.min_rounds <= self.max_rounds:
            raise ValueError("need 1 <= min_rounds <= max_rounds")
        if not 0 <= self.min_budget <= self.max_budget:
            raise ValueError("need 0 <= min_budget <= max_budget")
        if self.stake_cap <= 0 or self.multiplier <= 0 or self.info_price < 0:
            raise ValueError("stake_cap and multiplier must be > 0, info_price >= 0")


class View(NamedTuple):
    """Everything one player is allowed to see when deciding."""

    me: int
    players: int
    round: int
    wallet: float  # own wallet only
    multiplier: float
    stake_cap: float
    min_rounds: int
    max_rounds: int
    info_price: float
    last_round: Optional[int]  # None unless this player knows it
    buyers: frozenset  # players this player knows have bought
    history: tuple  # one tuple of contributions per finished round


@dataclass(frozen=True)
class GameResult:
    last_round: int
    strategies: tuple
    start_budgets: tuple
    final_wallets: tuple
    rows: list  # one dict per player per round

    @property
    def profits(self) -> tuple:
        return tuple(f - s for f, s in zip(self.final_wallets, self.start_budgets))


def play(
    strategies: Sequence,
    config: Config = Config(),
    seed: int = 0,
    last_round: Optional[int] = None,
) -> GameResult:
    """Play one game. The seed fixes the starting budgets and the ending.

    `last_round` overrides the drawn ending, so an experiment can cover every
    possible ending evenly. Players are never told about the override.
    """
    n = len(strategies)
    if not 3 <= n <= 6:
        raise ValueError("the game needs 3 to 6 players")
    if not 1 < config.multiplier < n:
        raise ValueError(
            "multiplier must be between 1 and the number of players, "
            "otherwise there is no social dilemma"
        )

    rng = random.Random(seed)
    start = tuple(rng.uniform(config.min_budget, config.max_budget) for _ in range(n))
    drawn = rng.randint(config.min_rounds, config.max_rounds)
    if last_round is None:
        last_round = drawn
    elif not config.min_rounds <= last_round <= config.max_rounds:
        raise ValueError("last_round is outside the announced range")

    wallets = list(start)
    knows = [config.ending == "known"] * n
    buyers = set()
    history = ()
    rows = []

    def view(i: int, round_no: int) -> View:
        seen = buyers if config.purchases_visible else buyers & {i}
        return View(
            me=i,
            players=n,
            round=round_no,
            wallet=wallets[i],
            multiplier=config.multiplier,
            stake_cap=config.stake_cap,
            min_rounds=config.min_rounds,
            max_rounds=config.max_rounds,
            info_price=config.info_price,
            last_round=last_round if knows[i] else None,
            buyers=frozenset(seen),
            history=history,
        )

    for round_no in range(1, last_round + 1):
        opening = list(wallets)

        new_buyers = []
        if config.ending == "buyable":
            # All decide on the same information before any purchase is applied.
            new_buyers = [
                i
                for i in range(n)
                if not knows[i]
                and wallets[i] >= config.info_price
                and strategies[i].buys_info(view(i, round_no))
            ]
            for i in new_buyers:
                wallets[i] -= config.info_price
                knows[i] = True
                buyers.add(i)

        contributions = []
        for i in range(n):
            amount = strategies[i].contribute(view(i, round_no))
            limit = min(config.stake_cap, wallets[i])
            if not 0 <= amount <= limit:
                raise ValueError(
                    f"{strategies[i].name} contributed {amount}, allowed 0 to {limit}"
                )
            contributions.append(amount)

        pot = sum(contributions)
        share = pot * config.multiplier / n
        for i in range(n):
            wallets[i] += share - contributions[i]
            rows.append(
                {
                    "round": round_no,
                    "last_round": last_round,
                    "player": i,
                    "strategy": strategies[i].name,
                    "wallet_before": opening[i],
                    "bought_info": int(i in new_buyers),
                    "knows_ending": int(knows[i]),
                    "contribution": contributions[i],
                    "pot": pot,
                    "share": share,
                    "wallet_after": wallets[i],
                }
            )
        history += (tuple(contributions),)

    return GameResult(
        last_round=last_round,
        strategies=tuple(s.name for s in strategies),
        start_budgets=start,
        final_wallets=tuple(wallets),
        rows=rows,
    )


def write_csv(path: Path, rows: Iterable[dict]) -> None:
    """Write rows with a header. Floats are rounded to 4 decimals."""
    rows = list(rows)
    if not rows:
        raise ValueError("no rows to write")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {k: round(v, 4) if isinstance(v, float) else v for k, v in row.items()}
            )
