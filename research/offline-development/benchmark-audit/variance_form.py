"""Keep pre-event scoring means fixed and vary the conditional goal-count dispersion."""
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from count_updates import outcomes
from goal_dispersion import marginal
from head_to_head import baseline_seasons
from opponent_strength import blocks, score_arrays
from paired_hac import compare, holm

NAMES = ["source_recent_form", "prior_constant", "ew_variance", "prior_arch", "fixed_garch", "half_arch"]
PAIRS = [(0, j) for j in range(1, 6)] + [(1, 2), (1, 3), (2, 3), (3, 4)]
FAMILY = 6 * len(PAIRS)


def fit(prior):
    if not prior:
        return 1., 1., 0.
    lag, target = np.array(prior).T
    level = (20 + target.sum()) / (20 + len(target))
    def objective(params):
        intercept, slope = params
        variance = intercept + slope*lag
        return (np.log(variance) + target/variance).sum() + 20*(np.log(intercept)+1/intercept) + 20*slope*slope
    result = minimize(objective, (level, .01), method="L-BFGS-B", bounds=[(.05, 10), (0, .95)])
    if not result.success:
        raise ArithmeticError(result.message)
    return level, *result.x


def forecast(rates, variances):
    alpha = np.clip((np.array(variances)-1)/rates, 0., .5)
    masses = np.array([marginal(mu, a) for mu, a in zip(rates, alpha)])
    norms = masses.sum(axis=1, keepdims=True)
    return outcomes(masses/norms), alpha


def run(folder):
    prior, report = [], {}
    for season, games, rows, digest, receipt in baseline_seasons(folder):
        goals = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in games}
        level, intercept, slope = fit(prior)
        ntrain = len(prior)
        history, predictions, weeks, dispersed, residual_scores = {}, [], [], [], []
        for stamp, group in groupby(rows, key=lambda r:r["id"][:10]):
            pending = []
            for row in group:
                pair = row["id"].split("|")[1:]
                rates = np.array(row["rates"])
                lag, ew, garch = np.array([history.get(t, (1.,level,level)) for t in pair]).T
                variances = [np.ones(2), np.full(2,level), ew, intercept+slope*lag, garch]
                projections = [forecast(rates, v) for v in variances]
                p = [v[0] for v in projections]
                np.testing.assert_allclose(p[0], row["p"], rtol=0, atol=1e-12)
                p[0] = np.array(row["p"])
                predictions.append([*p, (p[0]+p[3])/2])
                dispersed.append([np.any(a>0) for _,a in projections])
                weeks.append(date.fromisoformat(stamp).isocalendar()[:2])
                pending.append((row["id"],pair,rates,variances,lag,ew,garch))
            for key,pair,rates,variances,lag,ew,garch in pending:
                squared = (np.array(goals[key])-rates)**2/rates
                residual_scores.append([np.mean(np.log(v)+squared/v) for v in variances])
                for j,t in enumerate(pair):
                    history[t] = (squared[j], .85*ew[j]+.15*squared[j], .10*level+.10*squared[j]+.80*garch[j])
                    prior.append((lag[j],squared[j]))
        p = np.array(predictions)
        y = np.array([r["y"] for r in rows])
        metrics = score_arrays(p,y,weeks,NAMES,FAMILY)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        losses = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for b,c in PAIRS:
            delta = losses[:,b]-losses[:,c]
            if np.max(abs(delta))<1e-12:
                hac = dict(mean_loss_advantage=float(delta.mean()), standard_error=0., raw_two_sided_p=1.)
            else:
                hac = compare(delta,weeks)
            contrasts[NAMES[c]+"_vs_"+NAMES[b]] = dict(gain_pct=100*(1-losses[:,c].sum()/losses[:,b].sum()),
                hac=hac, intervals_pct=blocks(p[:,[b,c]],y,weeks,FAMILY))
        report[season] = dict(fixture_sha256=digest,paired=len(rows),source=len(games),metrics=metrics,contrasts=contrasts,
            earlier_team_scores=ntrain,constant=level,arch_intercept=intercept,arch_slope=slope,
            fixtures_with_overdispersion=dict(zip(NAMES[:5],np.sum(dispersed,axis=0).tolist())),
            gaussian_variance_scores=dict(zip(NAMES[:5],np.mean(residual_scores,axis=0).tolist())))
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
