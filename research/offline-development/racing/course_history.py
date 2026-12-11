"""Horse-specific distance and course history conditional on surface and going."""
import json
import sys
from collections import defaultdict
from itertools import groupby
from pathlib import Path
import numpy as np
from early_position import analyze
from hong_kong import load,run,smooth
from jockey_form import features
from surface_going import levels


def adjustments(races,forms):
    history = defaultdict(lambda:np.zeros(2))
    offsets = {name:{} for name in ("distance","course","course_distance")}
    for day,group in groupby(races,key=lambda r:r[0]):
        changes = defaultdict(lambda:np.zeros(2))
        for _,rid,race,runners in group:
            base = forms[rid][2]/3+.5
            effects,counts = [],[]
            for runner,prior in zip(runners,base):
                h = runner["horse_id"],race["surface"]
                d = (*h,"distance",race["distance"])
                c = (*h,"course",race["venue"],race["config"])
                cd = (*c,race["distance"])
                mu = [smooth(history,k,prior,5) for k in (d,c)]
                mu.append(smooth(history,cd,(mu[0]+mu[1])/2,5))
                effects.append(3*(np.array(mu)-prior))
                counts.append([history[k][1] for k in (d,c,cd)])
                pos = (len(runners)-int(runner["result"]))/(len(runners)-1)
                for key in (d,c,cd):
                    changes[key] += [pos,1]
            for name,e,n in zip(offsets,np.array(effects).T,np.array(counts).T):
                offsets[name][rid] = e,n
        for key,value in changes.items():
            history[key] += value
    return offsets


def evaluate(path,previous,observe_ranks=None):
    races,_ = load(path)
    through = sorted({r[0] for r in races})[-121] if previous else None
    if through:
        races = [r for r in races if r[0]<=through]
    forms = levels(races)
    shifts = adjustments(races,forms)
    jockey,coverage = features(races)
    root = Path(__file__).parent
    ref = json.loads((root/("previous_window_results.json" if previous else "equal_history_results.json")).read_text())
    base,full = {},{}
    def collect(day,race,models):
        rid = race["race_id"]
        weight = max((f for f in ref["fits"] if f["first_day"]<=day),key=lambda f:f["first_day"])["coefficient"]
        effect,n = jockey[rid]
        base[rid] = forms[rid][2]-models[2]+weight*effect,n
        if observe_ranks is not None:
            full[rid] = models[3]+base[rid][0]
    run(path,observe_models=collect,through=through)
    if observe_ranks is not None:
        for day,rid,race,runners in races:
            if rid in base:
                observe_ranks(day,rid,runners,full[rid],shifts)
    archived = json.loads((root/"surface_going_results.json").read_text())["earlier" if previous else "later"]
    results = {}
    for name,offsets in shifts.items():
        item = analyze(path,lambda _: (offsets,coverage.copy()),name,"runners_with_exact_prior_context",
            base_offsets=base,base_label="nested_going",comparisons=12,through=through)
        for k,endpoint in item["development"].items():
            target = archived["nested_going_vs_surface"]["development"][k]["metrics"]["nested_going"]
            for metric,v in target.items():
                assert abs(endpoint["metrics"]["nested_going"][metric]-v)<1e-12
        results[name] = item
    return results


if __name__=="__main__":
    print(json.dumps({k:evaluate(Path(sys.argv[1]),flag) for k,flag in [("earlier",True),("later",False)]},indent=2))
