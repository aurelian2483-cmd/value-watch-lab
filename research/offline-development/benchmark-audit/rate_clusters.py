"""Season-frozen clusters of benchmark goal rates with local calibration and drift checks."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from head_to_head import baseline_seasons
from margin_law import paired
from opponent_strength import blocks,score_arrays
from paired_hac import holm

NAMES = ["source_recent_form","global_tilt","cluster_tilt","half_cluster","strength_axis","first_pc"]
PAIRS = [(0,1),(0,2),(0,3),(1,2),(0,4),(0,5),(4,5),(2,5)]


def distances(x,centers):
    return np.square(x[:,None,:]-centers).sum(axis=2)


def cluster(x):
    centers = [x[np.argmin(np.square(x).sum(axis=1))]]
    for _ in range(3):
        centers.append(x[np.argmax(distances(x,centers).min(axis=1))])
    for step in range(200):
        idx = np.argmin(distances(x,centers),axis=1)
        updated = np.array([x[idx==i].mean(axis=0) for i in range(4)])
        assert np.isfinite(updated).all()
        if np.max(abs(updated-centers))<1e-12:
            return updated,idx,step+1
        centers = updated
    raise ArithmeticError("K-means did not converge")


def tilt(p,y):
    return (10+np.bincount(y,minlength=3))/(10+p.sum(axis=0))


def run(folder):
    xs,ps,ys,report = [],[],[],{}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        rates = np.array([r["rates"] for r in rows])
        x = np.column_stack([np.log(rates[:,0]/rates[:,1]),np.log(rates.sum(axis=1))])
        base,y = np.array([r["p"] for r in rows]),np.array([r["y"] for r in rows])
        global_p,local_p = base.copy(),base.copy()
        axis_probs = [base.copy(),base.copy()]
        audit = {}
        if xs:
            prev,prior_p,prior_y = np.vstack(xs),np.vstack(ps),np.concatenate(ys)
            mean,scale = prev.mean(axis=0),prev.std(axis=0)
            centers,idx,iterations = cluster((prev-mean)/scale)
            dest = np.argmin(distances((x-mean)/scale,centers),axis=1)
            factors = np.array([tilt(prior_p[idx==i],prior_y[idx==i]) for i in range(4)])
            global_p *= tilt(prior_p,prior_y)
            local_p *= factors[dest]
            for p in (global_p,local_p):
                p /= p.sum(axis=1,keepdims=True)
            old,new = np.bincount(idx,minlength=4),np.bincount(dest,minlength=4)
            old_share,new_share = (old+.5)/(len(prev)+2),(new+.5)/(len(x)+2)
            audit = dict(previous=old.tolist(),current=new.tolist(),psi=float((new_share-old_share)@np.log(new_share/old_share)),
                center=centers.tolist(),mean=mean.tolist(),scale=scale.tolist(),iterations=iterations,tilts=factors.tolist())
            standardized = (prev-mean)/scale
            cov = standardized.T@standardized/len(prev)
            eig,vec = np.linalg.eigh(cov)
            audit["leading_eigenvalue_fraction"] = eig[-1]/eig.sum()
            # Fix sign for reproducibility; distances alone are sign invariant.
            pc = vec[:,-1]
            if pc[0]<0:
                pc = -pc
            audit["principal_axis"] = pc.tolist()
            for out,axis in zip(axis_probs,[np.array([1.,0.]),pc]):
                train = (standardized@axis)[:,None]
                projected = (((x-mean)/scale)@axis)[:,None]
                c,groups,_ = cluster(train)
                allocation = np.argmin(distances(projected,c),axis=1)
                factors = [tilt(prior_p[groups==i],prior_y[groups==i]) for i in range(4)]
                out *= np.asarray(factors)[allocation]
                out /= out.sum(axis=1,keepdims=True)
        p = np.stack([base,global_p,local_p,(base+local_p)/2,*axis_probs],axis=1)
        weeks = [date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        metrics = score_arrays(p,y,weeks,NAMES,48)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for i,j in PAIRS:
            contrasts[NAMES[j]+"_vs_"+NAMES[i]] = dict(gain_pct=100*(1-loss[:,j].sum()/loss[:,i].sum()),
                intervals_pct=blocks(p[:,[i,j]],y,weeks,48),hac=paired(loss[:,i]-loss[:,j],weeks))
        report[season] = dict(paired=len(y),source=len(games),fixture_sha256=digest,metrics=metrics,contrasts=contrasts,cluster_audit=audit)
        xs.append(x)
        ps.append(base)
        ys.append(y)
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
