"""Earlier-edition AIC/BIC selection for first-four service-point patterns."""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from service_order import PATTERNS, WINS, edition_table

FITS = ["iid","position","count_uniform","saturated"]
NAMES = FITS+["aic_choice","bic_choice"]


def fit(counts):
    n = counts.sum()
    assert np.all(counts>0)
    p = counts@WINS/(4*n)
    pos = counts@PATTERNS/n
    count_mass = np.bincount(WINS,weights=counts)/n
    models = np.array([p**WINS*(1-p)**(4-WINS),
                       np.where(PATTERNS,pos,1-pos).prod(axis=1),
                       (count_mass/np.bincount(WINS))[WINS],counts/n])
    assert np.allclose(models.sum(axis=1),1)
    deviance = -2*np.log(models)@counts
    parameters = np.array([1,4,4,15])
    aic = deviance+2*parameters
    bic = deviance+np.log(n)*parameters
    choices = [np.argmin(aic),np.argmin(bic)]
    return np.vstack([models,models[choices]]), dict(aic=aic.tolist(),bic=bic.tolist(),
             selected=[FITS[i] for i in choices],training_games=int(n))


def run(folder, estimator=fit, names=NAMES, comparisons=15):
    counts = np.zeros(16)
    report = {}
    for year in range(2011,2015):
        p,criteria = estimator(counts) if counts.sum() else (None,None)
        table,keys,audit = edition_table(folder,year)
        actual = table.sum(axis=0)
        r = dict(scored_games=int(actual.sum()) if p is not None else 0, eligible_games=int(actual.sum()),
                 hash=hashlib.sha256("\n".join(keys).encode()).hexdigest(),matches=len(table),coverage=audit)
        if p is not None:
            losses = -table@np.log(p).T
            scores = losses.sum(axis=0)/actual.sum()
            freq = actual/actual.sum()
            r.update(criteria=criteria,metrics={},versus_iid={})
            idx = np.random.default_rng(2212+year).integers(len(table),size=(20000,len(table)))
            sums = losses[idx].sum(axis=1)
            for j,name in enumerate(names):
                r["metrics"][name] = dict(log_loss=scores[j],class_bias=(p[j]-freq).tolist(),
                    brier=1+p[j]@p[j]-2*p[j]@freq)
                if j:
                    gain = 100*(1-sums[:,j]/sums[:,0])
                    r["versus_iid"][name] = dict(gain_pct=100*(1-scores[j]/scores[0]),
                        interval_pct=np.quantile(gain,[.025/comparisons,1-.025/comparisons]).tolist())
        report[year] = r
        counts+=actual
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
