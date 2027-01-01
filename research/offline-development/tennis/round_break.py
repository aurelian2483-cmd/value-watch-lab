"""First-break risk in Wimbledon rounds 1–2 versus rounds 3–7."""
import csv
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np
from scipy.stats import chi2
from deuce_returns import files
from first_break import cohort,law

ROUND=["R128","R64","R32","R16","QF","SF","F"]
HERE=Path(__file__).resolve().parent


def name(s):
    key=re.sub("[^a-z]","",unicodedata.normalize("NFKD",s.casefold()))
    return {"stanislaswawrinka":"stanwawrinka","samuelgroth":"samgroth"}.get(key,key)


def groups(folder,year,ids):
    path=folder/f"atp_matches_{year}.csv"
    assert hashlib.sha256(path.read_bytes()).hexdigest()==json.loads((HERE/"round_pins.json").read_text())[path.name]
    with path.open(encoding="utf-8-sig",newline="") as stream:
        draw={frozenset([name(r["winner_name"]),name(r["loser_name"])]):ROUND.index(r["round"])+1
              for r in csv.DictReader(stream) if r["tourney_name"]=="Wimbledon"}
    assert len(draw)==127
    rounds={}
    for r in files(folder,f"{year}-wimbledon-matches.csv"):
        if r["match_id"] not in ids:
            continue
        k=draw[frozenset([name(r["player1"]),name(r["player2"])])]
        assert not r["round"] or r["round"]==f"round_{k}"
        assert int(r["match_num"][1])==k
        rounds[r["match_id"]]=k
    return np.array([rounds[m]>2 for m in ids],dtype=int)


def counts(y,g):
    return np.array([np.bincount(y[g==k],minlength=5) for k in (0,1)])


def run(folder):
    hist=np.zeros((2,5))
    out={}
    total_u=total_v=0.
    previous=json.loads((HERE/"first_break_results.json").read_text())
    for year in range(2011,2015):
        ids,y=cohort(folder,year,include_ids=True)
        assert hashlib.sha256("\n".join(ids).encode()).hexdigest()==previous[str(year)]["fixture_sha256"]
        g=groups(folder,year,ids)
        n=counts(y,g)
        risk=np.cumsum(n[:,::-1],axis=1)[:,::-1][:,:4]
        at=risk.sum(axis=0)
        d=n[:,:4].sum(axis=0)
        u=float(np.sum(n[1,:4]-risk[1]*d/at))
        v=float(np.sum(risk[0]*risk[1]*d*(at-d)/(at**2*(at-1))))
        total_u+=u
        total_v+=v
        r=dict(counts=n.tolist(),risk=risk.tolist(),observed_minus_expected_later=u,
               hypergeometric_variance=v)
        if hist.sum():
            oldrisk=np.cumsum(hist[:,::-1],axis=1)[:,::-1][:,:4]
            common=(hist[:,:4].sum()+1)/(oldrisk.sum()+2)
            by_game=(hist[:,:4].sum(axis=0)+10*common)/(oldrisk.sum(axis=0)+10)
            by_round=(hist[:,:4]+20*by_game)/(oldrisk+20)
            p=np.stack([np.tile(law(by_game),(len(y),1)),np.array([law(by_round[k]) for k in g])],axis=1)
            loss=-np.log(p[np.arange(len(y)),:,y])
            assert abs(loss[:,0].mean()-previous[str(year)]["metrics"][1]["loss"])<1e-12
            totals=loss.sum(axis=0)
            boot=np.random.default_rng(27101+year).integers(len(y),size=(20000,len(y)))
            sums=loss[boot].sum(axis=1)
            errors=p-np.eye(5)[y,None,:]
            r.update(gain_pct=100*(1-totals[1]/totals[0]),interval=np.quantile(100*(1-sums[:,1]/sums[:,0]),[.025/12,1-.025/12]).tolist(),
                     loss=loss.mean(axis=0).tolist(),brier=(errors**2).sum(axis=2).mean(axis=0).tolist(),
                     class_bias=errors.mean(axis=0).tolist())
        out[year]=r
        hist+=n
    stat=total_u**2/total_v
    return dict(editions=out,edition_stratified_logrank=dict(statistic=stat,df=1,p=chi2.sf(stat,1),observed_minus_expected_later=total_u))


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
