# Uncertain ending

A public goods game where nobody knows which round is the last, and anyone can
pay to find out. The question: does cooperation break because someone knows the
ending, or because the others can see that someone knows?

It is independent of the Axelrod scripts in this repository and uses only the
Python standard library (tests need `pytest`).

## Rules

1. 3 to 6 players each get a private starting budget (80 to 120).
2. The last round is drawn uniformly from an announced range (5 to 15). The
   draw itself is hidden.
3. Each round starts with an information stage. A player may pay 3, once per
   game, to learn the last round. The others see who paid, never the answer.
4. Everyone then secretly puts 0 to 10 in the pot. The pot is multiplied by 2
   and split equally. Contributions are revealed after the round.
5. Score is final wallet minus starting budget.

All numbers are defaults in `Config`. The multiplier must be above 1 and below
the number of players: the group gains from every contribution, but each
contributor loses on their own.

`Config(ending=...)` sets the condition:

| Condition | Setting |
|---|---|
| Hidden | `ending="hidden"`, no purchase offered |
| Known | `ending="known"`, everyone is told |
| Buyable, secret | `ending="buyable", purchases_visible=False` |
| Buyable, visible | `ending="buyable"` |

Secret against visible separates knowing from being seen to know.

## Use

Run from the repository root:

```
python -m uncertain_ending.experiments    # about 30 seconds on 4 cores
python -m pytest uncertain_ending
```

```python
from uncertain_ending import Config, play
from uncertain_ending.engine import write_csv
from uncertain_ending.strategies import FreeRider, Insider, Wary

result = play([Insider(), Wary(), FreeRider()], Config(), seed=42)
write_csv("rounds.csv", result.rows)  # one row per player per round
```

The same seed gives the same budgets, ending and CSV.

## Strategies

| Name | Behaviour |
|---|---|
| FreeRider | Never contributes |
| Altruist | Always contributes the maximum |
| ConditionalCooperator | Matches the others' average from last round |
| GrimTrigger | Maximum until anyone gives less, then nothing |
| Insider | Buys the ending in the first round it could matter, matches others, gives nothing in the last round |
| Wary | Matches others until it sees someone else buy, then nothing |
| EndgameGuesser | Never pays, stops once the chance of a last round reaches 25% |

To add one, subclass `Strategy` and use only the `View` it receives.

## Sample run

Average contribution as a share of the maximum. Every possible ending is played
once per group and condition. The full output is in `sample_output/`, except
`rounds.csv`, which the command above regenerates.

| Group | Hidden | Known | Buyable, secret | Buyable, visible |
|---|---|---|---|---|
| 1 Insider, 4 ConditionalCooperator | 100% | 98% | 98% | 98% |
| 1 Insider, 2 Wary, 2 ConditionalCooperator | 100% | 98% | 98% | 51% |
| 1 EndgameGuesser, 4 ConditionalCooperator | 97% | 98% | 97% | 97% |
| All 210 groups of 4 | 68% | 68% | 67% | 64% |

- Knowing the ending only costs the last round. Over all groups of 4, last-round
  contributions fall from 60% (hidden) to 45% (known), while earlier rounds
  barely move (69% to 70%).
- Seeing a purchase does the damage, but only when Wary players are present.

**These bots do what they were written to do.** Wary collapses because it is
told to. The run shows that the game can separate the two effects. It is not
evidence that people behave this way.

## Is there a dominant strategy?

The check covers 72 settings: 3 to 6 players, multipliers 1.2, 2.0 and 2.8,
prices 0, 3 and 8, and endings in 5 to 15 or 10 to 20. In each, every strategy
faces every possible set of opponents from the roster.

- No strategy was best against every set of opponents in any setting.
- **FreeRider has the best average profit in all 24 settings with multiplier
  1.2.** Treat multipliers that low as a trivial region.
- GrimTrigger has the best average in 42 of the other 48, Altruist in 6 (3
  players, multiplier 2.8).
- GrimTrigger never does worse than ConditionalCooperator or Altruist at
  multipliers 1.2 and 2.0, so those two are redundant there as competitors.

Averages weigh every set of opponents equally, so they depend on this roster.

## Known weaknesses

1. **Buying is rarely worth it.** Insider never has the best average. Against
   reciprocators, knowing the ending saves one contribution, worth at most
   `stake_cap * (1 - multiplier / players)`: 6 with 5 players and the defaults.
   At a price of 8 it never paid in any group tested. At a price of 3 it paid on
   average only when secret, and not even then with 3 players at multiplier 2.
   See `sample_output/information.csv`.
2. **A bounded range is not an infinite horizon.** Everyone knows round 15 is the
   last possible one, so for purely selfish, rational players cooperation still
   unravels backwards from there. A constant chance of stopping each round would
   remove that anchor.
3. **The final rounds leak the ending.** The chance that this is the last round
   rises from 1 in 11 in round 5 to certainty in round 15, so waiting is a free
   substitute for paying.
4. **Buying early is pure signal.** The game cannot end before round 5, so
   nothing learned earlier can be acted on.
5. **Private budgets matter little.** With a cap of 10 and budgets of at least
   80, players rarely run out, so budgets are mostly noise.
