"""Chronological three-component football ensemble."""
import json
import sys
from datetime import date
from pathlib import Path
import numpy as np
from audit import carried_elo
from head_to_head import baseline_seasons
from opponent_strength import blocks,score_arrays
from paired_hac import holm
from margin_law import paired
from simplex_pool import realized,train

NAMES=["source_recent_form","equal_source_elo_soft","prior_simplex_pool"]
PAIRS=[(0,1),(0,2),(1,2)]


def run(folder):
    history,state,out=[],{},{}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        w,record=train(history,3)
        elo,state=carried_elo(games,state)
        base=np.array([r["p"] for r in rows])
        soft=base**(1/1.3)
        members=np.stack([base,np.array([elo[r["id"]] for r in rows]),soft/soft.sum(axis=1,keepdims=True)],axis=1)
        p=np.stack([base,members.mean(axis=1),np.einsum("ijk,j->ik",members,w)],axis=1)
        y=np.array([r["y"] for r in rows])
        weeks=[date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        metrics=score_arrays(p,y,weeks,NAMES,18)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        losses=-np.log(realized(p,y))
        contrasts={NAMES[j]+"_vs_"+NAMES[i]:dict(hac=paired(losses[:,i]-losses[:,j],weeks),
                   intervals_pct=blocks(p[:,[i,j]],y,weeks,18)) for i,j in PAIRS}
        record["fw_max_probability_difference"]=float(abs(np.einsum("ijk,j->ik",members,record.get("fw_weights",w))-p[:,2]).max())
        out[season]=dict(fixture_sha256=digest,metrics=metrics,contrasts=contrasts,fit=record)
        history.append(realized(members,y))
    holm([c["hac"] for r in out.values() for c in r["contrasts"].values()])
    return out


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
