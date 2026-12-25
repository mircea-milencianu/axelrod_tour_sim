"""Sample run: compare ending conditions, then check for dominant strategies.

    python -m uncertain_ending.experiments [--out DIR] [--seed N]
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import combinations_with_replacement, product
from pathlib import Path
from statistics import mean

from .engine import Config, play, write_csv
from .strategies import (
    ROSTER,
    ConditionalCooperator,
    EndgameGuesser,
    Insider,
    Wary,
)

# "secret" against "visible" isolates the effect of seeing that someone knows.
CONDITIONS = {
    "hidden": {"ending": "hidden"},
    "known": {"ending": "known"},
    "buyable_secret": {"ending": "buyable", "purchases_visible": False},
    "buyable_visible": {"ending": "buyable", "purchases_visible": True},
}

SAMPLE_GROUPS = {
    "insider_with_reciprocators": (Insider(),) + (ConditionalCooperator(),) * 4,
    "insider_with_wary": (Insider(), Wary(), Wary())
    + (ConditionalCooperator(),) * 2,
    "guesser_with_reciprocators": (EndgameGuesser(),)
    + (ConditionalCooperator(),) * 4,
}

EPS = 1e-9


def endings(config: Config) -> range:
    return range(config.min_rounds, config.max_rounds + 1)


def sample_rounds(config: Config, seed: int) -> list:
    """Each group plays every possible ending once under every condition.

    Budgets are paired: the same ending uses the same seed in all conditions.
    """
    rows = []
    for (group, players), (condition, change) in product(
        SAMPLE_GROUPS.items(), CONDITIONS.items()
    ):
        for last_round in endings(config):
            game_seed = seed + last_round
            result = play(players, replace(config, **change), game_seed, last_round)
            labels = {
                "group": group,
                "condition": condition,
                "seed": game_seed,
            }
            rows += [{**labels, **row} for row in result.rows]
    return rows


def cooperation(rows: list, stake_cap: float) -> dict:
    """Average contribution as a share of the cap: overall, early and final."""

    def rate(selected):
        return mean(r["contribution"] for r in selected) / stake_cap

    return {
        "all_rounds": rate(rows),
        "before_last": rate([r for r in rows if r["round"] < r["last_round"]]),
        "last_round": rate([r for r in rows if r["round"] == r["last_round"]]),
    }


def summarise_sample(rows: list, config: Config) -> list:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["group"], row["condition"]].append(row)
    return [
        {"group": g, "condition": c, **cooperation(selected, config.stake_cap)}
        for (g, c), selected in grouped.items()
    ]


def all_groups_summary(config: Config, players: int, seed: int) -> list:
    """Cooperation per condition over every possible group from the roster."""
    out = []
    for condition, change in CONDITIONS.items():
        rows = []
        for group in combinations_with_replacement(ROSTER, players):
            for last_round in endings(config):
                rows += play(
                    group, replace(config, **change), seed + last_round, last_round
                ).rows
        out.append(
            {
                "group": f"all_groups_of_{players}",
                "condition": condition,
                **cooperation(rows, config.stake_cap),
            }
        )
    return out


def payoff_table(config: Config, players: int, roster=ROSTER) -> dict:
    """Expected profit as table[opponents][strategy], averaged over all endings.

    Budgets are fixed at the midpoint. Bots are deterministic, so with the
    ending enumerated the values are exact, not estimates.
    """
    budget = (config.min_budget + config.max_budget) / 2
    config = replace(config, min_budget=budget, max_budget=budget)
    by_name = {s.name: s for s in roster}
    table = defaultdict(dict)
    for names in combinations_with_replacement(by_name, players):
        group = [by_name[name] for name in names]
        games = [play(group, config, last_round=end).profits for end in endings(config)]
        for name in set(names):
            seat = names.index(name)
            opponents = names[:seat] + names[seat + 1 :]
            table[opponents][name] = mean(profits[seat] for profits in games)
    return dict(table)


def dominates(table: dict, a: str, b: str) -> bool:
    """Weak dominance: a never does worse than b, and sometimes better."""
    gaps = [row[a] - row[b] for row in table.values()]
    return min(gaps) >= -EPS and max(gaps) > EPS


def dominance_row(config: Config, players: int) -> list:
    """One row per strategy for one parameter setting."""
    table = payoff_table(config, players)
    names = [s.name for s in ROSTER]
    means = {name: mean(row[name] for row in table.values()) for name in names}
    rows = []
    for name in names:
        beaten = [b for b in names if b != name and dominates(table, name, b)]
        rows.append(
            {
                "players": players,
                "multiplier": config.multiplier,
                "info_price": config.info_price,
                "min_rounds": config.min_rounds,
                "max_rounds": config.max_rounds,
                "strategy": name,
                "mean_profit": means[name],
                "top_mean_profit": int(means[name] >= max(means.values()) - EPS),
                "best_reply_share": mean(
                    row[name] >= max(row.values()) - EPS for row in table.values()
                ),
                "dominates_all": int(len(beaten) == len(names) - 1),
                "dominates": " ".join(beaten),
            }
        )
    return rows


def in_parallel(function, configs: list, players: list) -> list:
    """Call function(config, players) for each pair and join the row lists."""
    with ProcessPoolExecutor() as pool:
        return [row for rows in pool.map(function, configs, players) for row in rows]


def dominance_sweep(
    players=(3, 4, 5, 6),
    multipliers=(1.2, 2.0, 2.8),
    prices=(0.0, 3.0, 8.0),
    ranges=((5, 15), (10, 20)),
) -> list:
    settings = list(product(players, multipliers, prices, ranges))
    configs = [
        Config(multiplier=m, info_price=price, min_rounds=low, max_rounds=high)
        for _, m, price, (low, high) in settings
    ]
    return in_parallel(dominance_row, configs, [s[0] for s in settings])


def information_row(config: Config, players: int) -> list:
    """What buying the ending earns: Insider minus ConditionalCooperator.

    The two play identically except that Insider buys and then gives nothing in
    the last round, so the gap is the net value of the information.
    """
    table = payoff_table(config, players)
    gaps = [row["Insider"] - row["ConditionalCooperator"] for row in table.values()]
    return [
        {
            "players": players,
            "multiplier": config.multiplier,
            "info_price": config.info_price,
            "purchase": "visible" if config.purchases_visible else "secret",
            "mean_net_value": mean(gaps),
            "best_net_value": max(gaps),
            "share_worth_buying": mean(gap > EPS for gap in gaps),
        }
    ]


def information_sweep(
    players=(3, 5), multipliers=(1.2, 2.0), prices=(0.0, 3.0, 8.0)
) -> list:
    settings = list(product(players, multipliers, prices, (False, True)))
    configs = [
        Config(multiplier=m, info_price=price, purchases_visible=visible)
        for _, m, price, visible in settings
    ]
    return in_parallel(information_row, configs, [s[0] for s in settings])


def print_table(rows: list) -> None:
    text = [list(rows[0])] + [
        [f"{v:.3f}" if isinstance(v, float) else str(v) for v in row.values()]
        for row in rows
    ]
    widths = [max(map(len, column)) for column in zip(*text)]
    for line in text:
        print("  ".join(cell.ljust(w) for cell, w in zip(line, widths)).rstrip())


def dominance_summary(rows: list) -> list:
    out = []
    for name in [s.name for s in ROSTER]:
        mine = [r for r in rows if r["strategy"] == name]
        out.append(
            {
                "strategy": name,
                "settings": len(mine),
                "dominates_all_in": sum(r["dominates_all"] for r in mine),
                "top_mean_profit_in": sum(r["top_mean_profit"] for r in mine),
                "mean_best_reply_share": mean(r["best_reply_share"] for r in mine),
            }
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results_uncertain_ending"))
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()

    config = Config()
    rounds = sample_rounds(config, args.seed)
    summary = summarise_sample(rounds, config)
    summary += all_groups_summary(config, players=4, seed=args.seed)
    print("Contribution as a share of the maximum\n")
    print_table(summary)

    sweep = dominance_sweep()
    print("\nDominance check\n")
    print_table(dominance_summary(sweep))

    information = information_sweep()
    print("\nNet value of buying the ending\n")
    print_table(information)

    write_csv(args.out / "rounds.csv", rounds)
    write_csv(args.out / "cooperation.csv", summary)
    write_csv(args.out / "dominance.csv", sweep)
    write_csv(args.out / "information.csv", information)
    print(f"\nCSV files written to {args.out}/")


if __name__ == "__main__":
    main()
