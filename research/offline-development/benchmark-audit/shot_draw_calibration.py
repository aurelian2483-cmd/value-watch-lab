"""Freeze draw recalibration from earlier walk-forward shot forecasts."""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.special import expit,logit
from scipy.optimize import minimize
from opponent_shot_form import BLOB,HERE,PIN,blocks,compare,holm,run as replay,score_arrays

NAMES=["source","total_shots","draw_intercept","draw_evenness"]
FAMILY=25


def design(p):
    return np.column_stack([np.ones(len(p)),np.abs(np.log(p[:,0]/p[:,2]))])


def train(history,columns):
    old,y=map(np.concatenate,zip(*history))
    x=design(old)[:,:columns]
    center=np.mean(x,axis=0)
    scale=np.std(x,axis=0)
    center[0],scale[0]=0.,1.
    x=(x-center)/scale
    offset=logit(old[:,1])
    def objective(b):
        z=offset+x@b
        return np.mean(np.logaddexp(0,z)-y*z)+.025*(b@b),x.T@(expit(z)-y)/len(y)+.05*b
    fit=minimize(objective,np.zeros(columns),jac=True,method="BFGS",options={"gtol":1e-9})
    assert np.max(abs(fit.jac))<1e-8
    return fit.x,center,scale


def run(folder,core):
    history,report=[],{}
    def observe(s,digest,original,y,weeks):
        source,shot=original[:,0],original[:,2]
        outputs=[source,shot]
        fits={}
        for columns in (1,2):
            if not history:
                outputs.append(shot)
                continue
            b,c,scale=train(history,columns)
            draw=expit(logit(shot[:,1])+((design(shot)[:,:columns]-c)/scale)@b)
            home=shot[:,0]/(1-shot[:,1])
            outputs.append(np.column_stack([(1-draw)*home,draw,(1-draw)*(1-home)]))
            fits[NAMES[columns+1]]=dict(beta=b.tolist(),center=c.tolist(),scale=scale.tolist())
        p=np.stack(outputs,axis=1)
        assert np.allclose(p.sum(axis=2),1) and np.all(p>0)
        metrics=score_arrays(p,y,weeks,NAMES,FAMILY)
        contrasts={}
        if history:
            loss=-np.log(p[np.arange(len(y)),:,y])
            for i,j in [(2,0),(3,0),(2,1),(3,1),(3,2)]:
                contrasts[NAMES[i]+" versus "+NAMES[j]]=dict(
                    gain_pct=100*(1-metrics[i]["loss"]/metrics[j]["loss"]),
                    intervals_pct=blocks(p[:,[j,i]],y,weeks,FAMILY),hac=compare(loss[:,j]-loss[:,i],weeks))
        report[s]=dict(n=len(y),fixture_sha256=digest,training=sum(len(v[1]) for v in history),fits=fits,
                       metrics=metrics,contrasts=contrasts)
        history.append((shot,y==1))
    opponent=replay(folder,core,observe=observe)
    tests=[c["hac"] for r in report.values() for c in r["contrasts"].values()]
    older=json.loads((HERE/"search_20261226.json").read_text())
    for data,tag in [(json.loads((HERE/"shot_window_results.json").read_text()),"weekly_hac"),
                     (json.loads((HERE/"fitted_shot_results.json").read_text()),"hac"),(opponent,"hac")]:
        older.extend(c[tag] for r in data.values() for c in r["contrasts"].values())
    assert len(older)==1785 and len(tests)==FAMILY
    holm(tests)
    all_tests=older+[dict(t) for t in tests]
    holm(all_tests)
    for t,z in zip(tests,all_tests[len(older):]):
        t["recoverable_family_holm_p"]=z["holm_p"]
    return report


if __name__=="__main__":
    source=subprocess.check_output(["git","-C",HERE,"show",PIN+":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()==BLOB
    with tempfile.TemporaryDirectory() as tmp:
        core=Path(tmp)/"source.cjs"
        core.write_bytes(source)
        print(json.dumps(run(Path(sys.argv[1]),core),indent=2,allow_nan=False))
