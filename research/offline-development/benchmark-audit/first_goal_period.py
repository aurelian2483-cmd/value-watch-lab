"""Coarsened first-goal time. Halves include their respective added time."""
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import numpy as np
from shot_window_replay import BLOB,HERE,PIN,blocks,compare,holm,label,matched_seasons,score_arrays


def poisson_period(total,share):
    first_blank=np.exp(-share*total)
    blank=np.exp(-total)
    return np.array([1-first_blank,first_blank-blank,blank])


def run(folder,core):
    counts=np.zeros(3,dtype=int)
    early=goals=0
    result={}
    for season,games,stats,_,rows,digest,_ in matched_seasons(folder,core):
        training=counts.sum()
        share=(early+10)/(goals+20)
        masses=counts/training if training else None
        assert masses is None or np.all(masses>0)
        preds,ys,weeks=[],[],[]
        next_early=next_goals=0
        for game in sorted(games,key=lambda g:g["date"]):
            stamp,h,a=game["date"],game["team1"],game["team2"]
            day=date.fromisoformat(stamp)
            key="|".join([stamp,h,a])
            rec=stats.pop((day,label(h),label(a)))
            ft=np.array(game["score"]["ft"])
            ht=np.array([int(rec["HTHG"]),int(rec["HTAG"])])
            assert [int(rec["FTHG"]),int(rec["FTAG"])]==ft.tolist()
            assert np.all((ht>=0)&(ht<=ft))
            if key not in rows:
                continue
            total=sum(rows[key]["rates"])
            ref=poisson_period(total,.5)
            temporal=poisson_period(total,share)
            pooled=masses if training else ref
            preds.append([ref,temporal,pooled,(pooled+temporal)/2])
            ys.append(0 if ht.sum() else 1 if ft.sum() else 2)
            weeks.append(day.isocalendar()[:2])
            next_early+=ht.sum()
            next_goals+=ft.sum()
        assert not stats and len(rows)==len(preds)
        p,y=np.asarray(preds),np.array(ys)
        assert np.allclose(p.sum(axis=2),1) and np.all(p>0)
        names=["equal_half_poisson","earlier_half_share","interval_masses","half_pool"]
        metrics=score_arrays(p,y,weeks,names,25)
        contrasts={}
        if training:
            loss=-np.log(p[np.arange(len(y)),:,y])
            for i,j in [(1,0),(2,0),(3,0),(3,1),(3,2)]:
                contrasts[names[i]+" versus "+names[j]]=dict(
                    gain_pct=100*(1-metrics[i]["loss"]/metrics[j]["loss"]),
                    paired_intervals_pct=blocks(p[:,[j,i]],y,weeks,25),hac=compare(loss[:,j]-loss[:,i],weeks))
        observed=np.bincount(y,minlength=3)
        result[season]=dict(n=len(y),fixture_sha256=digest,training=int(training),
                            prior_counts=counts.tolist(),earlier_first_half_share=share,
                            observed_counts=observed.tolist(),metrics=metrics,contrasts=contrasts)
        counts+=observed
        early+=next_early
        goals+=next_goals
    tests=[c["hac"] for r in result.values() for c in r["contrasts"].values()]
    assert len(tests)==25
    holm(tests)
    return result


if __name__=="__main__":
    source=subprocess.check_output(["git","-C",HERE,"show",PIN+":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()==BLOB
    with tempfile.TemporaryDirectory() as tmp:
        core=Path(tmp)/"source.cjs"
        core.write_bytes(source)
        print(json.dumps(run(Path(sys.argv[1]),core),indent=2,allow_nan=False))
