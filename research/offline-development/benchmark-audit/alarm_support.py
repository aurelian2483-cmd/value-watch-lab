"""Preserve the four preliminary alarm contrasts that used full Poisson tails on flagged rows."""
import json
import sys
from pathlib import Path
import particle_alarm
import residual_changes


def collect(folder):
    particle = particle_alarm.run(folder, full_support=True)
    changes = residual_changes.run(folder, full_support=True)
    report = {}
    for season, first in particle.items():
        second = changes[season]
        assert first["fixture_sha256"] == second["fixture_sha256"]
        contrasts = {**second["contrasts"], "cusum_next_vs_source_recent_form": first["contrasts"]["cusum_next_vs_source_recent_form"]}
        indices = [first["metrics"][0], first["metrics"][-1], *second["metrics"][1:]]
        metrics = [dict(r, method=r["method"]+"_full_support" if i else r["method"]) for i, r in enumerate(indices)]
        report[season] = dict(fixture_sha256=first["fixture_sha256"], paired=first["paired"], metrics=metrics,
            contrasts={name.replace("_vs_", "_full_support_vs_"): c for name, c in contrasts.items()})
    return report


if __name__ == "__main__":
    print(json.dumps(collect(Path(sys.argv[1])), indent=2))
