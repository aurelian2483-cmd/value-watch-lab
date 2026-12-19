"""Finite posterior for football temperature and draw intercept with sampler checks."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from scipy.special import softmax
from head_to_head import baseline_seasons
from margin_law import paired
from opponent_strength import blocks,score_arrays
from paired_hac import holm

SIZE=41
TEMPERATURE=np.linspace(.4,1.6,SIZE)  # Inverse temperature.
DRAW=np.linspace(-.7,.7,SIZE)
SAMPLERS=["metropolis","gibbs","stepping_out"]
NAMES=["source_recent_form","exact_grid","grid_mode","half_exact"]
STARTS=[(4,4),(4,36),(36,4),(36,36)]


def slice_step(line,current,rng,width=6):
    level=line[current]-rng.exponential()
    lo=current-int(rng.integers(width))
    hi=lo+width-1
    while lo>0 and line[lo]>=level:
        lo-=width
    while hi<len(line)-1 and line[hi]>=level:
        hi+=width
    lo,hi=max(lo,0),min(hi,len(line)-1)
    while True:
        proposal=int(rng.integers(lo,hi+1))
        if line[proposal]>=level:
            return proposal
        if proposal<current:
            lo=proposal+1
        else:
            hi=proposal-1


def sampling(logmass,method,seed,draws=2048,burn=512):
    rng=np.random.default_rng(seed)
    table=np.zeros_like(logmass)
    chains=[]
    changed=0
    rows=np.cumsum(softmax(logmass,axis=1),axis=1)
    cols=np.cumsum(softmax(logmass,axis=0),axis=0)
    rows[:,-1]=1
    cols[-1]=1
    for x,y in STARTS:
        chain=[]
        for step in range(draws+burn):
            old=(x,y)
            if method=="metropolis":
                dx,dy=rng.integers(-5,6,size=2)
                a,b=x+dx,y+dy
                if 0<=a<SIZE and 0<=b<SIZE and np.log(rng.random())<logmass[a,b]-logmass[x,y]:
                    x,y=a,b
            elif method=="gibbs":
                x=np.searchsorted(cols[:,y],rng.random())
                y=np.searchsorted(rows[x],rng.random())
            elif method=="stepping_out":
                x=slice_step(logmass[:,y],x,rng)
                y=slice_step(logmass[x],y,rng)
            else:
                raise ValueError(method)
            if step>=burn:
                table[x,y]+=1
                chain.append([TEMPERATURE[x],DRAW[y]])
                changed+=int(old!=(x,y))
        chains.append(chain)
    split=np.array(chains).reshape(8,draws//2,2)
    n=split.shape[1]
    within=split.var(axis=1,ddof=1).mean(axis=0)
    between=n*split.mean(axis=1).var(axis=0,ddof=1)
    rhat=np.sqrt((n-1)/n+between/(within*n))
    return table/table.sum(),dict(seed=seed,draws_per_chain=draws,burn_per_chain=burn,changed_fraction=changed/table.sum(),
        split_rhat=rhat.tolist(),means=np.mean(chains,axis=(0,1)).tolist())


def run(folder):
    logmass=-.5*(((TEMPERATURE[:,None]-1)/.22)**2+(DRAW/.25)**2)
    report={}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        base=np.array([r["p"] for r in rows])
        y=np.array([r["y"] for r in rows])
        weeks=[date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        exact=softmax(logmass)
        weights=[exact]
        mode=np.zeros_like(exact)
        mode.flat[np.argmax(logmass)]=1
        weights.append(mode)
        diagnostics={}
        for i,name in enumerate(SAMPLERS):
            wt,diagnostics[name]=sampling(logmass,name,191200+10*int(season[:4])+i)
            weights.append(wt)
        averaged=np.zeros((len(weights),len(y),3))
        increments=np.empty_like(logmass)
        for i,inverse in enumerate(TEMPERATURE):
            logits=inverse*np.log(base)
            logits=np.broadcast_to(logits,(SIZE,*logits.shape)).copy()
            logits[:,:,1]+=DRAW[:,None]
            p=softmax(logits,axis=2)
            averaged+=np.einsum("md,dfk->mfk",np.array(weights)[:,i,:],p)
            increments[i]=np.log(p[:,np.arange(len(y)),y]).sum(axis=1)
        assert np.allclose(averaged.sum(axis=2),1) and np.all(averaged>0)
        estimates=np.stack([base,averaged[0],averaged[1],.5*(base+averaged[0])],axis=1)
        metrics=score_arrays(estimates,y,weeks,NAMES,18)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss=-np.log(estimates[np.arange(len(y)),:,y])
        contrasts={NAMES[i]+"_vs_source_recent_form":dict(hac=paired(loss[:,0]-loss[:,i],weeks),
            intervals_pct=blocks(estimates[:,[0,i]],y,weeks,18)) for i in (1,2,3)}
        for j,name in enumerate(SAMPLERS):
            p=averaged[2+j]
            diagnostics[name].update(max_probability_error=float(abs(p-averaged[0]).max()),
                realised_mean_log_loss=-np.log(p[np.arange(len(y)),y]).mean())
        report[season]=dict(fixture_sha256=digest,metrics=metrics,contrasts=contrasts,samplers=diagnostics,
            exact_parameter_means=[exact.sum(axis=1)@TEMPERATURE,exact.sum(axis=0)@DRAW])
        logmass+=increments
        logmass-=logmass.max()
    holm([c["hac"] for v in report.values() for c in v["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
