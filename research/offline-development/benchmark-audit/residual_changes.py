"""Next-appearance scoring adjustments from earlier residual level shifts only."""
import json
import sys
from collections import defaultdict, deque
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.stats import rankdata
from particle_alarm import shifted_recent_form
from head_to_head import baseline_seasons
from opponent_strength import blocks, score_arrays
from paired_hac import compare, holm

NAMES = ["source_recent_form", "median_shift", "haar_detail", "pettitt_shift"]


def signals(previous):
    if len(previous) < 8:
        return np.zeros(3, dtype=int)
    x = np.array(previous)
    med = np.median(x[-4:]) - np.median(x[-8:-4])
    # Scale the eight-point Haar detail into the units of a difference of means.
    haar = x[-4:].mean() - x[-8:-4].mean()
    rank_alarm = 0
    if len(x) == 16:
        n = len(x)
        splits = np.arange(1, n)
        statistic = 2*np.cumsum(rankdata(x))[:-1] - splits*(n+1)
        idx = int(np.argmax(abs(statistic)))
        strength = abs(statistic[idx])
        tail = min(1., 2*np.exp(-6*strength**2/(n*n*(n+1))))
        if tail <= .10 and 4 <= splits[idx] <= n-4:
            rank_alarm = -int(np.sign(statistic[idx]))
    return np.array([np.sign(med) if abs(med) >= 1 else 0,
                     np.sign(haar) if abs(haar) >= 1 else 0, rank_alarm], dtype=int)


def run(folder, full_support=False):
    histories = defaultdict(lambda: deque(maxlen=16))
    report = {}
    for season, games, rows, digest, receipt in baseline_seasons(folder):
        goals = {"|".join((g["date"], g["team1"], g["team2"])): g["score"]["ft"] for g in games}
        weeks, forecasts, counts, support = [], [], [], []
        for stamp, cohort in groupby(rows, key=lambda r: r["id"][:10]):
            day = date.fromisoformat(stamp)
            pending = []
            for row in cohort:
                pair = row["id"].split("|")[1:]
                prior = []
                for t in pair:
                    h = histories[t]
                    while h and (day - h[0][0]).days > 365:
                        h.popleft()
                    assert not h or h[-1][0] < day
                    prior.append([value for _, value in h])
                signs = np.stack([signals(v) for v in prior], axis=1)
                base, rate = np.array(row["p"]), np.array(row["rates"])
                models = [base]
                for shift in signs:
                    if np.any(shift):
                        models.append(shifted_recent_form(rate, shift, full_support))
                    else:
                        models.append(base)
                forecasts.append(models)
                counts.append(np.any(signs != 0, axis=1))
                support.append([max(map(len, prior)) >= n for n in (8, 16)])
                weeks.append(day.isocalendar()[:2])
                pending.append((pair, rate, row["id"]))
            for pair, rate, key in pending:
                error = (np.array(goals[key])-rate)/np.sqrt(rate)
                for t, z in zip(pair, error):
                    histories[t].append((day, z))
        p, y = np.array(forecasts), np.array([r["y"] for r in rows])
        metrics = score_arrays(p, y, weeks, NAMES, 18)
        assert abs(metrics[0]["loss"] - receipt["metrics"][0]["loss"]) < 1e-12
        loss = -np.log(p[np.arange(len(y)), :, y])
        contrasts = {}
        for j, name in enumerate(NAMES[1:], start=1):
            delta = loss[:, 0] - loss[:, j]
            hac = compare(delta, weeks) if np.any(delta) else dict(mean_loss_advantage=0., standard_error=0.,
                      calendar_weeks=len(set(weeks)), raw_two_sided_p=1.)
            contrasts[name+"_vs_source_recent_form"] = dict(gain_pct=metrics[j]["gain_pct"],
                hac=hac, intervals_pct=blocks(p[:, [0, j]], y, weeks, 18))
        report[season] = dict(paired=len(rows), source=len(games), fixture_sha256=digest, metrics=metrics,
            contrasts=contrasts, affected=dict(zip(NAMES[1:], np.sum(counts, axis=0).tolist())),
            fixtures_with_eight_or_sixteen_on_either_side=np.sum(support, axis=0).tolist())
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
