"""Descriptive comparison of reports with identical fixture and source-loss receipts."""
import json
import sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
REPORTS = ["opponent_strength","goal_dispersion","colley_football","massey_football","ordinal_football"]

def collect(reports=REPORTS):
    baseline,entries,digests = {},{},{}
    for file in reports:
        data = json.loads((HERE/(file+"_results.json")).read_text())
        years = sorted(data)
        if not baseline:
            baseline = {s:data[s]["metrics"][0] for s in years}
            digests = {s:data[s]["fixture_sha256"] for s in years}
        assert len(years)==6 and set(years)==set(baseline)
        for s in years:
            assert data[s]["fixture_sha256"]==digests[s]
            assert abs(data[s]["metrics"][0]["loss"]-baseline[s]["loss"])<1e-12
        for j in range(len(data[years[0]]["metrics"])):
            rows = [data[s]["metrics"][j] for s in years]
            assert all(r["n"]==baseline[s]["n"] for s,r in zip(years,rows))
            name = rows[0]["method"]
            assert all(r["method"]==name for r in rows)
            key = tuple(round(r[k],12) for r in rows for k in ("loss","brier","top_label_ece"))
            label = file+"/"+name
            if key in entries:
                entries[key]["aggregate_aliases"].append(label)
                continue
            gains = [100*(1-r["loss"]/baseline[s]["loss"]) for r,s in zip(rows,years)]
            entries[key] = dict(method=label,aggregate_aliases=[],season_gains_pct=gains,
                worst_gain_pct=min(gains),best_gain_pct=max(gains),equal_season_mean_loss=np.mean([r["loss"] for r in rows]),
                equal_season_mean_ece=np.mean([r["top_label_ece"] for r in rows]),
                seasons_at_least_2=sum(g>=2 for g in gains),seasons_at_least_5=sum(g>=5 for g in gains))
    rows = sorted(entries.values(),key=lambda r:-r["worst_gain_pct"])
    objectives = np.array([[-r["worst_gain_pct"],r["equal_season_mean_loss"],r["equal_season_mean_ece"]] for r in rows])
    for i,row in enumerate(rows):
        row["dominated_by"] = [rows[j]["method"] for j,v in enumerate(objectives)
            if (v<=objectives[i]).all() and (v<objectives[i]).any()]
    return dict(seasons=years,fixture_hashes=digests,paired=[baseline[s]["n"] for s in years],entries=rows)

if __name__=="__main__":
    print(json.dumps(collect(REPORTS+sys.argv[1:]),indent=2))
