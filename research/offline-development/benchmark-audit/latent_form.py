"""Calendar-time joint Kalman estimates for team attack and concession residuals."""
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.stats import nbinom,poisson
from count_updates import K,outcomes
from head_to_head import baseline_seasons
from opponent_strength import blocks,score_arrays
from paired_hac import compare,holm

VAR = .04
NAMES = ["source_recent_form","stable_kalman","ou_kalman","ou_extra_variance","half_ou"]


class TeamState:
    def __init__(self,decay):
        self.index = {}
        self.mean = np.empty(0)
        self.cov = np.empty((0,0))
        self.last = None
        self.decay = decay

    def prepare(self,day,pairs):
        for pair in pairs:
            for key in pair:
                if key not in self.index:
                    self.index[key] = len(self.index)
        n = len(self.index)
        old = len(self.mean)
        if old<n:
            enlarged = np.eye(n)*VAR
            enlarged[:old,:old] = self.cov
            self.cov = enlarged
            self.mean = np.pad(self.mean,(0,n-old))
        if self.last:
            assert day>self.last
            rho = 2**(-(day-self.last).days/90) if self.decay else 1.
            self.mean *= rho
            self.cov = rho*rho*self.cov+(1-rho*rho)*np.eye(n)*VAR
        self.last = day
        design = np.zeros((len(pairs),n))
        for i,pair in enumerate(pairs):
            for key in pair:
                design[i,self.index[key]] = 1
        return design

    def update(self,H,y):
        cross = self.cov@H.T
        gain = np.linalg.solve(np.eye(len(y))+H@cross,cross.T).T
        self.mean += gain@(y-H@self.mean)
        self.cov -= gain@cross.T
        self.cov = (self.cov+self.cov.T)/2


def run(folder):
    states = [TeamState(False),TeamState(True)]
    report = {}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        goals = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in games}
        forecasts,weeks = [],[]
        for stamp,group in groupby(rows,key=lambda r:r["id"][:10]):
            batch = list(group)
            day = date.fromisoformat(stamp)
            pairs = []
            for row in batch:
                _,h,a = row["id"].split("|")
                pairs.extend([(("score",h),("allow",a)),(("score",a),("allow",h))])
            rates = np.array([row["rates"] for row in batch]).ravel()
            obs = np.array([goals[row["id"]] for row in batch]).ravel()
            laws = []
            for state in states:
                design = state.prepare(day,pairs)
                mu = np.clip(rates+np.sqrt(rates)*(design@state.mean),.15,4.)
                laws.append(poisson.pmf(K,mu[:,None]))
                if state.decay:
                    extra = rates*np.sum((design@state.cov)*design,axis=1)
                    assert np.all(extra>0)
                    shape = mu*mu/extra
                    laws.append(nbinom.pmf(K,shape[:,None],(mu/(mu+extra))[:,None]))
                state.update(design,(obs-rates)/np.sqrt(rates))
            assert all(np.max(np.abs(law.sum(axis=1)-1))<1e-12 for law in laws)
            for i,row in enumerate(batch):
                stable,ou,wide = [outcomes(law[2*i:2*i+2]) for law in laws]
                base = np.array(row["p"])
                forecasts.append([base,stable,ou,wide,(base+ou)/2])
                weeks.append(day.isocalendar()[:2])
        p = np.array(forecasts)
        y = np.array([r["y"] for r in rows])
        metrics = score_arrays(p,y,weeks,NAMES,36)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {NAMES[c]+"_vs_"+NAMES[b]:dict(gain_pct=100*(1-loss[:,c].sum()/loss[:,b].sum()),
            intervals_pct=blocks(p[:,[b,c]],y,weeks,36),hac=compare(loss[:,b]-loss[:,c],weeks))
            for b,c in [(0,1),(0,2),(0,3),(0,4),(1,2),(2,3)]}
        report[season] = dict(fixture_sha256=digest,paired=len(rows),source=len(games),metrics=metrics,contrasts=contrasts)
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
