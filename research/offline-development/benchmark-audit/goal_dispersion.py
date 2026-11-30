"""Change only goal-count dispersion on the inspected EPL development seasons."""
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np

from opponent_strength import BLOB, HERE, PIN, blocks, evaluate, load_season, score_arrays

METHODS = ["source_recent_form", "negative_binomial_010", "prior_date_negative_binomial", "zero_inflation_005"]
COMPARISONS = 18

def marginal(mean, alpha=0., zero_mass=0., size=12):
    # NB2 has variance mean + alpha * mean**2. This recurrence also has the Poisson limit.
    mu = mean / (1 - zero_mass)
    mass = np.empty(size)
    mass[0] = np.exp(-np.log1p(alpha * mu) / alpha if alpha else -mu)
    for k in range(1, size):
        mass[k] = mass[k-1] * mu * (1 + (k-1)*alpha) / (k * (1 + alpha*mu))
    mass *= 1 - zero_mass
    mass[0] += zero_mass
    return mass

def forecasts(rows, goals):
    predictions, labels, weeks, diagnostics = [], [], [], []
    residual_sum, exposure = 0., 0.
    for day, batch in groupby(rows, key=lambda row: row["id"][:10]):
        # Shrink towards a Poisson model with 50 squared-goal units of prior exposure.
        alpha = np.clip(residual_sum / (50 + exposure), 0, .5)
        for row in batch:
            mu = np.asarray(row["rates"])
            obs = np.asarray(goals[row["id"]])
            probs, count_loss, omitted, zeros = [], [], [], []
            for shape, zero in [(0.,0.),(.1,0.),(alpha,0.),(0.,.05)]:
                h,a = (marginal(m, shape, zero) for m in mu)
                joint = np.outer(h, a)
                z = joint.sum()
                probs.append(np.array([np.tril(joint,-1).sum(),joint.trace(),np.triu(joint,1).sum()])/z)
                realized = [mass[k] if k < len(mass) else marginal(m, shape, zero, k+1)[k]
                            for k,m,mass in zip(obs,mu,(h,a))]
                count_loss.append(-np.log(realized).mean())
                omitted.append(1-z)
                zeros.append(.5*(h[0]+a[0]))
            np.testing.assert_allclose(probs[0], row["p"], rtol=0, atol=1e-12)
            probs[0] = row["p"]
            y = 0 if obs[0]>obs[1] else 2 if obs[0]<obs[1] else 1
            assert y == row["y"]
            predictions.append(probs)
            labels.append(y)
            weeks.append(date.fromisoformat(day).isocalendar()[:2])
            diagnostics.append((alpha,count_loss,omitted,zeros,(obs==0).mean()))
            residual_sum += ((obs-mu)**2-obs).sum()
            exposure += (mu**2).sum()
    return np.array(predictions), np.array(labels), weeks, diagnostics

def run(folder):
    source = subprocess.check_output(["git","-C",HERE,"show",PIN+":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()==BLOB
    checked = json.loads((HERE/"opponent_strength_results.json").read_text())
    report = {}
    with tempfile.TemporaryDirectory() as tmp:
        core = Path(tmp)/"source.cjs"
        core.write_bytes(source)
        for season, receipt in checked.items():
            fixtures = load_season(folder,season)
            rows = evaluate(fixtures,core)
            keys = [r["id"] for r in rows]
            digest = hashlib.sha256("\n".join(keys).encode()).hexdigest()
            assert digest == receipt["fixture_sha256"] and len(keys)==len(set(keys))==receipt["n"]
            goals = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in fixtures}
            p,y,w,diag = forecasts(rows,goals)
            assert (p>0).all() and np.allclose(p.sum(axis=2),1)
            alphas, count_loss, omitted, zeros, observed = map(np.asarray,zip(*diag))
            cumulative = np.cumsum(p,axis=2)[:,:,:2]
            target = np.cumsum(np.eye(3)[y],axis=1)[:,:2]
            scores = score_arrays(p,y,w,METHODS,COMPARISONS)
            assert abs(scores[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
            report[season] = dict(source_rows=len(fixtures),paired=len(keys),fixture_sha256=digest,
                adaptive_alpha_range=[alphas.min(),alphas.max()],adaptive_alpha_mean=alphas.mean(),
                metrics=scores,diagnostics={name:dict(mean_goal_count_log_loss=count_loss[:,i].mean(),
                    zero_goal_frequency_error=(zeros[:,i]-observed).mean(),max_excluded_joint_mass=omitted[:,i].max(),
                    ranked_probability_score=np.square(cumulative[:,i]-target).mean()) for i,name in enumerate(METHODS)},
                paired_intervals_pct={name:blocks(p[:,[0,i]],y,w,COMPARISONS)
                                      for i,name in enumerate(METHODS) if i})
    return report

if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
