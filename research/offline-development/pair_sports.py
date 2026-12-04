"""Apply the fixed pair adjustment to ATP match Elo and NFL three-way home Elo."""
import json
import sys
from itertools import groupby
from pathlib import Path

import numpy as np
from tennis import replay as tennis
from nfl import replay_nfl as nfl
from nov27_sensitivity import blocks
from nov27_sports import rugby
from pair_history import PairHistory, support
from replay import score_arrays

HERE = Path(__file__).resolve().parent


def atp(folder):
    history = PairHistory(42)
    rows, _ = tennis.load(folder)
    by_year = tennis.predict(rows, first_scored=2018)
    receipts = json.loads((HERE / "tennis/results.json").read_text())["development"]
    report = {}
    for year, matches in groupby(rows, key=lambda r:r[0].year):
        sample, counts, probs, labels = [], [], [], []
        for row, pred in zip(matches, by_year[year], strict=True):
            day, _, surface, winner, loser = row
            first, second = sorted((winner, loser))
            assert pred[:2] == (day, first == winner)
            base = np.array([pred[2][0], 1 - pred[2][0]])
            y = int(first != winner)
            history.advance(day)
            p, n = history.forecast(first, second, surface, base)
            history.observe(first, second, surface, base, y)
            counts.append(n)
            probs.append(p)
            labels.append(y)
            sample.append((day, first == winner, [v[0] for v in p]))
        if year >= 2021:
            names = ["global_elo", "pair_residual", "surface_pair_residual"]
            result = tennis.metrics(sample, year, names, 8)
            assert abs(result["models"][names[0]]["log_loss"] - receipts[str(year)]["models"][names[0]]["log_loss"]) < 1e-12
            result["support"] = support(np.array(probs), np.array(labels), counts)
            report[year] = result
    return report


def gridiron(path):
    history = PairHistory(2)
    games, _ = nfl.load(path)
    seasons = iter((yr, list(group)) for yr, group in groupby(games, key=lambda r:r[0]))
    receipts = json.loads((HERE / "nfl/results.json").read_text())["development"]
    report = {}
    def score(original, labels, weeks, names, comparisons):
        year, games = next(seasons)
        models, counts = [], []
        for row, b, label in zip(games, original[:, 0], labels, strict=True):
            _, day, home, away, neutral, margin = row
            assert label == 1 - int(np.sign(margin))
            context = "neutral" if neutral else home
            history.advance(day)
            p, n = history.forecast(home, away, context, b)
            history.observe(home, away, context, b, label)
            models.append(p)
            counts.append(n)
        if year >= 2017:
            names = ["home_elo", "pair_residual", "venue_pair_residual"]
            p = np.array(models)
            metrics = score_arrays(p, labels, weeks, names, 8)
            assert abs(metrics[0]["loss"] - receipts[str(year)]["models"][0]["loss"]) < 1e-12
            report[year] = dict(paired=len(p), metrics=metrics, support=support(p, labels, counts),
                intervals_pct={name:blocks(p[:, [0, j]], labels, weeks, 8) for j, name in enumerate(names) if j})
    nfl.run(games, first_scored=2012, scorer=score)
    return report


def nrl(path):
    history = PairHistory(1)
    seasons = {}
    def record(day, home, away, y, base):
        history.advance(day)
        p, n = history.forecast(home, away, home, base)
        history.observe(home, away, home, base, y)
        if day.year >= 2025:
            seasons.setdefault(day.year, []).append((p, n, y, day.isocalendar()[:2]))
    receipts = rugby(path, observe=record)
    report = {}
    for season, rows in seasons.items():
        models, counts, labels, weeks = zip(*rows)
        p, y = np.array(models), np.array(labels)
        names = ["home_elo", "pair_residual", "same_home_pair_residual"]
        metrics = score_arrays(p, y, weeks, names, 4)
        assert abs(metrics[0]["loss"] - receipts[season]["metrics"][0]["loss"]) < 1e-12
        report[season] = dict(paired=len(p), metrics=metrics, support=support(p, y, counts),
            intervals_pct={name:blocks(p[:, [0, j]], y, weeks, 4) for j, name in enumerate(names) if j})
    return report


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    print(json.dumps(dict(tennis=atp(folder / "tennis"), nfl=gridiron(folder / "nfl.csv"), nrl=nrl(folder / "nrl.csv")), indent=2))
