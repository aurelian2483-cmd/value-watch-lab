"""Season-frozen recurrent residual corrections using the five preceding eligible appearances."""
import json
import sys
from collections import defaultdict
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from head_to_head import baseline_seasons
from margin_law import paired
from opponent_strength import blocks,score_arrays
from paired_hac import holm
from sequence_cells import fit_all,pack
from six_seasons import vector

NAMES = ["source_recent_form","five_lag_ridge","lstm","gru","half_lstm","half_gru","cell_average"]
PAIRS = [(0,j) for j in range(1,7)]+[(1,2),(1,3),(2,3)]


def samples(rows,games):
    scores = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in games}
    histories = defaultdict(list)
    xs,lengths,labels = [],[],[]
    for _,batch in groupby(rows,key=lambda r:r["id"][:10]):
        pending = {}
        for r in batch:
            rate = np.array(r["rates"])
            z = (scores[r["id"]]-rate)/np.sqrt(rate)
            for team,v in zip(r["id"].split("|")[1:],[z,z[::-1]]):
                assert team not in pending
                x,n = pack(histories[team],2)
                xs.append(x)
                lengths.append(n)
                labels.append(v)
                pending[team] = v
        for team,v in pending.items():
            histories[team].append(v)
    return np.array(xs),np.array(lengths),np.array(labels)


def run(folder):
    history,report = [],{}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        x,l,z = samples(rows,games)
        if history:
            train_x,train_l,train_z = map(np.concatenate,zip(*history))
            estimates,fitted = fit_all(train_x,train_l,train_z,x,l)
        else:
            estimates,fitted = np.zeros((3,len(x),2)),{}
        forecasts,weeks = [],[]
        for k,r in enumerate(rows):
            b = np.array(r["p"])
            rate = np.array(r["rates"])
            h,a = estimates[:,2*k],estimates[:,2*k+1]
            shift = np.column_stack([(h[:,0]+a[:,1])/2,(a[:,0]+h[:,1])/2])
            ridge,lstm,gru = [vector(*mu) for mu in np.clip(rate+np.sqrt(rate)*shift,.15,4)]
            forecasts.append([b,ridge,lstm,gru,(b+lstm)/2,(b+gru)/2,(lstm+gru)/2])
            weeks.append(date.fromisoformat(r["id"][:10]).isocalendar()[:2])
        p,y = np.array(forecasts),np.array([r["y"] for r in rows])
        assert (p>0).all() and np.allclose(p.sum(axis=2),1.,rtol=0,atol=1e-12)
        family = 6*len(PAIRS)
        metrics = score_arrays(p,y,weeks,NAMES,family)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for i,j in PAIRS:
            contrasts[NAMES[j]+"_vs_"+NAMES[i]] = dict(gain_pct=100*(1-loss[:,j].sum()/loss[:,i].sum()),
                intervals_pct=blocks(p[:,[i,j]],y,weeks,family),hac=paired(loss[:,i]-loss[:,j],weeks))
        report[season] = dict(paired=len(y),source=len(games),fixture_sha256=digest,metrics=metrics,contrasts=contrasts,
            training_club_rows=sum(len(v[0]) for v in history),history_length_counts=np.bincount(l,minlength=6).tolist(),weights=fitted)
        history.append((x,l,z))
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
