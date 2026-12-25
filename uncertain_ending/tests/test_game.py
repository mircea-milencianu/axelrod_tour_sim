import csv
from dataclasses import replace

import pytest

from uncertain_ending import ROSTER, Config, Strategy, play
from uncertain_ending.engine import write_csv
from uncertain_ending.experiments import dominates, payoff_table
from uncertain_ending.strategies import (
    Altruist,
    ConditionalCooperator,
    EndgameGuesser,
    FreeRider,
    GrimTrigger,
    Insider,
    Wary,
)

FIXED = Config(min_budget=100, max_budget=100, ending="hidden")
BUYABLE = replace(FIXED, ending="buyable")


class Spy(Strategy):
    """Records every view it is given."""

    name = "Spy"

    def __init__(self, buy_round=None, stake=0.0):
        self.buy_round = buy_round
        self.stake = stake
        self.offers = []
        self.views = []

    def buys_info(self, view):
        self.offers.append(view)
        return view.round == self.buy_round

    def contribute(self, view):
        self.views.append(view)
        return self.stake


def contributions(result, player):
    return [r["contribution"] for r in result.rows if r["player"] == player]


# Payoffs


def test_payoffs_by_hand():
    # Pot 20, doubled to 40, split four ways is 10 each.
    group = [Altruist(), Altruist(), FreeRider(), FreeRider()]
    result = play(group, FIXED, last_round=5)
    assert result.profits == (0, 0, 50, 50)


def test_full_cooperation_beats_full_defection():
    assert play([Altruist()] * 4, FIXED, last_round=5).profits == (50,) * 4
    assert play([FreeRider()] * 4, FIXED, last_round=5).profits == (0,) * 4


@pytest.mark.parametrize("players", [3, 4, 5, 6])
def test_money_is_conserved(players):
    config = Config()
    group = (Insider(), Wary(), GrimTrigger(), FreeRider(), Altruist(), Insider())
    result = play(group[:players], config, seed=3)
    created = sum(r["contribution"] for r in result.rows) * (config.multiplier - 1)
    paid = sum(r["bought_info"] for r in result.rows) * config.info_price
    assert paid > 0
    assert sum(result.profits) == pytest.approx(created - paid)


def test_price_is_charged_once():
    spy = Spy(buy_round=2)
    result = play([spy, FreeRider(), FreeRider()], BUYABLE, last_round=6)
    assert result.profits == (-BUYABLE.info_price, 0, 0)
    assert sum(r["bought_info"] for r in result.rows) == 1
    assert len(spy.offers) == 2  # not asked again after buying


def test_info_is_not_offered_to_a_player_who_cannot_afford_it():
    spy = Spy(buy_round=1)
    config = replace(BUYABLE, info_price=101)
    play([spy, FreeRider(), FreeRider()], config)
    assert spy.offers == []


def test_wallet_never_goes_negative():
    config = replace(FIXED, min_budget=12, max_budget=12, multiplier=1.2)
    result = play([Altruist()] + [FreeRider()] * 5, config, last_round=15)
    assert min(r["wallet_after"] for r in result.rows) >= 0
    assert contributions(result, 0)[1] < config.stake_cap


@pytest.mark.parametrize("stake", [-1, 11, float("nan")])
def test_illegal_contribution_is_rejected(stake):
    with pytest.raises(ValueError, match="contributed"):
        play([Spy(stake=stake), FreeRider(), FreeRider()], FIXED)


@pytest.mark.parametrize("players", [2, 7])
def test_player_count_is_enforced(players):
    with pytest.raises(ValueError, match="3 to 6"):
        play([FreeRider()] * players, FIXED)


def test_multiplier_must_create_a_dilemma():
    with pytest.raises(ValueError, match="dilemma"):
        play([FreeRider()] * 3, replace(FIXED, multiplier=3))


# Hidden information


def test_only_the_buyer_learns_the_ending():
    buyer, other = Spy(buy_round=3), Spy()
    play([buyer, other, FreeRider()], BUYABLE, last_round=7)
    assert [v.last_round for v in buyer.views] == [None, None] + [7] * 5
    assert {v.last_round for v in other.views} == {None}


def test_others_see_the_purchase_from_the_same_round():
    other = Spy()
    play([Spy(buy_round=3), other, FreeRider()], BUYABLE, last_round=5)
    assert [set(v.buyers) for v in other.views] == [set(), set(), {0}, {0}, {0}]


