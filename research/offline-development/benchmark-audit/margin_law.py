"""Fit margin shape on earlier seasons with two proper scoring rules."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import softmax
from head_to_head import baseline_seasons
from goal_dispersion import marginal
from opponent_strength import blocks,score_arrays
from paired_hac import compare,holm

MARGIN = np.arange(-11,12)
FEATURES = np.column_stack([MARGIN==0,abs(MARGIN)])
NAMES = ["source_recent_form","margin_log_fit","margin_crps_fit","half_crps"]
PAIRS = [(0,1),(0,2),(0,3),(1,2)]


def crps(p,y):
    return np.square(p.cumsum(axis=1)[:,:-1]-(MARGIN[:-1]>=y[:,None])).sum(axis=1)


def fit(p,y,rule):
    log_mass = np.log(p)
    target = MARGIN[:-1]>=y[:,None]
    def objective(theta):
        q = softmax(log_mass+FEATURES@theta,axis=1)
        mean = q@FEATURES
        if rule=="log":
            loss = -np.log(q[np.arange(len(q)),y+11]).sum()
            gradient = (mean-FEATURES[y+11]).sum(axis=0)
        else:
            error = q.cumsum(axis=1)[:,:-1]-target
            grad_q = q[:,:,None]*(FEATURES[None,:,:]-mean[:,None,:])
            loss = np.square(error).sum()
            gradient = 2*np.einsum("ij,ijk->k",error,grad_q.cumsum(axis=1)[:,:-1])
        return loss+12.5*(theta@theta), gradient+25*theta
    opt = minimize(objective,np.zeros(2),jac=True,method="L-BFGS-B",bounds=[(-1,1),(-.5,.5)])
    if not opt.success:
        raise ArithmeticError(opt.message)
    return opt.x


def paired(d,weeks):
    if np.max(abs(d))<=1e-13:
        return dict(mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
    return compare(d,weeks)


def run(folder):
    history,observed,report = [],[],{}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        theta = [fit(np.vstack(history),np.concatenate(observed),rule) if history else np.zeros(2) for rule in ("log","crps")]
        goals = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in games}
        margins,base,weeks = [],[],[]
        for row in rows:
            h,a = map(marginal,row["rates"])
            law = np.convolve(h,a[::-1])
            base.append(law/law.sum())
            g = goals[row["id"]]
            margins.append(g[0]-g[1])
            weeks.append(date.fromisoformat(row["id"][:10]).isocalendar()[:2])
        m,b = np.array(margins),np.array(base)
        assert np.max(abs(m))<=11
        laws = [b,*[softmax(np.log(b)+FEATURES@v,axis=1) for v in theta]]
        laws.append((b+laws[2])/2)
        p = np.stack([np.column_stack([q[:,12:].sum(axis=1),q[:,11],q[:,:11].sum(axis=1)]) for q in laws],axis=1)
        y = np.array([r["y"] for r in rows])
        np.testing.assert_allclose(p[:,0],[r["p"] for r in rows],rtol=0,atol=1e-12)
        metrics = score_arrays(p,y,weeks,NAMES,24)
        nll = -np.log(p[np.arange(len(y)),:,y])
        scores = np.array([crps(q,m) for q in laws]).T
        contrasts,continuous = {},{}
        for i,j in PAIRS:
            label = NAMES[j]+"_vs_"+NAMES[i]
            contrasts[label] = dict(gain_pct=100*(1-nll[:,j].sum()/nll[:,i].sum()),intervals_pct=blocks(p[:,[i,j]],y,weeks,24),
                hac=paired(nll[:,i]-nll[:,j],weeks))
            continuous[label] = paired(scores[:,i]-scores[:,j],weeks)
        report[season] = dict(paired=len(y),source=len(games),fixture_sha256=digest,metrics=metrics,contrasts=contrasts,
            training_n=sum(map(len,history)),theta=np.array(theta).tolist(),mean_crps=dict(zip(NAMES,scores.mean(axis=0))),
            crps_difference=continuous)
        history.append(b)
        observed.append(m)
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    holm([c for r in report.values() for c in r["crps_difference"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
