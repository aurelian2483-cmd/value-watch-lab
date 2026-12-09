"""Incremental ground, draw and prior sectional information with the Dec 8 jockey fit."""
import json
import sys
from pathlib import Path

from early_position import analyze, features as sectionals
from hong_kong import load, run
from jockey_form import features as jockey_features


def evaluate(path):
    races, _ = load(path)
    jockey, counts = jockey_features(races)
    sectional, sectional_counts = sectionals(races)
    reference = json.loads(Path(__file__).with_name("equal_history_results.json").read_text())
    fits = reference["fits"]
    offsets = {name:{} for name in ("horse_jockey", "going_jockey", "going_draw_jockey")}
    shifts = {name:{} for name in ("going", "draw", "sectional")}

    def record(day, race, models):
        rid = race["race_id"]
        fit = max((f for f in fits if f["first_day"] <= day), key=lambda f:f["first_day"])
        effect, count = jockey[rid]
        weighted = effect*fit["coefficient"]
        for j,name in enumerate(offsets, start=1):
            offsets[name][rid] = weighted + (models[j]-models[3]), count
        shifts["going"][rid] = models[2]-models[1], count
        shifts["draw"][rid] = models[3]-models[2], count
        shifts["sectional"][rid] = sectional[rid]

    run(path, observe_models=record)
    result = {}
    for effect, base in zip(shifts,offsets):
        is_sectional = effect == "sectional"
        feature_counts = sectional_counts if is_sectional else counts
        result[effect] = analyze(path,lambda _: (shifts[effect],feature_counts.copy()),effect,
            "runners_with_prior_sectional" if is_sectional else "runners_with_prior_jockey",
            base_offsets=offsets[base],base_label=base, comparisons=6)
    for endpoint,v in reference["development"].items():
        for k,expected in v["metrics"]["expanding"].items():
            for key,name in (("draw","draw"),("sectional","going_draw_jockey")):
                assert abs(result[key]["development"][endpoint]["metrics"][name][k]-expected)<1e-12
    return result


if __name__=="__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])),indent=2))
