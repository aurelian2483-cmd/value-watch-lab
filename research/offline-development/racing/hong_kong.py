"""Non-operational Hong Kong historical research. Input: gdaley/hkracing v2 zip."""
import csv
import hashlib
import io
import itertools
import json
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile

import numpy as np

@lru_cache(None)
def orders(n,k):
    return np.asarray(list(itertools.permutations(range(n),k)),dtype=np.int16).T

def top_four(weights):
    """Sum probabilities that a runner is drawn at rank 1, 2, 3 or 4 without replacement."""
    n=len(weights)
    total=weights.sum()
    inclusion=weights/total
    for k in (2,3,4):
        seq=orders(n,k)
        remaining=np.full(seq.shape[1],total)
        probability=np.ones(seq.shape[1])
        for column in seq:
            probability*=weights[column]/remaining
            remaining-=weights[column]
        inclusion+=np.bincount(seq[-1],weights=probability,minlength=n)
    assert abs(inclusion.sum()-4)<1e-10 and np.all((inclusion>0)&(inclusion<1))
    return inclusion

def load(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest()=="c7cf1924ea2a3708b1186213bd5b55a6ed71c0493cca05a6689fa0da66d63f84"
    counts=Counter()
    with ZipFile(path) as z:
        races=list(csv.DictReader(io.TextIOWrapper(z.open("races.csv"))))
        runners=defaultdict(list)
        for r in csv.DictReader(io.TextIOWrapper(z.open("runs.csv"))):
            runners[r["race_id"]].append(r)
            counts["source_runner_rows"]+=1
    ids={r["race_id"] for r in races}
    assert len(ids)==len(races) and set(runners)<=ids
    eligible=[]
    for r in races:
        rs=runners[r["race_id"]]
        n=len(rs)
        counts["source_races"]+=1
        if not 5<=n<=16: reason="unsupported_field_size"
        elif len({a["horse_id"] for a in rs})!=n or any(not a["horse_id"] for a in rs): reason="identity"
        elif not all(a["result"].isdigit() for a in rs) or sorted(int(a["result"]) for a in rs)!=list(range(1,n+1)): reason="incomplete_or_tied_rank"
        elif any(float(a["won"])!=int(a["result"]=="1") for a in rs) or r["win_combination2"].strip() not in ("","0","0.0"): reason="ambiguous_winner"
        elif any(not a["draw"].isdigit() or int(a["draw"])<1 for a in rs) or len({int(a["draw"]) for a in rs})!=n: reason="invalid_draw"
        elif not all(r[k].strip() for k in ("venue","config","surface","distance","going")): reason="missing_race_context"
        else:
            counts["accepted"]+=1
            eligible.append((r["date"],r["race_id"],r,rs))
            continue
        counts[reason]+=1
    return sorted(eligible,key=lambda row:(row[0],row[1])),counts

def smooth(history,key,prior,nprior):
    total,count=history.get(key,(0,0))
    return (total+nprior*prior)/(count+nprior)

def run(path, observe=None, observe_strengths=None, through=None, observe_models=None):
    races,coverage=load(path)
    if through is not None:
        races = [r for r in races if r[0]<=through]
    days=sorted({r[0] for r in races})
    start=days[-120]
    history=defaultdict(lambda:np.zeros(2))
    daily=[]
    bins=np.zeros((4,2,10,3))
    totals=np.zeros((4,2))
    samples=Counter()
    for day,group in groupby(races,key=lambda r:r[0]):
        changes=defaultdict(lambda:np.zeros(2))
        losses=[]
        for _,_,race,rs in group:
            n=len(rs)
            draw_order={val:j for j,val in enumerate(sorted(int(a["draw"]) for a in rs))}
            strengths=[]
            ranks=[]
            for a in rs:
                horse=a["horse_id"]
                ground=(horse,race["surface"],race["going"])
                draw=(race["venue"],race["config"],race["distance"],3*draw_order[int(a["draw"])]//n)
                form=smooth(history,horse,.5,5)
                local=smooth(history,ground,form,5)
                stall=smooth(history,draw,.5,30)
                strengths.append([0,3*(form-.5),3*(local-.5),3*(local+stall-1)])
                rank=int(a["result"])
                ranks.append(rank)
                percentile=(n-rank)/(n-1)
                for key in [horse,ground,draw]:
                    changes[key]+=[percentile,1]
            if day<start:
                continue
            ranks=np.array(ranks)
            row=[]
            for m,logits in enumerate(np.array(strengths).T):
                weights=np.exp(logits)
                win=weights/weights.sum()
                four=top_four(weights)
                y=(ranks<=4).astype(float)
                row.append([-np.log(win[ranks==1][0]),-np.mean(np.where(y,np.log(four),np.log1p(-four)))])
                totals[m]+=[np.square(win-(ranks==1)).sum(),np.square(four-y).mean()]
                for endpoint,(p,target) in enumerate([(win,ranks==1),(four,y)]):
                    for j in range(10):
                        mask=(np.minimum((10*p).astype(int),9)==j)
                        bins[m,endpoint,j]+=[mask.sum(),p[mask].sum(),target[mask].sum()]
            if observe_models is not None:
                observe_models(day,race,np.asarray(strengths).T)
            if observe_strengths is not None:
                observe_strengths(day,race,np.asarray(strengths)[:,3],ranks,row[3])
            if observe is not None:
                observe(day,race,n,row)
            losses.append(row)
            samples["scored_runners"]+=n
        for key,inc in changes.items():
            history[key]+=inc
        if losses:
            daily.append(np.sum(losses,axis=0))
            samples["scored_races"]+=len(losses)
    assert len(daily)==120
    totals/=samples["scored_races"]
    blocks=np.array(daily)
    overall=blocks.sum(axis=0)
    rng=np.random.default_rng(20261128)
    # A paired four-consecutive-meeting-date circular bootstrap.
    starts=rng.integers(120,size=(20000,30))
    indices=((starts[:,:,None]+np.arange(4))%120).reshape(len(starts),120)
    # Daily multiplicities keep memory bounded when resampling the two endpoints.
    drawcounts=np.stack([np.bincount(row,minlength=120) for row in indices])
    bootstrap=(drawcounts@blocks.reshape(120,-1)).reshape(-1,4,2)
    models=["uniform","prior_horse_form","going_form","going_form_plus_draw"]
    result={}
    for m,name in enumerate(models):
        result[name]={}
        for k,target in enumerate(["win","top_four"]):
            b=bins[m,k]
            ref=1 if m>=2 else 0
            gains=100*(1-bootstrap[:,m,k]/bootstrap[:,ref,k])
            result[name][target]=dict(loss=overall[m,k]/samples["scored_races"],brier=totals[m,k],
                runner_ece=np.abs(b[:,1]-b[:,2]).sum()/b[:,0].sum(),reference=models[ref],
                relative_gain_pct=100*(1-overall[m,k]/overall[ref,k]),
                adjusted_paired_interval_pct=np.quantile(gains,[.025/8,1-.025/8]).tolist())
    draw_increment={}
    for k,target in enumerate(["win","top_four"]):
        gains=100*(1-bootstrap[:,3,k]/bootstrap[:,2,k])
        draw_increment[target]=dict(relative_gain_pct=100*(1-overall[3,k]/overall[2,k]),
            adjusted_paired_interval_pct=np.quantile(gains,[.025/8,1-.025/8]).tolist())
    return dict(coverage=coverage,sample=samples,draw_increment_over_going=draw_increment,warmup_dates=len(days)-120,
        shifted_development_start=start,shifted_development_end=days[-1],models=result)
if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
