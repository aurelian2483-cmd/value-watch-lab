"""Endpoint-specific earlier-date blends of the three inspected finish-order laws."""
import hashlib
import json
import sys
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar

from finish_order import ranks
from hong_kong import top_four
from pace_pressure import evaluate

NAMES=["inside_pressure","half_pool","earlier_fitted_pool"]


def fit(history):
    probs,exposures=map(np.concatenate,zip(*history))
    def cost(w):
        likelihood=probs[:,0]+w*(probs[:,1]-probs[:,0])
        return -exposures@np.log(likelihood)+2*w*w
    result=minimize_scalar(cost,bounds=(0.,1.),method="bounded")
    assert result.success
    return min([0.,result.x,1.],key=cost)


def replay(path,previous,freeze=None,export_fit=False,final_estimator=fit):
    fields=evaluate(path,previous,collect_fields=True)
    names = NAMES if freeze is None else [*NAMES[:2], "frozen_earlier_pool"]
    hist=[[],[]]
    weights=[0.,0.] if freeze is None else freeze["weights"]
    if freeze is not None:
        assert freeze["last_training_day"] < fields[0][0]
    losses,receipts,ids=[],[],[]
    bins=np.zeros((2,3,10,3))
    brier=np.zeros((2,3))
    for i,(day,group) in enumerate(groupby(fields,key=lambda f:f[0])):
        if freeze is None and i and i%20==0:
            weights=[fit(h) for h in hist]
            receipts.append(dict(day=day,earlier_races=len(ids),weights=weights))
        daily=np.zeros((2,3))
        for _,rid,logits,rank in group:
            ids.append(rid)
            w=np.exp(logits)
            base=[w/w.sum(),top_four(w)]
            alternative=(np.array(ranks(logits,0.))+np.array(ranks(logits,.5)))/2
            yvec=[rank==1,rank<=4]
            predicted=[]
            for k,y in enumerate(yvec):
                raw=np.stack([base[k],alternative[k]],axis=1)
                delta=raw[:,1]-raw[:,0]
                p=raw[:,:1]+np.outer(delta,[0.,.5,weights[k]])
                predicted.append(p)
                if k==0:
                    realised=p[y,:]
                    training=raw[y,:]
                    exposure=np.ones(1)
                else:
                    realised=np.where(y[:,None],p,1-p)
                    training=np.where(y[:,None],raw,1-raw)
                    exposure=np.full(len(rank),1/len(rank))
                daily[k]-=np.log(realised).mean(axis=0)
                hist[k].append((training,exposure))
                squared=(p-y[:,None])**2
                brier[k]+=squared.mean(axis=0) if k else squared.sum(axis=0)
                for j in range(3):
                    index=np.minimum((10*p[:,j]).astype(int),9)
                    bins[k,j]+=np.stack([np.bincount(index,weights=v,minlength=10) for v in (None,p[:,j],y)],axis=1)
            assert np.all(predicted[0]<=predicted[1]) and np.allclose(predicted[0].sum(axis=0),1)
            np.testing.assert_allclose(predicted[1].sum(axis=0),4,atol=1e-9,rtol=0)
        losses.append(daily)
    a=np.array(losses)
    assert len(a)==120 and len(set(ids))==len(ids)
    starts=np.random.default_rng(191219).integers(120,size=(20000,30))
    draws=(starts[:,:,None]+np.arange(4))%120
    freq=np.stack([np.bincount(row.ravel(),minlength=120) for row in draws])
    boot=(freq@a.reshape(120,-1)).reshape(-1,2,3)
    summed=a.sum(axis=0)
    out={}
    reference=json.loads(Path(__file__).with_name("pace_pressure_results.json").read_text())["earlier" if previous else "later"]["inside_rival_pressure"]["development"]
    for k,endpoint in enumerate(["win","top_four"]):
        metrics={}
        for j,name in enumerate(names):
            n,p,y=bins[k,j].T
            metrics[name]=dict(loss=summed[k,j]/len(ids),brier=brier[k,j]/len(ids),runner_ece=abs(p-y).sum()/n.sum())
        for label,val in metrics[names[0]].items():
            assert abs(val-reference[endpoint]["metrics"]["inside_rival_pressure"][label])<1e-12
        comparisons={}
        for i,j in [(0,1),(0,2),(1,2)]:
            gains=100*(1-boot[:,k,j]/boot[:,k,i])
            comparisons[names[j]+"_vs_"+names[i]]=dict(gain_pct=100*(1-summed[k,j]/summed[k,i]),
                interval=np.quantile(gains,[.025/12,1-.025/12]).tolist())
        out[endpoint]=dict(metrics=metrics,comparisons=comparisons)
    if export_fit:
        return dict(weights=[final_estimator(h) for h in hist], last_training_day=day, races=len(ids))
    return dict(races=len(ids),fixture_sha256=hashlib.sha256("\n".join(ids).encode()).hexdigest(),fits=receipts,endpoints=out)


if __name__=="__main__":
    print(json.dumps({k:replay(Path(sys.argv[1]),flag) for k,flag in [("earlier",True),("later",False)]},indent=2))
