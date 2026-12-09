"""Freeze season-ahead margin quantile regressions; evaluate pinball and three-way forecasts."""
import json
import sys
from datetime import date
from pathlib import Path
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csr_matrix, eye, hstack
from goal_dispersion import marginal
from head_to_head import baseline_seasons
from opponent_strength import blocks, score_arrays
from paired_hac import compare, holm

# Midpoints of ten equal-probability slices.
TAU = (np.arange(10)+.5)/10
NAMES = ["source_recent_form","margin_quantile_pool","constant_quantile_pool"]


def fit(x,y):
    x = csr_matrix(x)
    n,k = x.shape
    identity = eye(n,format="csr")
    constraints = hstack([x,identity,-identity],format="csr")
    bounds = [(None,None)]*k + [(0,None)]*(2*n)
    betas = []
    for tau in TAU:
        objective = np.r_[np.zeros(k),np.full(n,tau),np.full(n,1-tau)]
        result = linprog(objective,A_eq=constraints,b_eq=y,bounds=bounds,method="highs")
        if not result.success:
            raise ValueError(result.message)
        betas.append(result.x[:k])
    return np.array(betas)


def run(folder):
    xs, ys, report = [],[],{}
    previous_coef, previous_start = None, 0
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        n = len(ys)
        coef = fit(xs,ys) if n else None
        constant = np.quantile(ys,TAU,method="inverted_cdf") if n else None
        margins = {"|".join((g["date"],g["team1"],g["team2"])):int(g["score"]["ft"][0]-g["score"]["ft"][1]) for g in games}
        interval_rows = []
        if previous_coef is not None:
            calibration_q = np.sort(np.array(xs[previous_start:]) @ previous_coef.T, axis=1)
            calibration_y = np.array(ys[previous_start:])
            errors = np.maximum(calibration_q[:,0]-calibration_y, calibration_y-calibration_q[:,-1])
            rank = int(np.ceil(.90*(len(errors)+1)))
            expansion = max(0.,np.sort(errors)[rank-1])
        samples, pinball, weeks, crossings = [],[],[],0
        for row in rows:
            h,a = row["rates"]
            x = [1.,h-a,h+a]
            base = np.array(row["p"])
            probs = [base]
            joint = np.outer(marginal(h),marginal(a))
            mass = np.bincount((np.arange(12)[:,None]-np.arange(12)+11).ravel(),weights=joint.ravel(),minlength=23)
            ref = np.searchsorted(np.cumsum(mass/mass.sum()),TAU)-11
            estimates = [ref]
            if n:
                raw = coef @ x
                crossings += int(np.any(np.diff(raw)<-1e-9))
                for q in [np.sort(raw),constant]:
                    score = np.floor(q+.5)
                    freq = np.array([(score>0).mean(),(score==0).mean(),(score<0).mean()])
                    probs.append((base+freq)/2)
                    estimates.append(q)
            else:
                probs.extend([base,base])
                estimates.extend([ref,ref])
            margin = margins[row["id"]]
            if previous_coef is not None:
                q = np.sort(previous_coef @ x)
                intervals = [(ref[0],ref[-1]), (q[0],q[-1]), (q[0]-expansion,q[-1]+expansion)]
                day_metrics = []
                for lo,hi in intervals:
                    width = hi-lo
                    score = width+20*(max(0,lo-margin)+max(0,margin-hi))
                    day_metrics.append([float(lo<=margin<=hi),width,score])
                interval_rows.append(day_metrics)
            error = margin-np.array(estimates)
            pinball.append(np.maximum(TAU*error,(TAU-1)*error))
            samples.append(probs)
            weeks.append(date.fromisoformat(row["id"][:10]).isocalendar()[:2])
            xs.append(x)
            ys.append(margin)
        p,y = np.array(samples),np.array([r["y"] for r in rows])
        metrics = score_arrays(p,y,weeks,NAMES,18)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for b,c in [(0,1),(0,2),(2,1)]:
            delta = loss[:,b]-loss[:,c]
            hac = compare(delta,weeks) if np.any(delta) else dict(mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
            contrasts[NAMES[c]+"_vs_"+NAMES[b]] = dict(hac=hac,gain_pct=100*(1-loss[:,c].sum()/loss[:,b].sum()),
                intervals_pct=blocks(p[:,[b,c]],y,weeks,18))
        report[season] = dict(fixture_sha256=digest,paired=len(y),source=len(games),prior_matches=n,
            raw_crossing_fixtures=crossings,coefficients=coef.tolist() if n else [],metrics=metrics,contrasts=contrasts,
            tau=TAU.tolist(),unpooled_pinball_by_quantile=dict(zip(["source","regression","constant"],np.mean(pinball,axis=0).tolist())))
        if interval_rows:
            summaries = np.array(interval_rows)
            item = dict(training=previous_start,calibration=n-previous_start,expansion=expansion,
                order=["benchmark","raw","split_conformal"],rows=["coverage","width","interval_score"],
                means=summaries.mean(axis=0).tolist())
            delta = summaries[:,1,2]-summaries[:,2,2]
            item["raw_minus_adjusted_score"] = compare(delta,weeks) if np.any(delta) else dict(
                mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
            report[season]["intervals_90"] = item
        previous_coef, previous_start = coef, n
    holm([r["intervals_90"]["raw_minus_adjusted_score"] for r in report.values() if "intervals_90" in r])
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
