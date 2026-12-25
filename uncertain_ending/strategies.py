"""Bot strategies. Each one is a pure function of the View it is given."""
from __future__ import annotations

from .engine import View


def full_stake(view: View) -> float:
    return min(view.stake_cap, view.wallet)


def match_others(view: View) -> float:
    """Full stake first, then the others' average from the previous round."""
    if not view.history:
        return full_stake(view)
    previous = view.history[-1]
    others = [c for i, c in enumerate(previous) if i != view.me]
    return min(sum(others) / len(others), full_stake(view))


class Strategy:
    name = "Strategy"

    def buys_info(self, view: View) -> bool:
        return False

    def contribute(self, view: View) -> float:
        raise NotImplementedError


class FreeRider(Strategy):
    """Never contributes."""

    name = "FreeRider"

    def contribute(self, view):
        return 0.0


class Altruist(Strategy):
    """Always contributes the full stake."""

    name = "Altruist"

    def contribute(self, view):
        return full_stake(view)


class ConditionalCooperator(Strategy):
    """Matches what the others gave last round. Ignores the ending."""

    name = "ConditionalCooperator"

    def contribute(self, view):
        return match_others(view)


class GrimTrigger(Strategy):
    """Full stake until anyone gives less than the cap, then nothing.

    Wallets are private, so it cannot tell a broke player from a defector.
    """

    name = "GrimTrigger"

    def contribute(self, view):
        if any(c < view.stake_cap for past in view.history for c in past):
            return 0.0
        return full_stake(view)


class Insider(Strategy):
    """Buys the ending, matches others, and gives nothing in the last round.

    It buys in round `min_rounds` by default: the game cannot end earlier, so
    an earlier purchase buys nothing it can act on.
    """

    name = "Insider"

    def __init__(self, buy_round=None):
        self.buy_round = buy_round

    def buys_info(self, view):
        return view.round >= (self.buy_round or view.min_rounds)

    def contribute(self, view):
        return 0.0 if view.round == view.last_round else match_others(view)


class Wary(Strategy):
    """Matches others, but gives nothing once it sees that someone else bought."""

    name = "Wary"

    def contribute(self, view):
        return 0.0 if view.buyers - {view.me} else match_others(view)


class EndgameGuesser(Strategy):
    """Never pays. Stops when the chance this is the last round gets high.

    This is the free alternative to Insider. If told the ending, it gives
    nothing in the last round only.
    """

    name = "EndgameGuesser"

    def __init__(self, threshold=0.25):
        self.threshold = threshold

    def contribute(self, view):
        if view.last_round is not None:
            chance = float(view.round == view.last_round)
        elif view.round < view.min_rounds:
            chance = 0.0
        else:
            chance = 1 / (view.max_rounds - view.round + 1)
        return 0.0 if chance >= self.threshold else match_others(view)


ROSTER = (
    FreeRider(),
    Altruist(),
    ConditionalCooperator(),
    GrimTrigger(),
    Insider(),
    Wary(),
    EndgameGuesser(),
)
