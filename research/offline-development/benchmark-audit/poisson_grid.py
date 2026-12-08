"""Integrate the same attack-only OU–Poisson model on a bounded quadrature grid."""
import json
import sys
from datetime import date
from functools import lru_cache
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.stats import norm, poisson
from count_updates import K, outcomes
from head_to_head import baseline_seasons
from opponent_strength import blocks, score_arrays
from paired_hac import compare, holm
from particle_alarm import ScoringParticles, SEEDS


class FilterGrid:
    def __init__(self, n, rule):
        self.x = np.linspace(-1.4, 1.4, n)
        h = self.x[1] - self.x[0]
        if rule == "trapezoid":
            self.dx = np.full(n, h)
            self.dx[[0, -1]] *= .5
        elif rule == "simpson" and n % 2 == 1:
            self.dx = np.full(n, 2*h/3)
            self.dx[1::2] *= 2
            self.dx[[0, -1]] *= .5
        else:
            raise ValueError("Unsupported quadrature grid")
        self.prior = norm.pdf(self.x, scale=.2) * self.dx
        self.teams = {}

    @lru_cache(maxsize=64)
    def transition(self, days):
        rho = 2 ** (-days/90)
        return norm.pdf(self.x[:, None] - rho*self.x, scale=.2*np.sqrt(1-rho*rho)) * self.dx[:, None]

    def forecast(self, team, day, rate):
        if team in self.teams:
            previous, weights = self.teams[team]
            assert day > previous
            predicted = self.transition((day - previous).days) @ weights
        else:
            predicted = self.prior
        deficit = abs(1. - predicted.sum())
        weights = predicted / predicted.sum()
        intensity = rate * np.exp(self.x - .02)
        mass = poisson.pmf(K[:, None], intensity) @ weights
        assert abs(mass.sum() - 1) < 1e-12
        return mass, (day, weights, intensity), deficit

    def update(self, team, state, y):
        day, weights, intensity = state
        weighted = weights * np.exp(y * np.log(intensity) - intensity)
        self.teams[team] = day, weighted / weighted.sum()


def run(folder):
    archived = json.loads(Path(__file__).with_name("particle_alarm_results.json").read_text())
    settings = [(97, "trapezoid"), (97, "simpson"), (193, "simpson"), (385, "simpson")]
    grids = [FilterGrid(*setting) for setting in settings]
    filters = [ScoringParticles(seed) for seed in SEEDS]
    names = ["source_recent_form", "poisson_particles", "poisson_grid_reference"]
    report = {}
    for season, games, rows, digest, receipt in baseline_seasons(folder):
        goals = {"|".join((g["date"], g["team1"], g["team2"])): g["score"]["ft"] for g in games}
        predictions, weeks, coarse, deficits = [], [], [], []
        for stamp, batch in groupby(rows, key=lambda r: r["id"][:10]):
            day = date.fromisoformat(stamp)
            pending = []
            for row in batch:
                pair = row["id"].split("|")[1:]
                rates = row["rates"]
                grid = [[f.forecast(t, day, mu) for t, mu in zip(pair, rates)] for f in grids]
                sims = [[f.forecast(t, day, mu) for t, mu in zip(pair, rates)] for f in filters]
                projected = [outcomes([v[0] for v in law]) for law in grid]
                sampled = np.mean([outcomes([v[0] for v in law]) for law in sims], axis=0)
                predictions.append([row["p"], sampled, projected[-1]])
                coarse.append(projected[:-1])
                deficits.append([max(v[2] for v in law) for law in grid])
                weeks.append(day.isocalendar()[:2])
                pending.append((pair, row["id"], grid + sims))
            for pair, key, laws in pending:
                for j, (team, observed) in enumerate(zip(pair, goals[key])):
                    for f, law in zip(grids + filters, laws):
                        f.update(team, law[j][1], observed)
        p, y = np.array(predictions), np.array([r["y"] for r in rows])
        metrics = score_arrays(p, y, weeks, names, 12)
        assert abs(metrics[0]["loss"] - receipt["metrics"][0]["loss"]) < 1e-12
        assert abs(metrics[1]["loss"] - archived[season]["metrics"][2]["loss"]) < 1e-12
        loss = -np.log(p[np.arange(len(y)), :, y])
        contrasts = {names[2]+"_vs_"+names[b]: dict(gain_pct=100*(1-loss[:, 2].sum()/loss[:, b].sum()),
            intervals_pct=blocks(p[:, [b, 2]], y, weeks, 12), hac=compare(loss[:, b]-loss[:, 2], weeks))
            for b in (0, 1)}
        errors = np.abs(np.array(coarse)-p[:, 2:3])
        report[season] = dict(paired=len(rows), source=len(games), fixture_sha256=digest, metrics=metrics,
            contrasts=contrasts, grids=settings, max_prior_mass_deficit=np.max(deficits, axis=0).tolist(),
            max_coarse_probability_error=errors.max(axis=(0, 2)).tolist(),
            rms_particle_probability_error=float(np.sqrt(np.mean((p[:, 1]-p[:, 2])**2))),
            max_particle_probability_error=float(np.max(np.abs(p[:, 1]-p[:, 2]))))
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
