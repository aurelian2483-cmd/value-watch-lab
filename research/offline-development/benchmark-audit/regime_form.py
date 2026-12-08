"""Two-state attack forecasts using only the prefix available before each date."""
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.special import logsumexp
from scipy.stats import poisson
from count_updates import K, outcomes
from head_to_head import baseline_seasons
from opponent_strength import blocks, score_arrays
from paired_hac import compare, holm

MULTIPLIERS = np.exp([-.2, .2]) / np.cosh(.2)
NAMES = ["source_recent_form", "forward_regime", "prefix_viterbi", "independent_regime"]
PAIRS = [(0, 1), (0, 2), (0, 3), (1, 2), (3, 1)]


class Regime:
    def __init__(self):
        self.history = {}

    def project(self, team, day):
        if team not in self.history:
            uniform = np.full(2, .5)
            return uniform.copy(), uniform.copy(), np.log(uniform)
        last, posterior, path = self.history[team]
        assert last < day
        stay = (1 + 2**(-(day-last).days/90)) / 2
        transition = np.array([[stay, 1-stay], [1-stay, stay]])
        endpoints = (path == path.max()).astype(float)
        prior_path = np.max(path[:, None] + np.log(transition), axis=0)
        return posterior @ transition, endpoints @ transition / endpoints.sum(), prior_path

    def observe(self, team, day, projected, rate, goal):
        filtered, _, path = projected
        intensity = rate * MULTIPLIERS
        observation = goal*np.log(intensity) - intensity
        joint = np.log(filtered) + observation
        path = path + observation
        self.history[team] = day, np.exp(joint-logsumexp(joint)), path-path.max()


def run(folder):
    state = Regime()
    report = {}
    for season, games, rows, digest, receipt in baseline_seasons(folder):
        goals = {"|".join((g["date"], g["team1"], g["team2"])): g["score"]["ft"] for g in games}
        forecasts, weeks = [], []
        for stamp, cohort in groupby(rows, key=lambda r: r["id"][:10]):
            day = date.fromisoformat(stamp)
            pending = []
            for row in cohort:
                pair = row["id"].split("|")[1:]
                rates = row["rates"]
                priors = [state.project(t, day) for t in pair]
                masses = [poisson.pmf(K[:, None], mu*MULTIPLIERS) for mu in rates]
                laws = [outcomes([mass @ prior[j] for mass, prior in zip(masses, priors)]) for j in (0, 1)]
                laws.append(outcomes([mass.mean(axis=1) for mass in masses]))
                forecasts.append([row["p"], *laws])
                weeks.append(day.isocalendar()[:2])
                pending.append((pair, priors, rates, row["id"]))
            for pair, priors, rates, key in pending:
                for t, prior, mu, y in zip(pair, priors, rates, goals[key]):
                    state.observe(t, day, prior, mu, y)
        p, y = np.array(forecasts), np.array([r["y"] for r in rows])
        metrics = score_arrays(p, y, weeks, NAMES, 30)
        assert abs(metrics[0]["loss"] - receipt["metrics"][0]["loss"]) < 1e-12
        loss = -np.log(p[np.arange(len(y)), :, y])
        contrasts = {NAMES[c]+"_vs_"+NAMES[b]: dict(gain_pct=100*(1-loss[:, c].sum()/loss[:, b].sum()),
            intervals_pct=blocks(p[:, [b, c]], y, weeks, 30), hac=compare(loss[:, b]-loss[:, c], weeks))
            for b, c in PAIRS}
        report[season] = dict(paired=len(y), source=len(games), fixture_sha256=digest, metrics=metrics, contrasts=contrasts)
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
