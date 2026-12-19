"""Season-frozen peaks-over-threshold forecasts with a normal central margin."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import ndtr
from scipy.stats import genpareto

from head_to_head import baseline_seasons
from margin_law import paired
from opponent_strength import blocks, score_arrays
from paired_hac import holm

NAMES = ["source_recent_form","normal","exp_1","gpd_1","exp_1.5","gpd_1.5","half_gpd_1"]
PAIRS = [(0,i) for i in range(1,len(NAMES))]+[(2,3),(4,5)]


def tail(excess,scale,shape,anchor,density=False):
    exponential = np.exp(-excess/anchor)
    if density:
        return .9*genpareto.pdf(excess,shape,scale=scale)+.1*exponential/anchor
    return .9*genpareto.sf(excess,shape,scale=scale)+.1*exponential


def fit(residuals,threshold):
    excess = np.abs(residuals)
    excess = excess[excess>threshold]-threshold
    prior = np.exp(-threshold**2/2)/np.sqrt(2*np.pi)/ndtr(-threshold)-threshold
    anchor = (excess.sum()+12*prior)/(len(excess)+12)
    if not len(excess):
        return anchor,anchor,0.,0
    def objective(theta):
        scale = anchor*np.exp(theta[0])
        density = tail(excess,scale,theta[1],anchor,True)
        return -np.log(density).sum()+6*(theta@theta)
    opt = minimize(objective,[0.,0.],method="Powell",bounds=[(-1.,1.),(-.4,.6)],
                   options={"xtol":1e-7,"ftol":1e-10})
    if not opt.success:
        raise ArithmeticError(opt.message)
    return anchor,anchor*np.exp(opt.x[0]),opt.x[1],len(excess)


def cdf(z,u,scale,shape,anchor):
    outside = ndtr(-u)*tail(np.maximum(0.,np.abs(z)-u),scale,shape,anchor)
    return np.where(z < -u,outside,np.where(z>u,1-outside,ndtr(z)))


def run(folder):
    history,report = [],{}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        h,a = np.array([r["rates"] for r in rows]).T
        mu,sd = h-a,np.sqrt(h+a)
        ids = [r["id"] for r in rows]
        y = np.array([r["y"] for r in rows])
        weeks = [date.fromisoformat(key[:10]).isocalendar()[:2] for key in ids]
        base = np.array([r["p"] for r in rows])
        goal_diff = {"|".join([g["date"],g["team1"],g["team2"]]):np.subtract(*g["score"]["ft"]) for g in games}
        z = (np.array([goal_diff[k] for k in ids])-mu)/sd
        earlier = np.concatenate(history) if history else np.array([])
        low,high = (-.5-mu)/sd,(.5-mu)/sd
        def vector(law):
            away,win = law(low),law(-high)
            return np.column_stack([win,1-away-win,away])
        forecasts,diagnostics = [base,vector(ndtr)],{}
        for u in (1.,1.5):
            anchor,scale,shape,n = fit(earlier,u)
            mask = abs(z)>u
            excess = abs(z[mask])-u
            observed = excess>.5
            diagnostics[u] = dict(earlier_exceedances=n,scale=scale,shape=shape,exp_scale=anchor,
                scored_exceedances=len(excess),fixtures_with_a_decision_boundary_in_tail=int(((abs(low)>u)|(abs(high)>u)).sum()),
                observed_exceedance_rate=mask.mean(),
                predicted_exceedance_rate=2*ndtr(-u), models={})
            conditional_losses = []
            for name,s,k in [("exponential",anchor,0.),("pareto_mixture",scale,shape)]:
                forecasts.append(vector(lambda w:cdf(w,u,s,k,anchor)))
                prob = float(tail(.5,s,k,anchor))
                losses = -np.log(tail(excess,s,k,anchor,True))
                conditional_losses.append(losses)
                diagnostics[u]["models"][name] = dict(conditional_mean_negative_log_density=losses.mean(),
                    probability_over_extra_half=prob,brier=np.mean((prob-observed)**2),bias=prob-observed.mean())
            diff = conditional_losses[0]-conditional_losses[1]
            diagnostics[u]["conditional_density_hac"] = paired(diff,[w for w,keep in zip(weeks,mask) if keep])
        forecasts.append(.5*(base+forecasts[3]))
        p = np.stack(forecasts,axis=1)
        assert np.all(p>0) and np.allclose(p.sum(axis=2),1)
        family = 6*len(PAIRS)
        metrics = score_arrays(p,y,weeks,NAMES,family)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        losses = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {NAMES[j]+"_vs_"+NAMES[i]:dict(hac=paired(losses[:,i]-losses[:,j],weeks),
            intervals_pct=blocks(p[:,[i,j]],y,weeks,family)) for i,j in PAIRS}
        report[season] = dict(fixture_sha256=digest,metrics=metrics,contrasts=contrasts,tail_diagnostics=diagnostics)
        history.append(z)
    holm([c["hac"] for v in report.values() for c in v["contrasts"].values()])
    holm([c["conditional_density_hac"] for v in report.values() for c in v["tail_diagnostics"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
