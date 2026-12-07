"""Estimate once on the preceding 120 dates, compare on the already-inspected later window."""
import json
import sys
from pathlib import Path

import numpy as np
from conditional_field import fit_coefficient
from early_position import analyze
from hong_kong import load,run
from jockey_form import features


def evaluate(path):
    root = Path(__file__).resolve().parent
    races,_ = load(path)
    days = sorted({r[0] for r in races})
    training_days = set(days[-240:-120])
    eval_days = days[-120:]
    jockey,coverage = features(races)
    history = []
    def collect(day,race,base,ranks,old):
        assert day in training_days
        history.append((base,jockey[race["race_id"]][0],int(np.flatnonzero(ranks==1)[0])))
    run(path,observe_strengths=collect,through=max(training_days))
    earlier = json.loads((root/"previous_window_results.json").read_text())
    assert len(history)==earlier["coverage"]["paired_races"] and max(training_days)<min(eval_days)
    coef = fit_coefficient(history)
    prior = json.loads((root/"conditional_field_results.json").read_text())
    rolling = {}
    for i,stamp in enumerate(eval_days):
        fit = prior["fits"][i//20]
        assert fit["first_day"]==eval_days[20*(i//20)]<=stamp
        rolling[stamp] = fit["coefficient"]
    result = {}
    for name in ["fixed_jockey","conditional_jockey"]:
        offsets,adjustments = {},{}
        for stamp,rid,race,entries in races:
            if stamp in rolling:
                weight = rolling[stamp] if name=="conditional_jockey" else 1.
                feature,n = jockey[rid]
                offsets[rid] = weight*feature,n
                adjustments[rid] = (coef-weight)*feature,n
        item = analyze(path,lambda _: (adjustments,coverage.copy()),"earlier_frozen","runners_with_prior_jockey_at_venue",
            base_offsets=offsets,base_label=name,comparisons=4)
        for endpoint,r in item["development"].items():
            for k,v in r["metrics"][name].items():
                assert abs(v-prior["development"][endpoint]["metrics"][name][k])<1e-12
        result[name] = item
    return dict(training_dates=[min(training_days),max(training_days)],training_races=len(history),
        scoring_dates=[min(eval_days),max(eval_days)],frozen_coefficient=coef,comparisons=result)


if __name__=="__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])),indent=2))
