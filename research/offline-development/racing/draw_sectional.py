"""Test whether an inside stall adds information for historically forward runners."""
import json
import sys
from pathlib import Path

import numpy as np
from early_position import analyze, features
from hong_kong import load


def run(path):
    races, _ = load(path)
    sectional, coverage = features(races)
    interactions = {}
    for _, race_id, _, runners in races:
        draw = np.array([int(r["draw"]) for r in runners])
        assert len(set(draw)) == len(draw)
        rank = np.argsort(np.argsort(draw))
        inside = 1 - 2 * rank / (len(draw) - 1)
        early, count = sectional[race_id]
        interactions[race_id] = (inside * early, count)
    report = analyze(path, lambda _: (interactions, coverage), "plus_draw_sectional_interaction",
        "runners_with_prior_same_distance_sectional", base_offsets=sectional, base_label="plus_prior_sectional")
    receipt = json.loads(Path(__file__).with_name("early_position_results.json").read_text())
    for endpoint, result in report["development"].items():
        prior = receipt["development"][endpoint]["metrics"]["plus_prior_sectional"]
        for name, value in result["metrics"]["plus_prior_sectional"].items():
            assert abs(value - prior[name]) < 1e-12
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
