"""Poisson scoring particles and one-appearance responses to prior cumulative scoring errors."""
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.stats import poisson
from count_updates import K, outcomes
from head_to_head import baseline_seasons
from latent_form import TeamState
from opponent_strength import blocks, score_arrays
from paired_hac import compare, holm

SEEDS = (81201, 81202, 81203)
N = 1024
NAMES = ["source_recent_form", "ou_kalman", "poisson_particles", "half_particles", "cusum_next"]
PAIRS = [(0, 2), (0, 3), (0, 4), (1, 2)]
FAMILY = 6 * len(PAIRS)


def shifted_recent_form(rates, signals, full_support=False):
    """Retain the benchmark's normalized 0–11 score grid for alarm adjustments."""
    changed = rates * np.exp(.15 * signals)
    if full_support:
        return outcomes(poisson.pmf(K, changed[:, None]))
    mass = poisson.pmf(np.arange(12), changed[:, None])
    return outcomes(mass / mass.sum(axis=1, keepdims=True))


class ScoringParticles:
    def __init__(self, seed):
        self.rng = np.random.default_rng(seed)
        self.teams = {}

    def forecast(self, team, day, rate):
        if team in self.teams:
            previous, x, weights = self.teams[team]
            assert day > previous
            rho = 2 ** (-(day - previous).days / 90)
            x = rho * x + .2 * np.sqrt(1 - rho**2) * self.rng.normal(size=N)
        else:
            x = self.rng.normal(0, .2, N)
            weights = np.full(N, 1 / N)
        intensity = rate * np.exp(x - .02)
        term = np.exp(-intensity)
        mass = [term @ weights]
        for k in range(1, 41):
            term = term * intensity / k
            mass.append(term @ weights)
        assert abs(sum(mass) - 1) < 1e-12
        return np.array(mass), (day, x, weights, intensity)

    def update(self, team, forecast, observed):
        day, x, weights, intensity = forecast
        w = weights * np.exp(observed * np.log(intensity) - intensity)
        w /= w.sum()
        ess = 1 / (w @ w)
        if ess < N / 2:
            cdf = np.cumsum(w)
            cdf[-1] = 1.
            indices = np.searchsorted(cdf, (np.arange(N) + self.rng.random()) / N)
            x, w = x[indices], np.full(N, 1 / N)
        self.teams[team] = day, x, w
        return ess


class ScoringAlarm:
    def __init__(self):
        self.teams = {}

    def prior(self, team, day):
        if team in self.teams:
            prev, up, down, flag = self.teams[team]
            assert day > prev
            if (day - prev).days <= 180:
                return up, down, flag
        return 0., 0., 0

    def update(self, team, day, prior, error):
        up = max(0., prior[0] + error - .5)
        down = min(0., prior[1] + error + .5)
        flag = int(up >= 3) - int(down <= -3)
        self.teams[team] = (day, 0. if flag else up, 0. if flag else down, flag)


def run(folder, full_support=False):
    particles = [ScoringParticles(seed) for seed in SEEDS]
    gaussian, alarm = TeamState(True), ScoringAlarm()
    archived = json.loads(Path(__file__).with_name("latent_form_results.json").read_text())
    report = {}
    for season, games, rows, digest, receipt in baseline_seasons(folder):
        goals = {"|".join((g["date"], g["team1"], g["team2"])): g["score"]["ft"] for g in games}
        predictions, per_seed, ess, weeks, flags = [], [], [], [], []
        for stamp, group in groupby(rows, key=lambda r: r["id"][:10]):
            day, batch = date.fromisoformat(stamp), list(group)
            teams = [r["id"].split("|")[1:] for r in batch]
            assert len(set(sum(teams, []))) == 2 * len(batch)
            design = gaussian.prepare(day, [(("score", t), ("allow", opp))
                                            for h, a in teams for t, opp in ((h, a), (a, h))])
            rates = np.array([r["rates"] for r in batch]).ravel()
            gaussian_rate = np.clip(rates + np.sqrt(rates) * (design @ gaussian.mean), .15, 4.)
            mass = poisson.pmf(K, gaussian_rate[:, None])
            pending = []
            for i, (row, pair) in enumerate(zip(batch, teams)):
                rate = np.array(row["rates"])
                base = np.array(row["p"])
                laws = [[particle.forecast(t, day, mu) for t, mu in zip(pair, rate)] for particle in particles]
                seed_probs = np.array([outcomes([v[0] for v in law]) for law in laws])
                combined = seed_probs.mean(axis=0)
                previous = [alarm.prior(t, day) for t in pair]
                signals = np.array([v[2] for v in previous])
                shifted = base
                if np.any(signals):
                    shifted = shifted_recent_form(rate, signals, full_support)
                predictions.append([base, outcomes(mass[2*i:2*i+2]), combined, (base + combined)/2, shifted])
                per_seed.append(seed_probs)
                flags.append(signals)
                weeks.append(day.isocalendar()[:2])
                pending.append((pair, rate, previous, laws, row["id"]))
            for pair, rate, previous, laws, key in pending:
                for j, (team, observed) in enumerate(zip(pair, goals[key])):
                    alarm.update(team, day, previous[j], (observed - rate[j]) / np.sqrt(rate[j]))
                    for particle, law in zip(particles, laws):
                        ess.append(particle.update(team, law[j][1], observed))
            counts = np.array([goals[r["id"]] for r in batch]).ravel()
            gaussian.update(design, (counts - rates) / np.sqrt(rates))

        p, seeds = np.array(predictions), np.array(per_seed)
        y = np.array([r["y"] for r in rows])
        metrics = score_arrays(p, y, weeks, NAMES, FAMILY)
        assert abs(metrics[0]["loss"] - receipt["metrics"][0]["loss"]) < 1e-12
        assert abs(metrics[1]["loss"] - archived[season]["metrics"][2]["loss"]) < 1e-12
        losses = -np.log(p[np.arange(len(y)), :, y])
        contrasts = {NAMES[c] + "_vs_" + NAMES[b]: dict(
            gain_pct=100 * (1 - losses[:, c].sum() / losses[:, b].sum()),
            intervals_pct=blocks(p[:, [b, c]], y, weeks, FAMILY),
            hac=compare(losses[:, b] - losses[:, c], weeks)) for b, c in PAIRS}
        flags = np.array(flags)
        active = np.any(flags != 0, axis=1)
        report[season] = dict(source=len(games), paired=len(y), fixture_sha256=digest, metrics=metrics,
            contrasts=contrasts, particles_per_seed=N, seeds=list(SEEDS),
            seed_losses=(-np.log(seeds[np.arange(len(y)), :, y]).mean(axis=0)).tolist(),
            maximum_seed_probability_range=float(np.ptp(seeds, axis=1).max()),
            resampling_updates=int(np.sum(np.array(ess) < N/2)), minimum_ess=min(ess),
            alarms=dict(matches=int(active.sum()), up=int((flags > 0).sum()), down=int((flags < 0).sum()),
                        active_loss=losses[active][:, [0, 4]].mean(axis=0).tolist() if active.any() else []))
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
