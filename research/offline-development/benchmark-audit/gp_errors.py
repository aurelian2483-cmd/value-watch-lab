"""Season-frozen Gaussian-process estimates of scoring bias conditional on source rates."""
import json
import sys
from datetime import date
from pathlib import Path
import numpy as np
from scipy.linalg import cho_factor,cho_solve,solve_triangular
from scipy.spatial.distance import cdist
from scipy.special import expit
from head_to_head import baseline_seasons
from six_seasons import vector
from opponent_strength import blocks,score_arrays
from paired_hac import compare,holm

NAMES = ["source_recent_form","normal_mean","gp_rate_bias","half_gp_bias","equal_mean_gp","evidence_mean_gp"]
PAIRS = [(0,1),(0,2),(0,3),(1,2),(0,4),(0,5),(4,5)]
FAMILY = 6*len(PAIRS)


def kernel(x,z):
    return .04 + .04*np.exp(-cdist(x,z,"sqeuclidean")/(2*.5**2))


def predict(rates,errors,query):
    x,z = np.log(rates),np.log(query)
    system = kernel(x,x)+np.eye(len(x))
    factor = cho_factor(system,lower=True)
    weights = cho_solve(factor,errors)
    residual = np.max(np.abs(system@weights-errors))
    assert residual<1e-8
    cross = kernel(x,z)
    projected = solve_triangular(factor[0],cross,lower=True)
    variance = .08-np.sum(projected**2,axis=0)
    assert np.min(variance)>-1e-12
    # Marginal log likelihood ratio for two independent residual columns.
    n,d = errors.shape
    shared_quad = np.sum(errors**2)-np.sum(errors.sum(axis=0)**2)/(25+n)
    shared_det = np.log1p(n/25)
    gp_det = 2*np.log(np.diag(factor[0])).sum()
    log_ratio = -.5*(np.sum(errors*weights)-shared_quad+d*(gp_det-shared_det))
    return cross.T@weights, np.sqrt(np.maximum(variance,0)), float(residual),float(log_ratio)


def run(folder):
    history,targets,report = [],[],{}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        goals = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in games}
        rates = np.array([r["rates"] for r in rows])
        base = np.array([r["p"] for r in rows])
        mean = np.zeros(2)
        sd = np.full(len(base),np.sqrt(.08))
        residual = log_ratio = 0.
        if history:
            ytrain = np.array(targets)
            mean = ytrain.sum(axis=0)/(25+len(history))
            gp,sd,residual,log_ratio = predict(np.array(history),ytrain,rates)
            changes = [mean,gp]
            adjusted = [np.array([vector(*mu) for mu in np.clip(rates+np.sqrt(rates)*z,.15,4.)]) for z in changes]
        else:
            adjusted = [base,base]
        w = expit(log_ratio)
        p = np.stack([base,*adjusted,(base+adjusted[1])/2,(adjusted[0]+adjusted[1])/2,
                      (1-w)*adjusted[0]+w*adjusted[1]],axis=1)
        y = np.array([r["y"] for r in rows])
        weeks = [date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        metrics = score_arrays(p,y,weeks,NAMES,FAMILY)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for b,c in PAIRS:
            delta = loss[:,b]-loss[:,c]
            hac = compare(delta,weeks) if np.any(delta) else dict(mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
            contrasts[NAMES[c]+"_vs_"+NAMES[b]] = dict(gain_pct=100*(1-loss[:,c].sum()/loss[:,b].sum()),
                intervals_pct=blocks(p[:,[b,c]],y,weeks,FAMILY),hac=hac)
        report[season] = dict(fixture_sha256=digest,paired=len(rows),source=len(games),metrics=metrics,contrasts=contrasts,
            earlier_fixtures=len(history),global_residual_mean=mean.tolist(),latent_sd_range=[sd.min(),sd.max()],
            max_solve_residual=residual,log_gp_to_constant_evidence=log_ratio,gp_weight=w)
        history.extend(rates)
        targets.extend((np.array([goals[r["id"]] for r in rows])-rates)/np.sqrt(rates))
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
