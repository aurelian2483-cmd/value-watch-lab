"""Fit the jockey coefficient conditional on recorded fields and fixed going/draw utilities."""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import logsumexp
from early_position import analyze
from hong_kong import load,run
from jockey_form import features


def fit_coefficient(history):
    def objective(b):
        return 2*(b-1)**2 + sum(logsumexp(base+b*effect)-base[y]-b*effect[y] for base,effect,y in history)
    fit = minimize_scalar(objective,bounds=(-2,8),method="bounded")
    if not fit.success:
        raise ArithmeticError(fit.message)
    return float(fit.x)


def evaluate(path, previous_window=False):
    races = load(path)[0]
    days = sorted({r[0] for r in races})
    through = days[-121] if previous_window else None
    jockey,coverage = features([r for r in races if through is None or r[0]<=through])
    dates = defaultdict(list)
    def collect(day,race,base,ranks,old):
        rid = race["race_id"]
        dates[day].append((rid,base,int(np.flatnonzero(ranks==1)[0])))
    reference = run(path,observe_strengths=collect,through=through)
    history,offsets,fits = [],{},[]
    for i,day in enumerate(sorted(dates)):
        if i%20==0:
            coef = 1.
            if history:
                coef = fit_coefficient(history)
            fits.append(dict(first_day=day,prior_races=len(history),coefficient=coef))
        for rid,base,y in dates[day]:
            effect,n = jockey[rid]
            offsets[rid] = (coef-1)*effect,n
            history.append((base,effect,y))
    daily = defaultdict(lambda:np.zeros((2,2)))
    def observe(day, model, losses):
        daily[day][model] += losses
    result = analyze(path,lambda _: (offsets,coverage),"conditional_jockey","runners_with_prior_jockey_at_venue",
        base_offsets=jockey,base_label="fixed_jockey",observe_loss=observe,through=through)
    if previous_window:
        assert sorted(daily)==days[-240:-120]
        result["date_range"] = [min(daily),max(daily)]
        result["draw_increment_over_going"] = reference["draw_increment_over_going"]
    else:
        ref = json.loads(Path(__file__).with_name("jockey_form_results.json").read_text())
        for k,item in result["development"].items():
            for name,value in item["metrics"]["fixed_jockey"].items():
                assert abs(value-ref["development"][k]["metrics"]["plus_jockey_form"][name])<1e-12
    periods = np.array([daily[day] for day in sorted(daily)]).reshape(6,20,2,2).sum(axis=1)
    for meta,totals in zip(fits,periods):
        meta["win_top_four_gain_pct"] = (100*(1-totals[1]/totals[0])).tolist()
    return dict(fits=fits,**result)


if __name__=="__main__":
    print(json.dumps(evaluate(Path(sys.argv[1]), previous_window=sys.argv[2:]==["--previous-window"]),indent=2))
