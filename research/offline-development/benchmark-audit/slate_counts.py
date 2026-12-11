"""Conditional score for the count of home wins and draws among a day's eligible fixtures."""
import json
import sys
from collections import defaultdict
from datetime import date
from itertools import groupby
from pathlib import Path
import numpy as np
from scipy.special import gammaln
from head_to_head import baseline_seasons
from paired_hac import compare,holm

NAMES = ["shared_multinomial","fixture_convolution","fixed_dirichlet_20","prior_dirichlet"]
GRID = [10.,50.,200.,np.inf]


def convolution(probs):
    n = len(probs)
    mass = np.zeros((n+1,n+1))
    mass[0,0] = 1.
    for home,draw,away in probs:
        new = away*mass
        new[1:] += home*mass[:-1]
        new[:,1:] += draw*mass[:,:-1]
        mass = new
    return mass


def distribution(n,mean,strength):
    h,d = np.tril_indices(n+1)
    # Index a triangle by total non-away results, then by draw count.
    counts = np.column_stack((h-d,d,n-h))
    logp = gammaln(n+1)-gammaln(counts+1).sum(axis=1)
    if np.isinf(strength):
        logp += counts@np.log(mean)
    else:
        alpha = strength*mean
        logp += gammaln(strength)-gammaln(strength+n)+(gammaln(alpha+counts)-gammaln(alpha)).sum(axis=1)
    out = np.zeros((n+1,n+1))
    out[counts[:,0],counts[:,1]] = np.exp(logp)
    return out


def bounds(loss,weeks):
    offsets = np.array([(date.fromisocalendar(*w,1)-date.fromisocalendar(*weeks[0],1)).days//7 for w in weeks])
    sums = np.zeros((offsets.max()+1,loss.shape[1]))
    np.add.at(sums,offsets,loss)
    n = len(sums)
    rng = np.random.default_rng(20261211)
    starts = rng.integers(n,size=(20000,(n+3)//4))
    ix = ((starts[:,:,None]+np.arange(4))%n).reshape(len(starts),-1)[:,:n]
    boot = sums[ix].sum(axis=1)
    return np.quantile(100*(1-boot[:,1:]/boot[:,:1]),[.025/18,1-.025/18],axis=0).T


def run(folder):
    past_loss = np.zeros(len(GRID))
    report = {}
    for season,games,rows,digest,_ in baseline_seasons(folder):
        selected = int(np.argmin(past_loss)) if past_loss.any() else 3
        losses,briers,marginals,weeks,calibration = [],[],[],[],[]
        for stamp,group in groupby(rows,key=lambda r:r["id"][:10]):
            slate = list(group)
            p = np.array([r["p"] for r in slate])
            mean,n = p.mean(axis=0),len(p)
            ref = distribution(n,mean,np.inf)
            joint = convolution(p)
            candidates = [distribution(n,mean,s) for s in GRID]
            laws = [ref,joint,distribution(n,mean,20.),candidates[selected]]
            assert all(abs(v.sum()-1)<1e-10 for v in laws)
            obs = np.bincount([r["y"] for r in slate],minlength=3)
            idx = tuple(obs[:2])
            losses.append([-np.log(v[idx]) for v in laws])
            briers.append([(v*v).sum()+1-2*v[idx] for v in laws])
            marginals.append([[-np.log(v.sum(axis=1)[idx[0]]),-np.log(v.sum(axis=0)[idx[1]])] for v in laws])
            calibration.append([(v.max(),int(np.argmax(v)==np.ravel_multi_index(idx,v.shape))) for v in laws])
            weeks.append(date.fromisoformat(stamp).isocalendar()[:2])
            past_loss -= np.log([v[idx] for v in candidates])
        loss = np.array(losses)
        intervals = bounds(loss,weeks)
        scores = []
        for j,name in enumerate(NAMES):
            c = np.array(calibration)[:,j]
            bins = np.minimum((10*c[:,0]).astype(int),9)
            scores.append(dict(model=name,mean_joint_loss=loss[:,j].mean(),brier=np.mean(briers,axis=0)[j],
                top_count_ece=sum(abs((c[bins==b,0]-c[bins==b,1]).sum()) for b in range(10))/len(c),
                home_draw_marginal_loss=np.mean(marginals,axis=0)[j].tolist()))
        contrasts = {}
        for j in range(1,4):
            delta = loss[:,0]-loss[:,j]
            hac = compare(delta,weeks) if np.any(delta) else dict(mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
            contrasts[NAMES[j]] = dict(gain_pct=100*(1-loss[:,j].sum()/loss[:,0].sum()),hac=hac,
                                      adjusted_four_week_interval=intervals[j-1].tolist())
        report[season] = dict(fixture_sha256=digest,eligible_fixtures=len(rows),scored_dates=len(loss),
            prior_selected_strength=str(GRID[selected]),scores=scores,contrasts=contrasts)
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
