"""Runs full_tour.py end to end, in a temporary folder, on the dev strategy set."""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

SCRIPT = Path(__file__).resolve().parent / "full_tour.py"
TURNS = 200
REPETITIONS = 50
DEV_PAIRS = 6  # three strategies, self-play included


def run_tour(folder, **overrides):
    cfg = {
        "name": "test",
        "scope": "results",
        "strategy_set": "dev",
        "single_run": False,
        "deviation": 20,
        "step": 5,
        "distribution": "uniform",
        "turns": TURNS,
        "repetitions": REPETITIONS,
        "processes": 2,
    }
    cfg.update(overrides)
    (folder / "tournament_cfg.json").write_text(json.dumps(cfg))
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=folder,
        capture_output=True,
        text=True,
        timeout=120,
    )


def read_step(folder, step, deviation, distribution):
    """Return the match lengths and the run summary of one step."""
    results = folder / f"results_test_with_step_{step}_value_{deviation}"
    raw = pd.read_csv(results / f"{distribution}_distribution_tournament.csv")
    assert len(raw) == DEV_PAIRS * REPETITIONS * 2  # one row per player
    assert (results / "results_post_tour_results_test.csv").exists()
    return raw["Turns"], json.loads((results / "run_summary.json").read_text())


def test_uniform_sweep_uses_each_step_deviation(tmp_path):
    run = run_tour(tmp_path)
    assert run.returncode == 0, run.stderr

    for deviation in (20, 15, 10, 5):
        turns, summary = read_step(tmp_path, 5, deviation, "uniform")
        offset = (turns - TURNS).abs().max()
        assert offset <= deviation
        # Wider than the next step down, so the steps really differ.
        assert offset > deviation - 5
        assert summary["deviation"] == deviation


def test_normal_sweep_uses_each_step_deviation(tmp_path):
    run = run_tour(tmp_path, distribution="normal", deviation=20, step=15)
    assert run.returncode == 0, run.stderr

    for deviation in (20, 5):
        turns, summary = read_step(tmp_path, 15, deviation, "normal")
        assert turns.std() == pytest.approx(deviation, rel=0.3)
        assert summary["deviation"] == deviation


def test_single_run_with_fixed_length(tmp_path):
    run = run_tour(tmp_path, single_run=True, distribution=None)
    assert run.returncode == 0, run.stderr

    results = tmp_path / "results_test"
    assert set(pd.read_csv(results / "default_tournament.csv")["Turns"]) == {TURNS}
    assert (results / "run_summary.json").exists()


@pytest.mark.parametrize("overrides", [{"distribution": None}, {"step": 0}])
def test_sweep_rejects_settings_that_cannot_sweep(tmp_path, overrides):
    run = run_tour(tmp_path, **overrides)
    assert run.returncode != 0
    assert "A sweep needs" in run.stderr
