"""Sensitivity across the comparable HAC tests of December 4–6."""
import json
import sys
from pathlib import Path

from paired_hac import holm

HERE = Path(__file__).resolve().parent


def collect(extra=()):
    original = json.loads((HERE/"dec04_multiplicity_results.json").read_text())
    rows = [dict(method=r["report"],season=r["season"],contrast=r["challenger"]+"_vs_"+r["base"],
                 raw_two_sided_p=r["raw_two_sided_p"],advantage=r["mean_loss_advantage"]) for r in original]
    for method in ["count_updates","student_links","graph_form","holt_form",*extra]:
        data = json.loads((HERE/(method+"_results.json")).read_text())
        for season,report in data.items():
            for name,c in report["contrasts"].items():
                h = c["hac"]
                rows.append(dict(method=method,season=season,contrast=name,raw_two_sided_p=h["raw_two_sided_p"],
                    advantage=h["mean_loss_advantage"]))
    assert sum(r["method"] not in extra for r in rows)==276
    assert len({(r["method"],r["season"],r["contrast"]) for r in rows})==len(rows)
    holm(rows)
    return rows


if __name__=="__main__":
    print(json.dumps(collect(sys.argv[1:]),indent=2))
