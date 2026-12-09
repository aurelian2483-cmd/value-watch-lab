"""Test prior-date decisive-outcome alarms against dated sport-specific Elo probabilities."""
import json
import sys
from collections import defaultdict, deque
from datetime import timedelta
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.special import expit, logit
from nfl import replay_nfl as nfl
from nov27_sensitivity import blocks
from nov27_sports import rugby
from replay import score_arrays
from tennis import replay as atp

HERE = Path(__file__).resolve().parent


def delayed(rows, delay):
    state, pending = {}, deque()

    def prior(team, day):
        if team in state:
            last, up, down, signal = state[team]
            if (day - last).days <= 180:
                return up, down, signal
        return 0., 0., 0

    for day, cohort in groupby(rows, key=lambda r: r[0]):
        while pending and pending[0][0] + timedelta(days=delay) <= day:
            observed, totals = pending.popleft()
            for team, (residual, variance) in totals.items():
                up, down, _ = prior(team, observed)
                z = residual / np.sqrt(variance)
                up, down = max(0., up + z - .5), min(0., down + z + .5)
                signal = int(up >= 3) - int(down <= -3)
                state[team] = observed, 0. if signal else up, 0. if signal else down, signal
        totals = defaultdict(lambda: np.zeros(2))
        for _, season, a, b, y, base in cohort:
            p = base[0] / (1 - base[1])
            signal = prior(a, day)[2] - prior(b, day)[2]
            adjusted = base
            if signal:
                q = expit(logit(p) + .15 * signal)
                adjusted = np.array([(1-base[1])*q, base[1], (1-base[1])*(1-q)])
            yield day, season, y, [base, adjusted], signal
            if y != 1:
                delta = float(y == 0) - p
                totals[a] += delta, p*(1-p)
                totals[b] += -delta, p*(1-p)
        pending.append((day, totals))


def tennis(folder, predictor=delayed, label="cusum", family_size=1):
    rows, _ = atp.load(folder)
    refs = json.loads((HERE/"tennis/results.json").read_text())["development"]
    previous = atp.predict(rows, first_scored=2018)
    def matches():
        for year, group in groupby(rows, key=lambda r: r[0].year):
            for (day, _, _, w, l), (stamp, won, probs) in zip(group, previous[year], strict=True):
                a, b = sorted((w, l))
                assert (day, a == w) == (stamp, won)
                yield day, year, a, b, 0 if won else 2, [probs[0], 0., 1-probs[0]]
    report = {}
    for year, group in groupby(predictor(matches(), 42), key=lambda r: r[1]):
        batch = list(group)
        if year < 2021:
            continue
        sample = [(d, y==0, [p[0] for p in models]) for d, _, y, models, _ in batch]
        result = atp.metrics(sample, year, ["global_elo", label], 4*family_size)
        assert abs(result["models"]["global_elo"]["log_loss"] - refs[str(year)]["models"]["global_elo"]["log_loss"]) < 1e-12
        report[year] = dict(affected=sum(s != 0 for *_, s in batch), **result)
    return report


def teams(rows, refs, delay, first, predictor=delayed, label="cusum", family_size=1):
    report = {}
    for year, group in groupby(predictor(rows, delay), key=lambda r: r[1]):
        batch = list(group)
        if year < first:
            continue
        y = np.array([r[2] for r in batch])
        p = np.array([r[3] for r in batch])
        weeks = [r[0].isocalendar()[:2] for r in batch]
        family = len(refs)*family_size
        metrics = score_arrays(p, y, weeks, ["home_elo", label], family)
        assert abs(metrics[0]["loss"] - refs[year]) < 1e-12
        report[year] = dict(affected=sum(s != 0 for *_, s in batch), metrics=metrics,
                            intervals_pct=blocks(p, y, weeks, family))
    return report


def run(folder, predictor=delayed, label="cusum", family_size=1):
    games, _ = nfl.load(folder/"nfl.csv")
    seasons = iter(groupby(games, key=lambda r: r[0]))
    rows = []
    def record(p, y, weeks, names, family):
        year, group = next(seasons)
        for (_, day, h, a, _, diff), label, probs in zip(group, y, p, strict=True):
            assert label == 1-int(np.sign(diff))
            rows.append((day, year, h, a, label, probs[0]))
    nfl.run(games, first_scored=2012, scorer=record)
    old = json.loads((HERE/"nfl/results.json").read_text())["development"]
    gridiron = teams(rows, {int(k): v["models"][0]["loss"] for k, v in old.items()}, 2, 2017, predictor, label, family_size)
    rows = []
    ref = rugby(folder/"nrl.csv", lambda d, h, a, y, p: rows.append((d, d.year, h, a, y, p)))
    league = teams(rows, {k: v["metrics"][0]["loss"] for k, v in ref.items()}, 1, min(ref), predictor, label, family_size)
    return dict(atp=tennis(folder/"tennis", predictor, label, family_size), nfl=gridiron, nrl=league)


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