def test_secret_purchase_is_seen_only_by_the_buyer():
    buyer, other = Spy(buy_round=1), Spy()
    config = replace(BUYABLE, purchases_visible=False)
    play([buyer, other, FreeRider()], config)
    assert all(v.buyers == {0} for v in buyer.views)
    assert all(v.buyers == frozenset() for v in other.views)


def test_buying_decisions_are_simultaneous():
    second = Spy(buy_round=1)
    play([Spy(buy_round=1), second, FreeRider()], BUYABLE)
    assert second.offers[0].buyers == frozenset()


def test_contributions_are_hidden_until_the_round_ends():
    spy = Spy()
    play([Altruist(), Altruist(), spy], FIXED, last_round=5)
    assert [len(v.history) for v in spy.views] == [0, 1, 2, 3, 4]


def test_views_do_not_depend_on_what_is_hidden():
    """Same public play, different ending and rival budgets: same views."""

    def views(config, last_round):
        spy = Spy()
        play([spy, FreeRider(), FreeRider()], config, last_round=last_round)
        return spy.views[:5]

    assert views(FIXED, 5) == views(FIXED, 15)

    def rich_rivals(seed):
        spy = Spy()
        result = play([spy, FreeRider(), FreeRider()], Config(), seed, last_round=5)
        own = result.start_budgets[0]
        return result, [v._replace(wallet=v.wallet - own) for v in spy.views]

    first, first_views = rich_rivals(1)
    second, second_views = rich_rivals(2)
    assert first.start_budgets[1:] != second.start_budgets[1:]
    assert first_views == second_views


def test_known_and_hidden_conditions():
    known, hidden = Spy(), Spy()
    play([known] + [FreeRider()] * 2, replace(FIXED, ending="known"), last_round=8)
    play([hidden] + [FreeRider()] * 2, FIXED, last_round=8)
    assert {v.last_round for v in known.views} == {8}
    assert {v.last_round for v in hidden.views} == {None}
    assert known.offers == hidden.offers == []


# Repeatability


def test_same_seed_gives_an_identical_csv(tmp_path):
    for name in ("a", "b"):
        write_csv(tmp_path / name, play(ROSTER[:6], Config(), seed=42).rows)
    assert (tmp_path / "a").read_bytes() == (tmp_path / "b").read_bytes()


def test_seed_changes_the_game_and_endings_cover_the_range():
    games = [play([FreeRider()] * 3, Config(), seed=s) for s in range(300)]
    assert {g.last_round for g in games} == set(range(5, 16))
    assert len({g.start_budgets for g in games}) == 300


def test_csv_has_one_row_per_player_per_round(tmp_path):
    path = tmp_path / "rounds.csv"
    write_csv(path, play([Altruist()] * 4, Config(), last_round=7).rows)
    with path.open() as handle:
        rows = list(csv.DictReader(handle))
    assert [(int(r["round"]), int(r["player"])) for r in rows] == [
        (round_no, player) for round_no in range(1, 8) for player in range(4)
    ]


# Strategies


def test_insider_defects_only_in_the_last_round():
    group = [Insider()] + [ConditionalCooperator()] * 3
    assert contributions(play(group, BUYABLE, last_round=7), 0) == [10] * 6 + [0]


def test_wary_reacts_to_a_visible_purchase_but_not_a_secret_one():
    group = [Insider(), Wary(), ConditionalCooperator()]
    secret = replace(BUYABLE, purchases_visible=False)
    assert contributions(play(group, BUYABLE, last_round=7), 1) == [10] * 4 + [0] * 3
    assert contributions(play(group, secret, last_round=7), 1) == [10] * 7


def test_grim_trigger_never_forgives():
    group = [GrimTrigger(), Altruist(), FreeRider()]
    assert contributions(play(group, FIXED, last_round=5), 0) == [10, 0, 0, 0, 0]


def test_guesser_stops_when_the_ending_is_likely():
    # In rounds 5 to 15 the chance first reaches 1 in 4 in round 12.
    group = [EndgameGuesser()] + [Altruist()] * 3
    assert contributions(play(group, FIXED, last_round=13), 0) == [10] * 11 + [0, 0]


# Analysis


def test_dominance_check_finds_a_planted_dominant_strategy():
    # Against unconditional players only, giving nothing is always better.
    table = payoff_table(FIXED, 4, roster=(FreeRider(), Altruist()))
    assert len(table) == 4
    assert dominates(table, "FreeRider", "Altruist")
    assert not dominates(table, "Altruist", "FreeRider")
