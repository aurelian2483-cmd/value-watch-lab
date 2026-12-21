"""Development diagnostics for nonoverlapping blocks of eight eligible matches."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.stats import f, genextreme, gumbel_r
from head_to_head import baseline_seasons


def reference():
    rng = np.random.default_rng(2112)
    bounds = f.ppf([.025, .975], 7, 7)
    results = {}
    for rho in (0, .6):
        draws = rng.normal(size=(50000, 2, 8))
        for i in range(1, 8):
            draws[:, :, i] = rho * draws[:, :, i-1] + np.sqrt(1-rho**2) * draws[:, :, i]
        var = draws.var(axis=2)
        ratio = var[:, 0] / var[:, 1]
        results[str(rho)] = float(np.mean((ratio < bounds[0]) | (ratio > bounds[1])))
    return bounds, results


def distribution(past):
    loc, scale = gumbel_r.fit(past)
    control = gumbel_r(loc, scale)
    def objective(theta):
        shape, center, log_scale = theta
        lp = genextreme.logpdf(past, shape, loc=center, scale=np.exp(log_scale))
        return -np.logaddexp(np.log(.95)+lp, np.log(.05)+control.logpdf(past)).sum() + 8*shape**2
    fit = minimize(objective, [0, loc, np.log(scale)], method="Nelder-Mead",
                   bounds=[(-.4, .4), (0, 10), (-4, 3)], options={"maxiter":2000})
    assert fit.success
    shape, center, log_scale = fit.x
    return control, genextreme(shape, loc=center, scale=np.exp(log_scale)), fit.x.tolist()


def replay(folder):
    bounds, simulation = reference()
    result = dict(block_size=8, f_bounds=bounds.tolist(), simulated_outside=simulation, seasons={})
    past = []
    for season, games, rows, digest, _ in baseline_seasons(folder):
        margins = {"|".join([g["date"], g["team1"], g["team2"]]): np.subtract(*g["score"]["ft"]) for g in games}
        z = []
        for r in rows:
            h, a = r["rates"]
            z.append((margins[r["id"]] - (h-a))/np.sqrt(h+a))
        n = len(z)//8
        blocks = np.array(z[:8*n]).reshape(n, 8)
        maxima = abs(blocks).max(axis=1)
        variances = blocks[:2*(n//2)].var(axis=1).reshape(-1, 2)
        assert np.all(variances > 0)
        ratios = variances[:, 1]/variances[:, 0]
        record = dict(fixtures=len(rows), fixture_sha256=digest, blocks=n, unused=len(z)%8,
                      past_blocks=len(past), variance_pairs=len(ratios),
                      outside=int(np.sum((ratios < bounds[0]) | (ratios > bounds[1]))))
        if past:
            base, tail, parameters = distribution(np.array(past))
            base_loss = -base.logpdf(maxima)
            loss = -np.logaddexp(np.log(.05)-base_loss, np.log(.95)+tail.logpdf(maxima))
            diff = base_loss-loss
            rng = np.random.default_rng(212121)
            # Circular moving-block bootstrap with two consecutive maxima per draw.
            starts = rng.integers(n, size=(20000, (n+1)//2))
            idx = np.stack([starts, (starts+1)%n], axis=2).reshape(20000, -1)[:, :n]
            pit = .95*tail.cdf(maxima)+.05*base.cdf(maxima)
            record.update(parameters=parameters, control_density_loss=base_loss.mean(), mixture_density_loss=loss.mean(),
                          paired_advantage=diff.mean(), interval_99=np.quantile(diff[idx].mean(axis=1), [.005,.995]).tolist(),
                          central80_coverage=[np.mean((v>=.1)&(v<=.9)) for v in (base.cdf(maxima),pit)])
        result["seasons"][season] = record
        past.extend(maxima)
    return result


if __name__ == "__main__":
    print(json.dumps(replay(Path(sys.argv[1])), indent=2, allow_nan=False))
