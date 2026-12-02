"""Compare margin ratings with source recent form and prior-season fitted Colley."""
import hashlib
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from colley_football import blocks, distribution, fit, run as replay, score_arrays
from massey import Margins, gap
from paired_hac import compare, holm

NAMES = ["recent_form","fitted_colley","massey","ridge_massey","huber_ridge","half_benchmark","half_colley"]
FAMILY = 48  # five new models vs benchmark and three direct contrasts vs Colley, six seasons

def analyze(folder):
    archive,history,results = Margins(),[[],[],[]],{}
    def season_report(season,fixtures,keys,original,y,weeks):
        theta = [fit(h) for h in history]
        mapping = {}
        eligible = set(keys)
        for ds,group in groupby(sorted(fixtures,key=lambda g:g["date"]),key=lambda g:g["date"]):
            day = date.fromisoformat(ds)
            batch = list(group)
            if any("|".join((ds,g["team1"],g["team2"])) in eligible for g in batch):
                systems = [archive.solve(day),archive.solve(day,6),archive.solve(day,6,1.5)]
                for g in batch:
                    a,b = g["team1"],g["team2"]
                    mapping["|".join((ds,a,b))] = [gap(system,a,b) for system in systems]
            for g in batch:
                h,a = g["score"]["ft"]
                archive.add(day,g["team1"],g["team2"],h-a)
        rows,fallback = [],0
        for i,key in enumerate(keys):
            base,colley = original[i,0],original[i,2]
            models = []
            for j,d in enumerate(mapping[key]):
                if d is None:
                    models.append(base)
                else:
                    # Scale into the shared link's units. Initial decisive log odds slope is one per goal.
                    models.append(distribution(d/4,theta[j]))
                    history[j].append((d/4,y[i]))
            fallback += mapping[key][0] is None
            rows.append([base,colley,*models,(base+models[1])/2,(colley+models[1])/2])
        p = np.array(rows)
        assert np.all(p>0) and np.allclose(p.sum(axis=2),1.)
        contrasts = [(0,j) for j in range(2,7)]+[(1,j) for j in range(2,5)]
        losses = -np.log(p[np.arange(len(y)),:,y])
        results[season] = dict(paired=len(keys),source=len(fixtures),benchmark_fallback=fallback,
            fixture_sha256=hashlib.sha256("\n".join(keys).encode()).hexdigest(),coefficients=[t.tolist() for t in theta],
            metrics=score_arrays(p,y,weeks,NAMES,FAMILY),contrasts={
                NAMES[j]+"_vs_"+NAMES[k]: dict(gain_pct=100*(1-np.log(p[np.arange(len(y)),j,y]).sum()/np.log(p[np.arange(len(y)),k,y]).sum()),
                                                intervals=blocks(p[:,[k,j]],y,weeks,FAMILY),
                                                hac=compare(losses[:,k]-losses[:,j],weeks)) for k,j in contrasts})
    replay(folder,season_report)
    records = [c["hac"] for r in results.values() for c in r["contrasts"].values()]
    assert len(records)==FAMILY
    holm(records)
    return results

if __name__=="__main__":
    print(json.dumps(analyze(Path(sys.argv[1])),indent=2))
