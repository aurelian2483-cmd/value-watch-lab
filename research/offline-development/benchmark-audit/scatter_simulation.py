"""Earlier-season scatter projections and a constant-rate event simulation audit."""
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import numpy as np
from scipy.stats import chi2, skellam
from sklearn.covariance import MinCovDet

from goal_dispersion import BLOB, HERE, PIN, blocks, evaluate, load_season, score_arrays
from six_seasons import vector
from paired_hac import compare

METHODS = ["source_recent_form", "ordinary_axis", "raw_mcd_axis"]
N_PATHS = 4096


def simulate(h, a, rng):
    """Superposed constant hazards over a unit-length match."""
    live = np.arange(N_PATHS)
    margin = np.zeros(N_PATHS, dtype=int)
    times = np.zeros(N_PATHS)
    while len(live):
        times[live] += rng.exponential(1 / (h + a), len(live))
        live = live[times[live] <= 1]
        margin[live] += np.where(rng.random(len(live)) < h / (h + a), 1, -1)
    return np.array([(margin > 0).mean(), (margin == 0).mean(), (margin < 0).mean()])


def correction(x, train, errors, robust):
    if robust:
        fit = MinCovDet(random_state=1612, support_fraction=.75).fit(train)
        center, cov = fit.raw_location_, fit.raw_covariance_
    else:
        center, cov = train.mean(axis=0), np.cov(train.T, bias=True)
    direction = np.linalg.eigh(cov)[1][:, -1]
    z = (train - center) @ direction
    slope = z @ errors / (z @ z + 25)
    correction = np.outer((x - center) @ direction, slope)
    return np.clip(np.exp(x) + correction, .15, 4), dict(center=center.tolist(),
        covariance=cov.tolist(), direction=direction.tolist(), slope=slope.tolist())


def run(folder):
    source = subprocess.check_output(["git","-C",HERE,"show",PIN+":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest() == BLOB
    receipts = json.loads((HERE/"opponent_strength_results.json").read_text())
    train, errors, result = [], [], {}
    with tempfile.TemporaryDirectory() as tmp:
        core = Path(tmp)/"source.cjs"
        core.write_bytes(source)
        for season, receipt in sorted(receipts.items()):
            fixtures = load_season(folder, season)
            rows = evaluate(fixtures, core)
            ids = [r["id"] for r in rows]
            digest = hashlib.sha256("\n".join(ids).encode()).hexdigest()
            assert digest == receipt["fixture_sha256"] and len(set(ids)) == receipt["n"]
            rates = np.array([r["rates"] for r in rows])
            x = np.log(rates)
            source_p = np.array([r["p"] for r in rows])
            pred, fits = [source_p], []
            for robust in [False, True]:
                if train:
                    mu, fit = correction(x, np.vstack(train), np.vstack(errors), robust)
                    pred.append(np.array([vector(*pair) for pair in mu]))
                    fits.append(fit)
                else:
                    pred.append(source_p)
            rng = np.random.default_rng(161200 + int(season[:4]))
            simulated = np.array([simulate(*pair,rng) for pair in rates])
            h,a = rates.T
            exact = np.stack([skellam.sf(0,h,a), skellam.pmf(0,h,a), skellam.cdf(-1,h,a)],axis=1)
            diff = simulated - exact
            # Multinomial Pearson discrepancy with two independent outcome dimensions.
            pearson = N_PATHS * np.sum(diff**2 / exact, axis=1)
            assert N_PATHS * exact.min() > 5
            goals = {"|".join([g["date"],g["team1"],g["team2"]]):g["score"]["ft"] for g in fixtures}
            train.append(x)
            errors.append(np.array([goals[key] for key in ids])-rates)
            p = np.stack(pred,axis=1)
            y = np.array([r["y"] for r in rows])
            weeks = [date.fromisoformat(key[:10]).isocalendar()[:2] for key in ids]
            metrics = score_arrays(p,y,weeks,METHODS,18)
            assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
            loss = -np.log(p[np.arange(len(y)),:,y])
            contrasts = {}
            for base,i in [(0,1),(0,2),(1,2)]:
                delta = loss[:,base] - loss[:,i]
                contrasts[METHODS[i]+"_vs_"+METHODS[base]] = dict(
                    hac=compare(delta,weeks) if np.any(delta) else dict(mean_loss_advantage=0.,raw_two_sided_p=1.),
                    paired_blocks=blocks(p[:,[base,i]],y,weeks,18))
            result[season] = dict(fixture_sha256=digest,metrics=metrics,contrasts=contrasts,fits=fits,
                simulation=dict(paths_per_fixture=N_PATHS,root_mean_square_error=float(np.sqrt(np.mean(diff**2))),
                    pearson_mean=float(pearson.mean()),
                    pearson_inside_95=int((pearson <= chi2.ppf(.95, 2)).sum()),
                    smallest_expected_count=float(N_PATHS*exact.min()),
                    expected_rmse=float(np.sqrt((exact*(1-exact)/N_PATHS).mean())),
                    mean_class_error=diff.mean(axis=0).tolist(),
                    max_grid_truncation_difference=float(np.max(np.abs(source_p-exact)))))
    return result


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
