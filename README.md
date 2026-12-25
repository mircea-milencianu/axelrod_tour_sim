# axelrod_tour_sim

Runs Axelrod tournaments whose match length varies around a mean, either once or as a sweep over shrinking deviations.

## Setup

Tested on Python 3.9.

```
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

This installs the [Axelrod fork](https://github.com/mircea-milencianu/Axelrod) at a fixed commit of its `develop-matrix` branch. `full_tour.py` does not run on the fork's `master` or `dev` branches, or on the official Axelrod release.

## Run

Edit `tournament_cfg.json`, then run `python full_tour.py` from this folder. The settings are described at the top of `full_tour.py`.

With `"single_run": false`, the script plays one tournament per deviation, starting at `deviation` and going down by `step` while the value is at least 1. With `"distribution": "uniform"`, match lengths stay within `turns` plus or minus the deviation. With `"normal"`, the deviation is the standard deviation, so lengths have no hard limit.

Each tournament gets its own folder, `results_<name>` for a single run or `results_<name>_with_step_<step>_value_<deviation>` for a sweep step:

- `<distribution>_distribution_tournament.csv` (or `default_tournament.csv`): raw matches, including the `Turns` column
- `<scope>_selected_columns_for_processing.csv` and `<scope>_post_tour_results_test.csv`: processed results
- `run_summary.json`: the settings and deviation used, and the run time

## Known limits of the pinned Axelrod commit

- With `uniform` and several `processes`, workers start from the same random state, so different pairs can get the same sequence of match lengths. Set `"processes": null` to avoid this.
- All repetitions of a pairing reuse one seed, so strategies that play randomly repeat the same choices in every repetition.

## Test

```
pytest
```
