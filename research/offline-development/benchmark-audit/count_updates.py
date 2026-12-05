"""Chronological Gamma–Poisson residual updates and mean-matched COM–Poisson laws."""
import json
import sys
from collections import defaultdict, deque
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.special import gammaln, logsumexp
from scipy.stats import nbinom, poisson
from head_to_head import baseline_seasons
from opponent_strength import blocks, score_arrays
from paired_hac import compare, holm

K = np.arange(65)
NAMES = ["source_recent_form","gamma_scoring","gamma_attack_defence","half_gamma_attack_defence",
         "cmp_under","cmp_over","prior_count_choice"]


def cmp_mass(means, nu):
    mu = np.asarray(means).reshape(-1)
    lo, hi = np.full(len(mu),-8.), np.full(len(mu),4.)
    for _ in range(48):
        theta = (lo+hi)/2
        logits = theta[:,None]*K-nu*gammaln(K+1)
        mass = np.exp(logits-logsumexp(logits,axis=1)[:,None])
        low = mass@K < mu
        lo = np.where(low,theta,lo)
        hi = np.where(low,hi,theta)
    ratio = np.exp(theta)/(K[-1]+1)**nu
    tail = mass[:,-1]*ratio/(1-ratio)
    assert (ratio<1).all() and tail.max()<1e-12 and np.max(np.abs(mass@K-mu))<1e-10
    return mass.reshape(*np.shape(means),len(K)),float(tail.max())


def outcomes(mass):
    h,a = mass
    p = np.array([h[1:]@np.cumsum(a)[:-1],h@a,a[1:]@np.cumsum(h)[:-1]])
    assert np.all(p>0) and abs(p.sum()-1)<1e-11
    return p/p.sum()


def run(folder):
    stats = defaultdict(lambda:np.zeros(2))
    history = deque()
    count_nll = np.zeros(3)
    report = {}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        goals = {"|".join([g["date"],g["team1"],g["team2"]]):g["score"]["ft"] for g in games}
        mu = np.array([r["rates"] for r in rows])
        laws, tails = zip(*(cmp_mass(mu,nu) for nu in (1.,1.2,.8)))
        selected = int(np.argmin(count_nll))
        prior_loss = count_nll.copy()
        models, weeks, changes = [], [], []
        for ds,group in groupby(enumerate(rows),lambda pair:pair[1]["id"][:10]):
            day = date.fromisoformat(ds)
            while history and (day-history[0][0]).days>365:
                _,key,value = history.popleft()
                stats[key] -= value
            batch = []
            for i,row in group:
                _,home,away = row["id"].split("|")
                obs = goals[row["id"]]
                assert max(obs)<=K[-1]
                scoring, joint = [], []
                for side,(team,opp) in enumerate(((home,away),(away,home))):
                    rate = mu[i,side]
                    attack,defence = ("score",team),("allow",opp)
                    shape, exposure = 12+stats[attack]
                    alpha,beta = 12+stats[defence]
                    nb = nbinom.pmf(K,shape,exposure/(exposure+rate))
                    avg = rate*np.sqrt((shape/exposure)*(alpha/beta))
                    pois = poisson.pmf(K,avg)
                    assert abs(nb.sum()-1)<1e-12 and abs(pois.sum()-1)<1e-12
                    scoring.append(nb)
                    joint.append(pois)
                    value = np.array([obs[side],rate])
                    batch.extend([(day,attack,value),(day,defence,value)])
                base = np.asarray(row["p"])
                adjusted = outcomes(joint)
                cmp = [outcomes(law[i]) for law in laws]
                models.append([base,outcomes(scoring),adjusted,(adjusted+base)/2,cmp[1],cmp[2],cmp[selected]])
                weeks.append(day.isocalendar()[:2])
                changes.append([-np.log(law[i,[0,1],obs]).sum() for law in laws])
            for _,key,value in batch:
                stats[key] += value
            history.extend(batch)
        p = np.array(models)
        y = np.array([r["y"] for r in rows])
        m = score_arrays(p,y,weeks,NAMES,36)
        assert abs(m[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {n:dict(intervals_pct=blocks(p[:,[0,j]],y,weeks,36),
            hac=compare(loss[:,0]-loss[:,j],weeks)) for j,n in enumerate(NAMES) if j}
        period = np.sum(changes,axis=0)
        report[season] = dict(paired=len(y),source=len(games),fixture_sha256=digest,metrics=m,contrasts=contrasts,
            nus=[1.,1.2,.8],previous_count_nll=prior_loss.tolist(),chosen_nu=[1.,1.2,.8][selected],
            current_count_nll=period.tolist(),max_omitted_mass_bounds=tails)
        count_nll += period
    holm([v["hac"] for s in report.values() for v in s["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
