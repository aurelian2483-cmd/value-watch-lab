"""Numerical error in delayed finish-time win and top-four integrals."""
import json
import sys
from pathlib import Path
import numpy as np
from scipy.linalg import eigh_tridiagonal
from finish_order import ranks
from pace_pressure import evaluate


def panels(n,method):
    if method=="golub_welsch":
        k=np.arange(1,n,dtype=float)
        x,v=eigh_tridiagonal(np.zeros(n),k/np.sqrt(4*k*k-1))
        w=2*v[0]**2
    else:
        x,w=np.polynomial.legendre.leggauss(n)
    return (((x[None,:]+1+2*np.arange(8)[:,None])/8-1).ravel(),np.tile(w/8,8))


def run(path):
    out={}
    rules={name:panels(n,method) for name,n,method in [
        ("reference",64,"legendre"),("original",32,"legendre"),
        ("gw32",32,"golub_welsch"),("gw16",16,"golub_welsch")]}
    for window,previous in [("earlier",True),("later",False)]:
        fields=evaluate(path,previous,collect_fields=True)
        report={}
        for name,rule in rules.items():
            if name!="reference":
                report[name]=dict(completed=0,rejected=0,max_probability_error=[0.,0.],
                    max_race_log_loss_difference=[0.,0.],sum_log_loss=[0.,0.])
        reference_loss=np.zeros(2)
        def losses(p,rank):
            win,place=p
            return np.array([-np.log(win[rank==1]).item(),-np.log(np.where(rank<=4,place,1-place)).mean()])
        for _,_,logits,rank in fields:
            ref=np.array(ranks(logits,.5,*rules["reference"]))
            rl=losses(ref,rank)
            reference_loss+=rl
            for name,r in report.items():
                try:
                    p=np.array(ranks(logits,.5,*rules[name]))
                except AssertionError:
                    r["rejected"]+=1
                    continue
                loss=losses(p,rank)
                r["completed"]+=1
                r["sum_log_loss"]=(np.array(r["sum_log_loss"])+loss).tolist()
                for key,values in [("max_probability_error",abs(p-ref).max(axis=1)),
                                   ("max_race_log_loss_difference",abs(loss-rl))]:
                    r[key]=np.maximum(r[key],values).tolist()
        out[window]=dict(races=len(fields),reference_loss=(reference_loss/len(fields)).tolist(),
                         endpoints=["win","top_four"],rules=report)
    return out


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
