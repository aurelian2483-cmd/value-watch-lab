"""Full Gaussian skill covariance with date-batched issuance and sequential moment projection."""
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path
import numpy as np
from scipy.special import ndtr
from head_to_head import baseline_seasons
from opponent_strength import blocks,score_arrays
from paired_hac import compare,holm

NAMES = ["source_recent_form","joint_rating","half_joint","reverse_update_pool","diagonal_ou_pool"]
PAIRS = [(0,1),(0,2),(0,3),(2,3),(0,4),(4,2)]


class Joint:
    def __init__(self):
        self.names = {}
        self.mean = np.zeros(0)
        self.cov = np.zeros((0,0))
        self.day = None

    def advance(self,day,pairs):
        if self.day:
            gap = (day-self.day).days
            assert gap>0
            # Mean-reverting covariance and skill through calendar time.
            rho = 2**(-gap/730)
            self.mean *= rho
            self.cov = rho*rho*self.cov+(1-rho*rho)*.5*np.eye(len(self.mean))
        self.day = day
        for pair in pairs:
            for t in pair:
                if t not in self.names:
                    self.names[t] = len(self.names)
        extra = len(self.names)-len(self.mean)
        if extra:
            self.mean = np.pad(self.mean,(0,extra))
            self.cov = np.pad(self.cov,((0,extra),(0,extra)))
            self.cov[-extra:,-extra:] = .5*np.eye(extra)

    def law(self,h,a):
        i,j = self.names[h],self.names[a]
        cross = self.cov[:,i]-self.cov[:,j]
        scale = np.sqrt(1+cross[i]-cross[j])
        lo,hi = (np.array([-.53,.17])-(self.mean[i]-self.mean[j]))/scale
        p = np.array([ndtr(-hi),ndtr(hi)-ndtr(lo),ndtr(lo)])
        return p,cross/scale,lo,hi

    def update(self,h,a,y):
        p,gain,low,high = self.law(h,a)
        lo,hi = [(high,np.inf),(low,high),(-np.inf,low)][y]
        a0,b0 = np.exp(-.5*np.array([lo,hi])**2)/np.sqrt(2*np.pi)
        shift = (a0-b0)/p[y]
        trunc = (lo*a0 if np.isfinite(lo) else 0.)-(hi*b0 if np.isfinite(hi) else 0.)
        self.mean += gain*shift
        self.cov -= np.outer(gain,gain)*(shift**2-trunc/p[y])


def run(folder):
    report = {}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        states = [Joint(),Joint(),Joint()]
        issued = {}
        for stamp,group in groupby(sorted(games,key=lambda g:g["date"]),key=lambda g:g["date"]):
            day = date.fromisoformat(stamp)
            batch = sorted(group,key=lambda g:(g["team1"],g["team2"]))
            pairs = [(g["team1"],g["team2"]) for g in batch]
            for state in states:
                state.advance(day,pairs)
            for h,a in pairs:
                issued["|".join((stamp,h,a))] = [state.law(h,a)[0] for state in states]
            for state,ordered in zip(states,(batch,reversed(batch),batch)):
                for g in ordered:
                    gh,ga = g["score"]["ft"]
                    state.update(g["team1"],g["team2"],0 if gh>ga else 2 if gh<ga else 1)
                    if state is states[2]:
                        state.cov = np.diag(np.diag(state.cov))
                np.linalg.cholesky(state.cov)
        p = []
        for row in rows:
            b = np.array(row["p"])
            f,r,d = issued[row["id"]]
            p.append([b,f,(b+f)/2,(b+r)/2,(b+d)/2])
        p,y = np.array(p),np.array([r["y"] for r in rows])
        weeks = [date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        metrics = score_arrays(p,y,weeks,NAMES,6*len(PAIRS))
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for b,c in PAIRS:
            delta = loss[:,b]-loss[:,c]
            hac = compare(delta,weeks) if np.any(delta) else dict(mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
            contrasts[NAMES[c]+"_vs_"+NAMES[b]] = dict(gain_pct=100*(1-loss[:,c].sum()/loss[:,b].sum()),
                intervals_pct=blocks(p[:,[b,c]],y,weeks,6*len(PAIRS)),hac=hac)
        report[season] = dict(paired=len(y),source=len(games),fixture_sha256=digest,metrics=metrics,contrasts=contrasts,
            max_pool_probability_order_effect=float(abs(p[:,2]-p[:,3]).max()))
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
