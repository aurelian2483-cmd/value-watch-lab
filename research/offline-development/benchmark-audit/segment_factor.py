"""Previous-date change points and previous-week attack/concession factor forecasts."""
import json
import sys
from collections import defaultdict
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from head_to_head import baseline_seasons
from change_segments import BayesianChanges,Segments
from margin_law import paired
from opponent_strength import blocks,score_arrays
from paired_hac import holm
from six_seasons import vector

NAMES = ["source_recent_form","no_change","pelt","half_pelt","weekly_factor","half_factor","diagonal_week","bayes_changes","half_bayes"]
PAIRS = [(0,j) for j in range(1,len(NAMES))]+[(1,2),(6,4),(2,7),(1,7)]


def fit_factor(history):
    if not history:
        return np.array([1.,-1.])/np.sqrt(2),.25,.25,np.ones(2),0
    values = np.vstack([v for seq in history for _,v in seq])
    covariance = values.T@values/len(values)
    eig,vec = np.linalg.eigh(covariance)
    loading = vec[:,-1]
    if loading[0]<0:
        loading = -loading
    pairs = [(past@loading,now@loading) for seq in history
             for (a,past),(b,now) in zip(seq,seq[1:]) if b-a==1]
    x,y = np.asarray(pairs).T
    phi = np.clip((x@y)/(25+x@x),-.9,.9)
    signal = max(.05,eig[-1]-eig[0])
    noise = np.maximum(.1,np.diag(covariance)-signal*loading**2)
    return loading,phi,signal,noise,len(x)


def run(folder):
    history,report = [],{}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        loading,phi,signal,noise,n_pairs = fit_factor(history)
        states = defaultdict(lambda:[Segments(),Segments()])
        full_dp = defaultdict(lambda:[Segments(prune=False),Segments(prune=False)])
        bayes = defaultdict(lambda:[BayesianChanges(),BayesianChanges()])
        trajectories = defaultdict(list)
        filtered = {}
        goals = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in games}
        forecasts,weeks = [],[]
        cut_uses = 0
        def week_key(r):
            return (date.fromisoformat(r["id"][:10]).toordinal()-1)//7
        for week,week_batch in groupby(rows,key=week_key):
            totals = defaultdict(list)
            def projected(team):
                last,mean,var,diag,dvar = filtered.get(team,(week-1,0.,signal,np.zeros(2),signal*loading**2))
                assert last<week
                rho = phi**(week-last)
                return (rho*mean,rho*rho*var+(1-rho*rho)*signal,
                        rho*diag,rho*rho*dvar+(1-rho*rho)*signal*loading**2)
            for stamp,day_batch in groupby(week_batch,key=lambda r:r["id"][:10]):
                pending = {}
                for row in day_batch:
                    h,a = row["id"].split("|")[1:]
                    rates = np.asarray(row["rates"])
                    estimates = []
                    for t in (h,a):
                        segmented = states[t]
                        cut_uses += sum(s.start>0 for s in segmented)
                        f,_,diagonal,_ = projected(t)
                        estimates.append([[s.estimate(False) for s in segmented],
                            [s.estimate(True) for s in segmented],loading*f,diagonal,[s.estimate() for s in bayes[t]]])
                    home,away = np.asarray(estimates)
                    shifts = np.column_stack([(home[:,0]+away[:,1])/2,(away[:,0]+home[:,1])/2])
                    whole,cut,factor,diag,mix = [vector(*mu) for mu in np.clip(rates+np.sqrt(rates)*shifts,.15,4)]
                    b = np.array(row["p"])
                    forecasts.append([b,whole,cut,(b+cut)/2,factor,(b+factor)/2,diag,mix,(b+mix)/2])
                    weeks.append(date.fromisoformat(stamp).isocalendar()[:2])
                    z = (goals[row["id"]]-rates)/np.sqrt(rates)
                    for t,v in zip((h,a),(z,z[::-1])):
                        assert t not in pending
                        pending[t] = v
                for t,v in pending.items():
                    for s,reference,error in zip(states[t],full_dp[t],v):
                        s.add(error)
                        reference.add(error)
                        assert s.start==reference.start and abs(s.cost[-1]-reference.cost[-1])<1e-9
                    for s,error in zip(bayes[t],v):
                        s.add(error)
                    totals[t].append(v)
            for t,obs in totals.items():
                measurement = np.mean(obs,axis=0)
                trajectories[t].append((week,measurement))
                mean,var,diag,dvar = projected(t)
                error = noise/len(obs)
                posterior_var = 1/(1/var+np.sum(loading**2/error))
                update = posterior_var*np.sum(loading*(measurement-loading*mean)/error)
                gain = dvar/(dvar+error)
                filtered[t] = week,mean+update,posterior_var,diag+gain*(measurement-diag),(1-gain)*dvar
        history.extend(trajectories.values())
        p,y = np.array(forecasts),np.array([r["y"] for r in rows])
        assert (p>0).all() and np.allclose(p.sum(axis=2),1.,rtol=0,atol=1e-12)
        family = len(PAIRS)*6
        metrics = score_arrays(p,y,weeks,NAMES,family)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for i,j in PAIRS:
            contrasts[NAMES[j]+"_vs_"+NAMES[i]] = dict(gain_pct=100*(1-loss[:,j].sum()/loss[:,i].sum()),
                intervals_pct=blocks(p[:,[i,j]],y,weeks,family),hac=paired(loss[:,i]-loss[:,j],weeks))
        report[season] = dict(paired=len(y),source=len(games),fixture_sha256=digest,metrics=metrics,
            contrasts=contrasts,cut_channel_forecasts=cut_uses,total_channel_forecasts=4*len(y),
            loading=loading.tolist(),phi=phi,signal_variance=signal,noise=noise.tolist(),prior_week_pairs=n_pairs)
    holm([c["hac"] for s in report.values() for c in s["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
