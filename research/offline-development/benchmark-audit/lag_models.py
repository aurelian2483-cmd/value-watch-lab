"""Frozen team-season residual dynamics and forward-only switching Poisson forecasts."""
import json
import sys
from collections import defaultdict
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.signal import lfilter
from scipy.special import softmax
from scipy.stats import poisson
from head_to_head import baseline_seasons
from count_updates import K, outcomes
from opponent_strength import HERE, blocks, score_arrays
from paired_hac import compare, holm
from regime_form import MULTIPLIERS
from six_seasons import vector

NAMES = ["source_recent_form", "frozen_ma", "frozen_ar", "frozen_var", "half_ma",
         "constant_regime", "switching_ar", "half_switching_ar"]
PAIRS = [(0,j) for j in range(1,len(NAMES))] + [(2,1),(2,3),(5,6)]


def fit(history):
    if not history:
        return np.zeros(2), np.zeros(2), np.zeros((2,2))
    x = np.vstack([v[:-1] for v in history])
    y = np.vstack([v[1:] for v in history])
    ar = np.clip(np.sum(x*y,axis=0)/(25+np.sum(x*x,axis=0)), -.9, .9)
    joint = np.linalg.solve(25*np.eye(2)+x.T@x, x.T@y)
    radius = max(abs(np.linalg.eigvals(joint)))
    if radius > .9:
        joint *= .9/radius
    ma = []
    for side in range(2):
        def objective(theta):
            loss = 25*theta**2
            for v in history:
                innovations = lfilter([1.], [1.,theta], v[:,side])
                loss += innovations @ innovations
            return loss
        optimum = minimize_scalar(objective, bounds=(-.8,.8), method="bounded")
        if not optimum.success:
            raise ValueError(optimum.message)
        ma.append(optimum.x)
    return np.array(ma), ar, joint


class Switching:
    def __init__(self, slopes):
        self.slopes = np.array(slopes)
        self.state = {}

    def issue(self, team, day, rate):
        prior = np.full(2,.5)
        lag = 0.
        if team in self.state:
            last, posterior, residual = self.state[team]
            gap = (day-last).days
            assert gap > 0
            prior += (posterior-.5)*2**(-gap/90)
            lag = np.clip(residual,-2,2) * 2**(-gap/90)
        mu = rate * MULTIPLIERS * np.exp(self.slopes*lag)
        return poisson.pmf(K[:,None],mu) @ prior, (team, day, rate, prior, mu)

    def observe(self, issued, goal):
        team, day, rate, prior, mu = issued
        posterior = softmax(np.log(prior) + goal*np.log(mu) - mu)
        self.state[team] = day, posterior, (goal-rate)/np.sqrt(rate)


def run(folder):
    history, report = [], {}
    regimes = [Switching([0.,0.]), Switching([-.2,.2])]
    ref = json.loads((HERE/"regime_form_results.json").read_text())
    for season, games, rows, digest, receipt in baseline_seasons(folder):
        ma, ar, joint = fit(history)
        prior_pairs = sum(len(v)-1 for v in history)
        current, last, innovation = defaultdict(list), {}, {}
        goals = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in games}
        forecasts, weeks = [], []
        for stamp, cohort in groupby(rows, key=lambda r:r["id"][:10]):
            day = date.fromisoformat(stamp)
            pending, updates = {}, []
            for row in cohort:
                teams = row["id"].split("|")[1:]
                rates = np.asarray(row["rates"])
                means = []
                for team in teams:
                    x = last.get(team,np.zeros(2))
                    means.append([ma*innovation.get(team,np.zeros(2)), ar*x, x@joint])
                home, away = np.array(means)
                correction = np.stack([(home[:,0]+away[:,1])/2,(away[:,0]+home[:,1])/2],axis=1)
                laws = [vector(*mu) for mu in np.clip(rates+np.sqrt(rates)*correction,.15,4)]
                obs = goals[row["id"]]
                for regime in regimes:
                    masses, evidence = zip(*(regime.issue(t,day,mu) for t,mu in zip(teams,rates)))
                    laws.append(outcomes(masses))
                    updates.extend((regime,e,g) for e,g in zip(evidence,obs))
                base = np.array(row["p"])
                moving, ordinary, multivariate, control, switching = laws
                forecasts.append([base,moving,ordinary,multivariate,(base+moving)/2,control,switching,(base+switching)/2])
                z = (obs-rates)/np.sqrt(rates)
                for t, v in zip(teams,[z,z[::-1]]):
                    assert t not in pending
                    pending[t] = v
                weeks.append(day.isocalendar()[:2])
            for t,v in pending.items():
                innovation[t] = v-ma*innovation.get(t,np.zeros(2))
                last[t] = v
                current[t].append(v)
            for model,e,g in updates:
                model.observe(e,g)
        history.extend(np.array(v) for v in current.values())
        p, y = np.array(forecasts), np.array([r["y"] for r in rows])
        assert (p>0).all() and np.allclose(p.sum(axis=2),1.,atol=1e-12,rtol=0)
        family = len(PAIRS)*6
        metrics = score_arrays(p,y,weeks,NAMES,family)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        assert abs(metrics[5]["loss"]-ref[season]["metrics"][1]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for b,c in PAIRS:
            delta = loss[:,b]-loss[:,c]
            hac = compare(delta,weeks) if np.max(abs(delta))>1e-13 else dict(
                mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
            contrasts[NAMES[c]+"_vs_"+NAMES[b]] = dict(gain_pct=100*(1-loss[:,c].sum()/loss[:,b].sum()),
                intervals_pct=blocks(p[:,[b,c]],y,weeks,family),hac=hac)
        report[season] = dict(source=len(games),paired=len(rows),fixture_sha256=digest,prior_lag_pairs=prior_pairs,
            ma=ma.tolist(),ar=ar.tolist(),var_matrix=joint.tolist(),metrics=metrics,contrasts=contrasts)
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
