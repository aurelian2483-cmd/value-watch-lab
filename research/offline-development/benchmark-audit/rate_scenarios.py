"""Product-law sensitivity of match probabilities to small goal-rate perturbations."""
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path
import numpy as np
from goal_dispersion import marginal
from head_to_head import baseline_seasons
from margin_law import paired
from opponent_strength import blocks,score_arrays
from paired_hac import holm

FACTORS=np.linspace(.9,1.1,5)
NAMES=["source_recent_form","independent_rate_scenario_pool"]


def scenarios(h,a):
    home=np.array([marginal(h*f) for f in FACTORS])
    away=np.array([marginal(a*f) for f in FACTORS])
    home/=home.sum(axis=1,keepdims=True)
    away/=away.sum(axis=1,keepdims=True)
    win=home[:,1:]@away.cumsum(axis=1)[:,:-1].T
    draw=home@away.T
    prob=np.stack([win,draw,1-win-draw],axis=2)
    mean=prob.mean(axis=(0,1))
    var=prob.var(axis=(0,1))
    first=np.stack([prob.mean(axis=1).var(axis=0),prob.mean(axis=0).var(axis=0)])/var
    total=1-first[::-1]
    interaction=1-first.sum(axis=0)
    assert np.all(interaction>=-1e-10) and np.all(prob>0)
    return prob[2,2],mean,first,total,interaction


def run(folder):
    out={}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        pooled,first,total,interaction=[],[],[],[]
        base=np.array([r["p"] for r in rows])
        for row in rows:
            center,m,f,t,i=scenarios(*row["rates"])
            np.testing.assert_allclose(center,row["p"],atol=1e-12,rtol=0)
            pooled.append(m)
            first.append(f)
            total.append(t)
            interaction.append(i)
        p=np.stack([base,pooled],axis=1)
        y=np.array([r["y"] for r in rows])
        days=[r["id"][:10] for r in rows]
        weeks=[date.fromisoformat(d).isocalendar()[:2] for d in days]
        metrics=score_arrays(p,y,weeks,NAMES,6)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss=-np.log(p[np.arange(len(y)),:,y])
        d=loss[:,0]-loss[:,1]
        errors=np.eye(3)[y,None,:]-p
        daily=np.array([errors[list(ix)].mean(axis=0) for _,ix in groupby(range(len(days)),key=days.__getitem__)])
        # Fixed-horizon reference with daily equal weights under conditional calibration.
        # Within-date outcomes may be dependent. Each daily class frequency has range one.
        radius=np.sqrt(np.log(2*36/.05)/(2*len(daily)))
        out[season]=dict(fixture_sha256=digest,metrics=metrics,contrasts={NAMES[1]+"_vs_source_recent_form":
            dict(hac=paired(d,weeks),intervals_pct=blocks(p,y,weeks,6))},
            mean_first=np.mean(first,axis=0).tolist(),mean_total=np.mean(total,axis=0).tolist(),
            mean_interaction=np.mean(interaction,axis=0).tolist(),max_interaction=np.max(interaction,axis=0).tolist(),
            days=len(daily),daily_class_bias_observed_minus_predicted=daily.mean(axis=0).tolist(),
            simultaneous_hoeffding_radius=radius)
    holm([next(iter(r["contrasts"].values()))["hac"] for r in out.values()])
    return out


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
