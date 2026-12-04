"""Monthly Bradley–Terry and Thurstone Case V ratings with a shared draw model."""
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, log_ndtr, ndtr

from head_to_head import baseline_seasons
from opponent_strength import blocks, score_arrays


def estimate(past, teams, law):
    order = {team:i+1 for i,team in enumerate(teams)}
    decided = [(h,a,int(gh>ga)) for _,h,a,gh,ga in past if gh!=ga]
    home = np.array([order[h] for h,a,y in decided],dtype=int)
    away = np.array([order[a] for h,a,y in decided],dtype=int)
    sign = np.array([2*y-1 for h,a,y in decided])
    location = np.zeros(len(teams)+1)
    location[0] = np.log(1.4)
    # Probit slope at zero matches the logistic slope in the common rating units.
    scale = np.sqrt(2*np.pi)/4 if law=="probit" else 1
    def objective(theta):
        z = sign*scale*(theta[0]+theta[home]-theta[away])
        if law=="probit":
            logp = log_ndtr(z)
            dz = -np.exp(-z*z/2-.5*np.log(2*np.pi)-logp)
        else:
            logp = -np.logaddexp(0,-z)
            dz = -expit(-z)
        error = dz*sign*scale
        delta = theta-location
        grad = 4*delta
        grad[0] += error.sum()
        np.add.at(grad,home,error)
        np.add.at(grad,away,-error)
        return -logp.sum()+2*(delta@delta),grad
    fit = minimize(objective, location, method="L-BFGS-B", jac=True, options={"ftol":1e-12,"maxiter":250})
    if not fit.success:
        raise ArithmeticError(fit.message)
    return fit.x[0],dict(zip(teams,fit.x[1:])),scale


def run(folder, observe=None):
    names = ["source_recent_form","bradley_terry","thurstone","half_bradley_terry","half_thurstone"]
    past, report, month = [], {}, None
    for season,fixtures,rows,digest,receipt in baseline_seasons(folder):
        issued, fits = {}, []
        for ds, group in groupby(sorted(fixtures,key=lambda g:g["date"]),key=lambda g:g["date"]):
            day = date.fromisoformat(ds)
            games = list(group)
            if (day.year,day.month) != month:
                month = (day.year,day.month)
                past = [r for r in past if (day-r[0]).days<=365]
                assert all(r[0]<day for r in past)
                teams = sorted({team for d,h,a,gh,ga in past for team in (h,a)})
                parameters = [estimate(past,teams,law) for law in ("logit","probit")]
                drawn = sum(gh==ga for d,h,a,gh,ga in past)
                draw = (4+drawn)/(16+len(past))
                fits.append(dict(first_date=ds,training_fixtures=len(past),draws=drawn,draw_probability=draw))
            for g in games:
                h,a = g["team1"],g["team2"]
                preds = []
                for (adv,rating,scale),link in zip(parameters,(expit,ndtr)):
                    p = link(scale*(adv+rating.get(h,0)-rating.get(a,0)))
                    preds.append(np.array([(1-draw)*p,draw,(1-draw)*(1-p)]))
                issued["|".join((ds,h,a))] = preds
                past.append((day,h,a,*g["score"]["ft"]))
        base = np.array([r["p"] for r in rows])
        bt,th = np.transpose([issued[r["id"]] for r in rows],(1,0,2))
        p = np.stack([base,bt,th,(base+bt)/2,(base+th)/2],axis=1)
        assert (p>0).all() and np.allclose(p.sum(axis=2),1,rtol=0,atol=1e-12)
        y = np.array([r["y"] for r in rows])
        weeks = [date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        scores = score_arrays(p,y,weeks,names,24)
        assert abs(scores[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        if observe is not None:
            observe(season, p, y, weeks, names, [(0, j) for j in range(1, len(names))])
        report[season] = dict(source=len(fixtures),paired=len(y),fixture_sha256=digest,monthly_fits=fits,
            metrics=scores,intervals_pct={n:blocks(p[:,[0,j]],y,weeks,24) for j,n in enumerate(names) if j})
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
