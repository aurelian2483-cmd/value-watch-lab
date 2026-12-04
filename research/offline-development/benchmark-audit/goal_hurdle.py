"""Inspect full Poisson margins, a zero hurdle and marginal count calibration."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from scipy.optimize import brentq
from scipy.special import expit, logit, xlogy
from scipy.stats import poisson, skellam

from head_to_head import baseline_seasons
from opponent_strength import blocks, score_arrays


def fit(previous_p0, previous_goals):
    if not len(previous_p0):
        return np.zeros(2)
    offsets = []
    for z, y in zip(np.array(previous_p0).T, np.array(previous_goals).T):
        linear = logit(z)
        # Gaussian prior with SD 0.5 on each zero-probability log odds shift.
        def derivative(shift):
            return (expit(linear + shift) - (y == 0)).sum() + 4 * shift
        offsets.append(brentq(derivative, -20, 20))
    return np.array(offsets)


def forecasts(mu, offsets):
    h, a = mu.T
    full = np.stack([skellam.sf(0, h, a), skellam.pmf(0, h, a), skellam.cdf(-1, h, a)], axis=1)
    z = np.exp(-mu)
    new = expit(logit(z) + offsets)
    def one_zero(p):
        home, away = p.T
        return np.column_stack([(1 - home) * away, home * away, home * (1 - away)])
    positive_joint = (full - one_zero(z)) / (1 - z).prod(axis=1)[:, None]
    hurdle = one_zero(new) + positive_joint * (1 - new).prod(axis=1)[:, None]
    assert np.all(positive_joint >= 0) and np.allclose(positive_joint.sum(axis=1), 1)
    return full, hurdle, z, new


def diagnostics(mu, obs, z, new, u):
    # Conditional positive-count law is shared. Preserve outcome/side alignment across models.
    cdf = poisson.cdf(obs - 1, mu)
    mass = poisson.pmf(obs, mu)
    positive = obs > 0
    results = {}
    for name, p0 in (("full_poisson", z), ("prior_season_hurdle", new)):
        scale = (1 - p0) / (1 - z)
        pmf = np.where(positive, mass * scale, p0)
        lower = np.where(positive, p0 + scale * (cdf - z), 0)
        pit = lower + u * pmf
        mean = mu * scale
        dev = 2 * (xlogy(obs, obs / mean) - obs + mean)
        assert ((pit >= 0) & (pit <= 1)).all()
        results[name] = dict(mean_count_log_loss=(-np.log(pmf)).mean(axis=0).tolist(),
            mean_poisson_deviance=dev.mean(axis=0).tolist(), zero_frequency_error=(p0 - (obs == 0)).mean(axis=0).tolist(),
            randomized_pit_deciles=[np.histogram(q, bins=np.linspace(0, 1, 11))[0].tolist() for q in pit.T])
    return results


def run(folder, observe=None):
    previous_p0, previous_goals, report = [], [], {}
    names = ["source_recent_form", "full_skellam", "prior_season_hurdle"]
    for season, fixtures, rows, digest, receipt in baseline_seasons(folder):
        goals = {"|".join([r["date"], r["team1"], r["team2"]]):r["score"]["ft"] for r in fixtures}
        y = np.array([r["y"] for r in rows])
        mu = np.array([r["rates"] for r in rows])
        observed = np.array([goals[r["id"]] for r in rows])
        np.testing.assert_array_equal(y, 1 - np.sign(observed[:, 0] - observed[:, 1]))
        offsets = fit(previous_p0, previous_goals)
        full, hurdle, z, new = forecasts(mu, offsets)
        p = np.stack([np.array([r["p"] for r in rows]), full, hurdle], axis=1)
        assert (p > 0).all() and np.allclose(p.sum(axis=2), 1, rtol=0, atol=1e-12)
        weeks = [date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        scores = score_arrays(p, y, weeks, names, 18)
        assert abs(scores[0]["loss"] - receipt["metrics"][0]["loss"]) < 1e-12
        u = np.random.default_rng(20261204 + int(season[:4])).random(mu.shape)
        losses = -np.log(p[np.arange(len(y)), :, y])
        contrasts = {}
        for i,j in [(0,1), (0,2), (1,2)]:
            contrasts[names[j] + "_vs_" + names[i]] = dict(gain_pct=100*(1-losses[:,j].sum()/losses[:,i].sum()),
                intervals_pct=blocks(p[:,[i,j]], y, weeks, 18))
        if observe is not None:
            observe(season, p, y, weeks, names, [(0, j) for j in range(1, len(names))] + [(1, 2)])
        report[season] = dict(source=len(fixtures), paired=len(y), fixture_sha256=digest,
            prior_fixtures=len(previous_p0), zero_logit_offsets=offsets.tolist(), metrics=scores,
            diagnostics=diagnostics(mu, observed, z, new, u), contrasts=contrasts)
        previous_p0.extend(z)
        previous_goals.extend(observed)
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
