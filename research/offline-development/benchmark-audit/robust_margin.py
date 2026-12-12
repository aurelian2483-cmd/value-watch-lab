"""Robust one-predictor calibrations from source rate difference to full-time margin."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from scipy.stats import siegelslopes, theilslopes
from head_to_head import baseline_seasons
from opponent_strength import blocks, score_arrays
from paired_hac import compare, holm

FITS = ["least_squares","theil_sen","repeated_median","consensus"]
NAMES = ["source_recent_form",*FITS,*["half_"+key for key in FITS]]
PAIRS = [(0,j) for j in range(1,len(NAMES))] + [(1,j) for j in (2,3,4)]


def line(x,y):
    design = np.column_stack([x,np.ones(len(x))])
    return np.linalg.lstsq(design,y,rcond=None)[0]


def fit(x,y):
    median = theilslopes(y,x,method="joint")
    repeated = siegelslopes(y,x,method="hierarchical")
    rng = np.random.default_rng(20261212)
    best, inliers = None, None
    for _ in range(256):
        i,j = rng.choice(len(x),size=2,replace=False)
        if abs(x[i]-x[j])<1e-10:
            continue
        slope = (y[i]-y[j])/(x[i]-x[j])
        err = np.abs(y-(y[i]+slope*(x-x[i])))
        mask = err<=1.5
        score = (mask.sum(),-err[mask].sum())
        if best is None or score>best:
            best,inliers = score,mask
    if best is None:
        raise ValueError("No distinct rate differences for consensus regression")
    return [line(x,y),(median.slope,median.intercept),(repeated.slope,repeated.intercept),line(x[inliers],y[inliers])],int(inliers.sum())


def distribution(x,coeff,residual,base):
    center = coeff[0]*x+coeff[1]
    # Midpoint boundaries map a latent continuous margin to away/draw/home.
    left,right = np.searchsorted(residual,[-.5-center,.5-center],side="right")
    counts = np.array([len(residual)-right,right-left,left])
    return (counts+5*base)/(len(residual)+5)


def run(folder):
    xs,ys,report = [],[],{}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        archive_x,archive_y = np.array(xs),np.array(ys)
        params,inliers = fit(archive_x,archive_y) if xs else ([],0)
        residuals = [np.sort(archive_y-(a*archive_x+b)) for a,b in params]
        goal_diff = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"][0]-g["score"]["ft"][1] for g in games}
        forecasts,weeks = [],[]
        for row in rows:
            x = row["rates"][0]-row["rates"][1]
            base = np.array(row["p"])
            raw = [distribution(x,coef,err,base) for coef,err in zip(params,residuals)] if params else [base]*len(FITS)
            forecasts.append([base,*raw,*[(base+q)/2 for q in raw]])
            weeks.append(date.fromisoformat(row["id"][:10]).isocalendar()[:2])
            xs.append(x)
            ys.append(goal_diff[row["id"]])
        p,y = np.array(forecasts),np.array([r["y"] for r in rows])
        assert (p>0).all() and np.allclose(p.sum(axis=2),1.,atol=1e-12,rtol=0)
        family = 6*len(PAIRS)
        metrics = score_arrays(p,y,weeks,NAMES,family)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for b,c in PAIRS:
            d = loss[:,b]-loss[:,c]
            hac = compare(d,weeks) if np.any(d) else dict(mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
            contrasts[NAMES[c]+"_vs_"+NAMES[b]] = dict(gain_pct=100*(1-loss[:,c].sum()/loss[:,b].sum()),
                intervals_pct=blocks(p[:,[b,c]],y,weeks,family),hac=hac)
        report[season] = dict(paired=len(y),source=len(games),fixture_sha256=digest,training_n=len(archive_y),
            coefficients=dict(zip(FITS,np.asarray(params).tolist())),consensus_inliers=inliers,metrics=metrics,contrasts=contrasts)
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
