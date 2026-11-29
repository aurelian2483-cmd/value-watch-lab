"""Fit four recalibrators before the first fixture of each development season."""
import hashlib
import json
import sys
import tempfile
import subprocess
from pathlib import Path
from datetime import date

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

from opponent_strength import HERE, PIN, BLOB, load_season, evaluate, blocks, score_arrays

METHODS = ["source_recent_form", "temperature", "class_bias", "vector_scaling", "dirichlet_calibration"]

def calibrated(train, labels, test, method):
    """Shrink to identity with penalty 10/2 times squared parameter displacement."""
    n,k = train.shape
    def features(x):
        logp = np.log(x)
        eye = np.eye(k)
        if method == "temperature":
            return logp[:,:,None]
        bias = np.broadcast_to(eye,(len(x),k,k))
        if method == "class_bias":
            return bias
        if method == "vector_scaling":
            slope = bias*logp[:,:,None]
        elif method == "dirichlet_calibration":
            slope = (bias[:,:,:,None]*logp[:,None,None,:]).reshape(len(x),k,k*k)
        else:
            raise ValueError(method)
        return np.concatenate((slope,bias),axis=2)
    x = features(train)
    target = np.eye(k)[labels]
    def objective(v):
        logits = np.log(train) + x @ v
        log_dist = logits - logsumexp(logits,axis=1,keepdims=True)
        loss = -log_dist[np.arange(n), labels].sum() + 5 * (v @ v)
        gradient = np.einsum("ij,ijl->l", np.exp(log_dist)-target, x) + 10*v
        return loss, gradient
    bounds = [(-.9,3)] if method == "temperature" else None
    result = minimize(objective, np.zeros(x.shape[2]), jac=True, method="L-BFGS-B",
                      bounds=bounds, options={"ftol":1e-13,"gtol":1e-7,"maxls":80})
    if not result.success:
        raise ValueError(result.message)
    logits = np.log(test) + features(test) @ result.x
    return np.exp(logits-logsumexp(logits,axis=1,keepdims=True))

def run(folder):
    prior, outcomes, report = [], [], {}
    script = subprocess.check_output(["git","-C",HERE,"show",PIN+":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob "+str(len(script)).encode()+b"\0"+script).hexdigest() == BLOB
    with tempfile.TemporaryDirectory() as tmp:
        core = Path(tmp)/"source.cjs"
        core.write_bytes(script)
        for year in range(2020,2026):
            season = f"{year}-{str(year+1)[2:]}"
            rows = evaluate(load_season(folder,season), core)
            current = np.array([r["p"] for r in rows])
            if prior:
                predictions = [current] + [calibrated(np.concatenate(prior),np.concatenate(outcomes),current,m)
                                           for m in METHODS[1:]]
                p = np.stack(predictions,axis=1)
                assert (p>0).all() and np.allclose(p.sum(axis=2),1)
                y = np.array([r["y"] for r in rows])
                weeks = [date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
                report[season] = dict(prior_n=sum(map(len,prior)),
                    metrics=score_arrays(p,y,weeks,METHODS,20),
                    blocks_pct={m:blocks(p[:,[0,i]],y,weeks,20) for i,m in enumerate(METHODS) if i})
            prior.append(current)
            outcomes.append(np.array([r["y"] for r in rows]))
    return report

if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
