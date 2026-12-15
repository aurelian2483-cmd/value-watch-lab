"""Expanding-history GRU versus seasonal warm starts with and without diagonal Fisher penalties."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from head_to_head import baseline_seasons
from margin_law import paired
from opponent_strength import blocks,score_arrays
from paired_hac import holm
from sequence_cells import forward,train
from sequence_football import samples
from six_seasons import vector

NAMES = ["source_recent_form","expanding_gru","latest_season","warm_start","consolidated","half_consolidated"]
PAIRS = [(0,j) for j in range(1,6)]+[(1,4),(2,3),(3,4)]


def information(params,x,length):
    # Expected diagonal Fisher information for independent unit-variance Gaussian outputs.
    result = []
    for j in range(len(params)):
        step = np.zeros_like(params)
        step[j] = 1e-5
        plus = forward(params+step,x,length,"gru")[0]
        minus = forward(params-step,x,length,"gru")[0]
        result.append(np.sum(((plus-minus)/2e-5)**2))
    return np.array(result)


def run(folder):
    reference = json.loads(Path(__file__).with_name("sequence_football_results.json").read_text())
    fresh = warm = consolidated = omega = None
    report = {}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        x,length,z = samples(rows,games)
        expanded = reference[season]["weights"].get("gru")
        coeff = [np.asarray(expanded) if expanded is not None else None,fresh,warm,consolidated]
        estimates = [forward(p,x,length,"gru")[0] if p is not None else np.zeros_like(z) for p in coeff]
        forecasts,weeks = [],[]
        for k,r in enumerate(rows):
            rate = np.asarray(r["rates"])
            laws = []
            for pred in estimates:
                h,a = pred[2*k:2*k+2]
                shift = (h+a[::-1])/2
                laws.append(vector(*np.clip(rate+np.sqrt(rate)*shift,.15,4)))
            base = np.array(r["p"])
            forecasts.append([base,*laws,(base+laws[-1])/2])
            weeks.append(date.fromisoformat(r["id"][:10]).isocalendar()[:2])
        p,y = np.array(forecasts),np.array([r["y"] for r in rows])
        family = len(PAIRS)*6
        metrics = score_arrays(p,y,weeks,NAMES,family)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        assert abs(metrics[1]["loss"]-reference[season]["metrics"][3]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for i,j in PAIRS:
            contrasts[NAMES[j]+"_vs_"+NAMES[i]] = dict(gain_pct=100*(1-loss[:,j].sum()/loss[:,i].sum()),
                intervals_pct=blocks(p[:,[i,j]],y,weeks,family),hac=paired(loss[:,i]-loss[:,j],weeks))
        report[season] = dict(paired=len(y),source=len(games),fixture_sha256=digest,metrics=metrics,contrasts=contrasts,
            issued_weights=[None if q is None else q.tolist() for q in coeff],
            prior_fisher_sum=[] if omega is None else omega.tolist())
        fresh = train(x,length,z,"gru")
        warm = train(x,length,z,"gru",start=warm)
        consolidated = train(x,length,z,"gru",start=consolidated,importance=omega)
        current = information(consolidated,x,length)
        omega = current if omega is None else omega+current
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
