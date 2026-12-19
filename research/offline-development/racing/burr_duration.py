"""Burr XII winning times estimated from earlier comparable course conditions."""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.special import betainc,betaln,expit
from winning_duration import run,score

LEVELS=np.array([.10,.20,.25,.50,.75,.80,.90])
SHAPES=(.25,1.,4.,16.)


def fit(sample,shapes):
    obs=np.log(np.quantile(sample,LEVELS))
    if obs[4]<=obs[2]:
        raise ArithmeticError("zero historical interquartile range")
    candidates=[]
    for k in shapes:
        t=np.log(np.expm1(-np.log1p(-LEVELS)/k))
        c=(t[4]-t[2])/(obs[4]-obs[2])
        logscale=obs[3]-t[3]/c
        if c*k<=1:
            continue
        error=np.sum((logscale+t/c-obs)**2)
        candidates.append((error,c,k,np.exp(logscale)))
    if not candidates:
        raise ArithmeticError("no finite-mean candidate")
    _,c,k,scale=min(candidates)
    return c,k,scale


def scoring(y,c,k,scale):
    log_ratio=c*np.log(y/scale)
    f=-np.expm1(-k*np.logaddexp(0,log_ratio))
    def mean(shape):
        return scale*shape*np.exp(betaln(1+1/c,shape-1/c))
    partial=mean(k)*betainc(1+1/c,k-1/c,expit(log_ratio))
    crps=y*(2*f-1)-2*partial+mean(2*k)
    median=scale*np.expm1(np.log(2)/k)**(1/c)
    assert crps>=0
    return crps,float(.1<=f<=.9),abs(y-median)


def replay(path):
    report={}
    for name,shapes in [("fixed", (1.,)),("selected", SHAPES)]:
        report[name]={}
        for control,i in [("empirical",0),("lognormal",1)]:
            chosen=[]
            def compare(sample,y):
                old=score(sample,y)
                c,k,scale=fit(sample,shapes)
                chosen.append(k)
                crps,covered,error=scoring(y,c,k,scale)
                return [old[i],crps,old[2+i],covered,old[4+i],error]
            records=run(path,compare,(control,"burr"),8)
            offset=0
            for row in records:
                row["shape_counts"]=dict(Counter(chosen[offset:offset+row["n"]]))
                offset+=row["n"]
            assert offset==len(chosen)
            report[name][control]=records
    return report


if __name__=="__main__":
    print(json.dumps(replay(Path(sys.argv[1])),indent=2))
