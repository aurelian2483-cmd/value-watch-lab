"""First service break in the opening four games of inspected Wimbledon matches."""
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from deuce_returns import files, parse


def cohort(folder,year,include_ids=False):
    prefix=f"{year}-wimbledon-"
    ids=sorted(r["match_id"] for r in files(folder,prefix+"matches.csv")
               if r["match_id"].split("-")[-1].startswith("1"))
    assert len(set(ids))==len(ids)
    games=defaultdict(list)
    for r in files(folder,prefix+"points.csv"):
        if r["match_id"] in ids and r["SetNo"]=="1" and r["GameNo"] in {"1","2","3","4"} and r["PointNumber"]!="0":
            games[r["match_id"],int(r["GameNo"])].append(r)
    included,labels,excluded=[],[],Counter()
    for match in ids:
        first=None
        previous=0
        event=4
        for n in range(4):
            points=games[match,n+1]
            if not points:
                excluded["missing_game"]+=1
                break
            reason,_=parse(points)
            if reason not in ("no_deuce","observed_deuce"):
                excluded[reason]+=1
                break
            if int(points[0]["PointNumber"])!=previous+1:
                excluded["incomplete_sequence"]+=1
                break
            previous=int(points[-1]["PointNumber"])
            server=int(points[0]["PointServer"])
            if first is None:
                first=server
            if server!=(3-first if n%2 else first):
                excluded["server_rotation"]+=1
                break
            if event==4 and int(points[-1]["GameWinner"])!=server:
                event=n
        else:
            included.append(match)
            labels.append(event)
    assert len(ids)==len(labels)+sum(excluded.values())
    if include_ids:
        return included,np.array(labels)
    return np.array(labels),dict(listed=len(ids),eligible=len(labels),excluded=excluded,
                    fixture_sha256=hashlib.sha256("\n".join(included).encode()).hexdigest())


def describe(counts):
    risk=np.cumsum(counts[::-1])[::-1][:4]
    events=counts[:4]
    assert np.all(risk>events)
    h=events/risk
    survival=np.cumprod(1-h)
    prev=np.r_[1.,survival[:-1]]
    incidence=prev*h
    cif=np.cumsum(np.stack([incidence*[1,0,1,0],incidence*[0,1,0,1]]),axis=1)
    assert np.allclose(cif.sum(axis=0)+survival,1)
    assert np.allclose(incidence,events/counts.sum())
    variance=survival**2*np.cumsum(events/(risk*(risk-events)))
    return dict(risk=risk.tolist(),events=events.tolist(),kaplan_meier=survival.tolist(),
                nelson_aalen=np.cumsum(h).tolist(),greenwood_se=np.sqrt(variance).tolist(),
                restricted_mean_games=float(prev.sum()),cumulative_incidence=cif.tolist())


def law(hazard):
    survival=np.cumprod(1-hazard)
    p=np.r_[np.r_[1.,survival[:-1]]*hazard,survival[-1]]
    assert np.all(p>0) and np.isclose(p.sum(),1)
    return p


def replay(folder):
    past=np.zeros(5)
    report={}
    for year in range(2011,2015):
        labels,r=cohort(folder,year)
        counts=np.bincount(labels,minlength=5)
        r["observed"]=describe(counts)
        if past.sum():
            at_risk=np.cumsum(past[::-1])[::-1][:4]
            pooled=(past[:4].sum()+1)/(at_risk.sum()+2)
            # Ten pseudo-exposures per position shrink the empirical hazard toward the constant law.
            probs=np.stack([law(np.full(4,pooled)),law((past[:4]+10*pooled)/(at_risk+10))])
            loss=-np.log(probs[:,labels]).T
            totals=loss.sum(axis=0)
            boot=np.random.default_rng(3112+year).integers(len(labels),size=(20000,len(labels)))
            sums=loss[boot].sum(axis=1)
            freq=counts/counts.sum()
            r.update(training_matches=int(past.sum()),gain_pct=100*(1-totals[1]/totals[0]),
                     adjusted_interval=np.quantile(100*(1-sums[:,1]/sums[:,0]),[.025/3,1-.025/3]).tolist(),
                     metrics=[dict(probability=p.tolist(),loss=float(l.mean()),brier=1+p@p-2*p@freq,
                                   class_bias=(p-freq).tolist()) for p,l in zip(probs,loss.T)])
        report[year]=r
        past+=counts
    return report


if __name__=="__main__":
    print(json.dumps(replay(Path(sys.argv[1])),indent=2,allow_nan=False))
