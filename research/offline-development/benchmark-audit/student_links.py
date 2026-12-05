"""Two fixed Student-t margin laws versus source recent form and the archived ordered logistic."""
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.stats import logistic,t
from head_to_head import baseline_seasons
from massey import Margins,gap
from ordinal_football import train, probabilities
from opponent_strength import HERE,blocks,score_arrays
from paired_hac import compare,holm


def run(folder):
    graph = Margins()
    history,labels,report = [],[],{}
    laws = [logistic,t(df=3),t(df=8)]
    names = ["source_recent_form","ordered_logistic","student3","student8","half_student3","half_student8"]
    ref = json.loads((HERE/"ordinal_football_results.json").read_text())
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        ids = [r["id"] for r in rows]
        eligible = set(ids)
        features = {}
        params = [train(np.array(history),np.array(labels,dtype=int),law) for law in laws]
        for stamp,group in groupby(sorted(games,key=lambda g:g["date"]),lambda g:g["date"]):
            day = date.fromisoformat(stamp)
            batch = list(group)
            ratings = graph.solve(day,6)
            for g in batch:
                h,a = g["team1"],g["team2"]
                key = "|".join([stamp,h,a])
                if key in eligible:
                    features[key] = gap(ratings,h,a)
            for g in batch:
                h,a = g["score"]["ft"]
                graph.add(day,g["team1"],g["team2"],h-a)
        x = np.array([features[k] for k in ids])
        y = np.array([r["y"] for r in rows])
        base = np.array([r["p"] for r in rows])
        ordered,a,b = [probabilities(x,coef,law) for coef,law in zip(params,laws)]
        p = np.stack([base,ordered,a,b,(base+a)/2,(base+b)/2],axis=1)
        assert (p>0).all() and np.allclose(p.sum(axis=2),1,atol=1e-12,rtol=0)
        weeks = [date.fromisoformat(k[:10]).isocalendar()[:2] for k in ids]
        metrics = score_arrays(p,y,weeks,names,36)
        assert abs(metrics[1]["loss"]-ref[season]["metrics"][2]["loss"])<1e-10
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for j,k in [(0,2),(0,3),(0,4),(0,5),(1,2),(1,3)]:
            contrasts[names[k]+"_vs_"+names[j]] = dict(gain_pct=100*(1-loss[:,k].sum()/loss[:,j].sum()),
                intervals_pct=blocks(p[:,[j,k]],y,weeks,36),hac=compare(loss[:,j]-loss[:,k],weeks))
        report[season] = dict(fixture_sha256=digest,paired=len(y),source=len(games),training=len(history),
            coefficients=[v.tolist() for v in params],metrics=metrics,contrasts=contrasts)
        history.extend(x)
        labels.extend(y)
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
