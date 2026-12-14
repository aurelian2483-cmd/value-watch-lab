"""Field-relative competition for an early position, conditional on archived starters."""
import json
import sys
from pathlib import Path

import numpy as np
from sectional_context import contexts
from course_history import adjustments
from early_position import analyze, features as sectionals
from hong_kong import load, run
from jockey_form import features as jockeys
from surface_going import levels


def pressure(draw, early):
    # Compare each horse with its rivals strictly inside its recorded stall.
    # The full field size scales the exposure, so the innermost runner has zero.
    inside = draw[:, None] > draw[None, :]
    faster = np.maximum(early[None, :] - early[:, None], 0.)
    return -np.sum(inside * faster, axis=1) / (len(draw)-1)


def evaluate(path, previous, compare_direction=False, compare_ground=False):
    races, _ = load(path)
    through = sorted({r[0] for r in races})[-121] if previous else None
    if through:
        races = [r for r in races if r[0] <= through]
    forms = levels(races)
    distance = adjustments(races, forms)["distance"]
    jockey, _ = jockeys(races)
    early, coverage = sectionals(races)
    root = Path(__file__).parent
    fits = json.loads((root/("previous_window_results.json" if previous else "equal_history_results.json")).read_text())["fits"]
    base, effect, absolute = {}, {}, {}
    def collect(day, race, models):
        rid = race["race_id"]
        weight = max((f for f in fits if f["first_day"] <= day), key=lambda f:f["first_day"])["coefficient"]
        base[rid] = forms[rid][2] - models[2] + weight*jockey[rid][0] + distance[rid][0], distance[rid][1]
    run(path, observe_models=collect, through=through)
    for _, rid, _, runners in races:
        if rid in base:
            offsets, counts = early[rid]
            draw = np.array([int(r["draw"]) for r in runners])
            absolute[rid] = offsets, counts
            effect[rid] = pressure(draw, offsets), counts
    reference = json.loads((root/"course_history_results.json").read_text())["earlier" if previous else "later"]["distance"]
    reference_name = "distance"
    variants = [("prior_sectional", absolute), ("inside_rival_pressure", effect)]
    count_label = "runners_with_prior_distance_sectional"
    if compare_direction or compare_ground:
        outside, symmetric = {}, {}
        if compare_ground:
            surface, going = contexts(races,early)
        for _, rid, _, runners in races:
            if rid in base:
                offsets, counts = early[rid]
                draw = np.array([int(r["draw"]) for r in runners])
                inner = effect[rid][0]
                outer = pressure(-draw, offsets)
                # Both contrasts start from exactly the historical inside-pressure forecast.
                base[rid] = base[rid][0]+inner, counts
                outside[rid] = outer-inner, counts
                symmetric[rid] = (outer-inner)/2, counts
                if compare_ground:
                    outside[rid] = pressure(draw,surface[rid][0])-inner, surface[rid][1]
                    symmetric[rid] = pressure(draw,going[rid][0])-inner, going[rid][1]
        variants = [("outside_rivals", outside), ("both_sides_average", symmetric)]
        if compare_ground:
            variants = [("surface_sectional", outside), ("going_sectional", symmetric)]
            count_label = "runners_with_prior_sectional_at_context"
        reference_name = "inside_rival_pressure"
        reference = json.loads((root/"pace_pressure_results.json").read_text())["earlier" if previous else "later"][reference_name]
    reports = {}
    for name, changes in variants:
        report = analyze(path, lambda _: (changes, coverage.copy()), name, count_label,
                         base_offsets=base, base_label=reference_name, comparisons=8, through=through)
        for endpoint, values in report["development"].items():
            for k, v in values["metrics"][reference_name].items():
                assert abs(v-reference["development"][endpoint]["metrics"][reference_name][k]) < 1e-12
        reports[name] = report
    return reports


if __name__ == "__main__":
    print(json.dumps({k:evaluate(Path(sys.argv[1]), flag, compare_direction="--direction" in sys.argv[2:], compare_ground="--ground" in sys.argv[2:]) for k,flag in [("earlier",True),("later",False)]}, indent=2))
