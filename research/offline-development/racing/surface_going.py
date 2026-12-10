"""Separate surface from going with a common prior-date jockey and stall adjustment."""
import json
import sys
from collections import defaultdict
from itertools import groupby
from pathlib import Path

import numpy as np
from early_position import analyze
from hong_kong import load,run,smooth
from jockey_form import features


def levels(races):
    history = defaultdict(lambda:np.zeros(2))
    values = {}
    for day,cohort in groupby(races,key=lambda r:r[0]):
        updates = defaultdict(lambda:np.zeros(2))
        for _,rid,race,runners in cohort:
            forms = []
            for runner in runners:
                horse = runner["horse_id"]
                surface = horse,race["surface"]
                going = (*surface,race["going"])
                form = smooth(history,horse,.5,5)
                local = smooth(history,surface,form,5)
                nested = smooth(history,going,local,5)
                forms.append([form,local,nested])
                pos = (len(runners)-int(runner["result"]))/(len(runners)-1)
                for key in (horse,surface,going):
                    updates[key] += [pos,1]
            values[rid] = 3*(np.array(forms).T-.5)
        for key,v in updates.items():
            history[key] += v
    return values


def evaluate(path,previous=False,comparisons=12):
    races,_ = load(path)
    through = sorted({r[0] for r in races})[-121] if previous else None
    if through:
        races = [r for r in races if r[0]<=through]
    forms = levels(races)
    jockey,coverage = features(races)
    file = "previous_window_results.json" if previous else "equal_history_results.json"
    ref = json.loads(Path(__file__).with_name(file).read_text())
    names = ["horse","surface","nested_going","archived_going"]
    offsets = {n:{} for n in names}
    def collect(day,race,models):
        rid = race["race_id"]
        np.testing.assert_allclose(forms[rid][0],models[1],atol=1e-12,rtol=0)
        weight = max((f for f in ref["fits"] if f["first_day"]<=day),key=lambda f:f["first_day"])["coefficient"]
        effect,count = jockey[rid]
        for name,form in zip(names,[*forms[rid],models[2]]):
            offsets[name][rid] = weight*effect + form-models[2],count
    run(path,observe_models=collect,through=through)
    result = {}
    for b,c in [(0,1),(1,2),(3,2)]:
        base,alt = (offsets[names[i]] for i in (b,c))
        diff = {rid:(val-base[rid][0],n) for rid,(val,n) in alt.items()}
        result[names[c]+"_vs_"+names[b]] = analyze(path,lambda _: (diff,coverage.copy()),names[c],"runners_with_prior_jockey",
            base_offsets=base,base_label=names[b],comparisons=comparisons,through=through)
    for k,r in result["nested_going_vs_archived_going"]["development"].items():
        for metric,val in r["metrics"]["archived_going"].items():
            assert abs(val-ref["development"][k]["metrics"]["conditional_jockey" if previous else "expanding"][metric])<1e-12
    return result


if __name__=="__main__":
    path = Path(sys.argv[1])
    result = {name:evaluate(path,previous) for name,previous in [("later",False),("earlier",True)]}
    print(json.dumps(result,indent=2))
