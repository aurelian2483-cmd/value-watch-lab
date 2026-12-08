"""Refit the jockey coefficient with exactly the frozen comparator's starting history."""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from conditional_field import fit_coefficient
from early_position import analyze
from hong_kong import load, run
from jockey_form import features


def evaluate(path):
    races, _ = load(path)
    days = sorted({r[0] for r in races})
    jockey, coverage = features(races)
    dates = defaultdict(list)

    def collect(day, race, base, ranks, _):
        rid = race["race_id"]
        winner, = np.flatnonzero(ranks == 1)
        dates[day].append((rid, base, int(winner)))

    run(path, observe_strengths=collect, through=days[-121])
    run(path, observe_strengths=collect)
    assert sorted(dates) == days[-240:]
    history, fits, frozen_offsets, changes = [], [], {}, {}
    for i, day in enumerate(sorted(dates)):
        if i >= 120 and i % 20 == 0:
            coefficient = fit_coefficient(history)
            if i == 120:
                frozen = coefficient
            fits.append(dict(first_day=day, prior_races=len(history), coefficient=coefficient))
        for rid, base, winner in dates[day]:
            effect, count = jockey[rid]
            if i >= 120:
                frozen_offsets[rid] = frozen * effect, count
                changes[rid] = (coefficient - frozen) * effect, count
            history.append((base, effect, winner))
    result = analyze(path, lambda _: (changes, coverage), "expanding", "runners_with_prior_jockey_at_venue",
                     base_offsets=frozen_offsets, base_label="earlier_frozen", comparisons=2)
    ref = json.loads(Path(__file__).with_name("frozen_field_results.json").read_text())
    assert abs(frozen - ref["frozen_coefficient"]) < 1e-12 and fits[0]["prior_races"] == ref["training_races"]
    for endpoint, item in result["development"].items():
        archived = ref["comparisons"]["fixed_jockey"]["development"][endpoint]["metrics"]["earlier_frozen"]
        for key, value in archived.items():
            assert abs(item["metrics"]["earlier_frozen"][key] - value) < 1e-12
    return dict(fits=fits, training_dates=ref["training_dates"], scoring_dates=ref["scoring_dates"], **result)


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])), indent=2))
