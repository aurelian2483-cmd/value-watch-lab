"""Prior-season mean/variance regressions on venue-specific goal-rate features."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from scipy.special import ndtr
from scipy.stats import chi2
from head_to_head import baseline_seasons
from margin_law import paired
from opponent_strength import blocks, score_arrays
from paired_hac import holm

NAMES = ["source_recent_form", "constant_residual_scale", "rate_residual_scale", "cook_trim_scale", "half_rate_scale"]
PAIRS = [(0,1),(0,2),(0,3),(0,4),(1,2),(2,3)]


def regression(x, y):
    coef, _, rank, _ = np.linalg.lstsq(x,y,rcond=None)
    assert rank == x.shape[1]
    return coef


def fit(x, y):
    coef = regression(x,y)
    resid = y-x@coef
    n, k = x.shape
    variance = resid@resid/n
    leverage = np.square(np.linalg.qr(x, mode="reduced")[0]).sum(axis=1)
    cook = resid**2 * leverage / (k*variance*n/(n-k)*(1-leverage)**2)
    keep = cook <= 4/n
    aux = regression(x,resid**2)
    r2 = 1-np.sum((resid**2-x@aux)**2)/np.sum((resid**2-variance)**2)
    coef_trim = regression(x[keep],y[keep])
    aux_trim = regression(x[keep],(y[keep]-x[keep]@coef_trim)**2)
    # Only the two nonconstant columns enter the correlation matrix.
    vif = np.diag(np.linalg.inv(np.corrcoef(x[:,1:].T)))
    d = dict(training=n, feature_names=["intercept_home_minus_away","rate_difference","rate_sum"],
             vif=vif.tolist(), maximum_cook=cook.max(), removed=int(sum(~keep)),
             lm=n*r2, lm_df=2, raw_two_sided_p=chi2.sf(max(0,n*r2),2),
             training_variance_r2=r2, coefficients=coef.tolist(), variance_coefficients=aux.tolist(),
             trimmed_coefficients=coef_trim.tolist(), trimmed_variance_coefficients=aux_trim.tolist())
    return [(coef,np.array([variance,0,0])),(coef,aux),(coef_trim,aux_trim)], d


def run(folder):
    past_x, past_z, report = [], [], {}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        base = np.array([r["p"] for r in rows])
        h,a = np.array([r["rates"] for r in rows]).T
        scale = np.sqrt(h+a)
        x = np.column_stack([np.ones(len(h)),h-a,h+a])
        y = np.array([r["y"] for r in rows])
        weeks = [date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        forecasts = [base]
        if past_x:
            params,d = fit(np.vstack(past_x),np.concatenate(past_z))
            d["clipped_variances"] = []
            for coef,var in params:
                raw = x@var
                d["clipped_variances"].append(int(np.sum((raw<.25)|(raw>4))))
                sd = scale*np.sqrt(np.clip(raw,.25,4))
                mean = h-a+scale*(x@coef)
                home,away = ndtr((mean-.5)/sd),ndtr((-.5-mean)/sd)
                forecasts.append(np.column_stack([home,1-home-away,away]))
        else:
            forecasts.extend([base]*3)
            d = dict(training=0)
        forecasts.append((base+forecasts[2])/2)
        p = np.stack(forecasts,axis=1)
        assert np.all(p>0) and np.allclose(p.sum(axis=2),1)
        metrics = score_arrays(p,y,weeks,NAMES,36)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {NAMES[j]+"_vs_"+NAMES[i]:dict(hac=paired(loss[:,i]-loss[:,j],weeks),
                     intervals_pct=blocks(p[:,[i,j]],y,weeks,36)) for i,j in PAIRS}
        report[season] = dict(fixture_sha256=digest, metrics=metrics, contrasts=contrasts, diagnostics=d)
        finals = {"|".join([g["date"],g["team1"],g["team2"]]):np.subtract(*g["score"]["ft"]) for g in games}
        past_x.append(x)
        past_z.append((np.array([finals[r["id"]] for r in rows])-(h-a))/scale)
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    holm([r["diagnostics"] for r in report.values() if r["diagnostics"]["training"]])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
