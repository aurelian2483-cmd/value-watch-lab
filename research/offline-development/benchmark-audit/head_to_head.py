"""Two opponent-pair adjustments on the fixed football benchmark."""
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import numpy as np
from opponent_strength import BLOB, HERE, PIN, blocks, evaluate, load_season, score_arrays
from pair_history import PairHistory, support


def baseline_seasons(folder):
    receipts = json.loads((HERE / "opponent_strength_results.json").read_text())
    core_bytes = subprocess.check_output(["git", "-C", HERE, "show", PIN + ":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob " + str(len(core_bytes)).encode() + b"\0" + core_bytes).hexdigest() == BLOB
    with tempfile.TemporaryDirectory() as tmp:
        core = Path(tmp) / "benchmark.cjs"
        core.write_bytes(core_bytes)
        for season, receipt in receipts.items():
            fixtures = load_season(folder, season)
            rows = evaluate(fixtures, core)
            ids = [r["id"] for r in rows]
            digest = hashlib.sha256("\n".join(ids).encode()).hexdigest()
            assert digest == receipt["fixture_sha256"] and len(set(ids)) == len(ids) == receipt["n"]
            yield season, fixtures, rows, digest, receipt


def run(folder, observe=None):
    names = ["source_recent_form", "pair_residual", "same_home_pair_residual"]
    history = PairHistory(delay=1)
    report = {}
    for season, fixtures, rows, digest, receipt in baseline_seasons(folder):
        models, counts, weeks = [], [], []
        labels = np.array([r["y"] for r in rows])
        for row in rows:
            stamp, home, away = row["id"].split("|")
            day = date.fromisoformat(stamp)
            history.advance(day)
            predicted, n = history.forecast(home, away, home, row["p"])
            models.append(predicted)
            counts.append(n)
            weeks.append(day.isocalendar()[:2])
            history.observe(home, away, home, row["p"], row["y"])
        p = np.array(models)
        assert (p > 0).all() and np.allclose(p.sum(axis=2), 1, rtol=0, atol=1e-12)
        metrics = score_arrays(p, labels, weeks, names, 12)
        assert abs(metrics[0]["loss"] - receipt["metrics"][0]["loss"]) < 1e-12
        if observe is not None:
            observe(season, p, labels, weeks, names, [(0, j) for j in range(1, len(names))])
        report[season] = dict(source=len(fixtures), paired=len(rows), fixture_sha256=digest,
            metrics=metrics, support=support(p, labels, counts),
            intervals_pct={name:blocks(p[:, [0, j]], labels, weeks, 12) for j, name in enumerate(names) if j})
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
