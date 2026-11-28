"""Measure benchmark identity and development-only candidates. See ledger for reproduction."""
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from itertools import groupby
from datetime import date
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from six_seasons import run as locked_run
from replay import score_arrays
from nov27_sensitivity import verify_text, canonical, blocks

PIN="bbbfd813d7cb3a36dc03743336be8c4dbde4a7d1"
BLOB="702bf0ffdd2d8a42ae6e4ae4a192f639162181f8"
REPORTED={"en.1":[1.01467,1.02552],"en.2":[1.05119,1.04701],"es.1":[1.01332,.98736],
          "de.1":[1.07148,1.00033],"it.1":[.98874,.98428]}

def evaluate(fixtures, core):
    games=sorted([dict(date=r["date"],home=r["team1"],away=r["team2"],hg=r["score"]["ft"][0],
                       ag=r["score"]["ft"][1]) for r in fixtures],key=lambda r:r["date"])
    source=subprocess.check_output(["node",HERE/"score.cjs",core],input=json.dumps(games).encode())
    return json.loads(source)

def summarize(rows,season,fixtures):
    locked=locked_run("already-inspected",fixtures)
    original={r["id"].split("|",1)[1]:r for r in locked}
    assert len(original)==len(rows)==len(locked) and len({r["id"] for r in rows})==len(rows)
    assert all(original[r["id"]]["winner_index"]==r["y"] for r in rows)
    def temperature(p):
        transformed=np.power(p,1/1.30)
        return transformed/transformed.sum()
    p=np.array([[r["p"],original[r["id"]]["forecasts"][3],r["dc"],r["bivariate"],temperature(r["p"])] for r in rows])
    y=np.array([r["y"] for r in rows])
    w=[date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
    assert (p>0).all() and np.allclose(p.sum(axis=2),1)
    names=["source_recent_form","locked_finalist","dixon_coles_minus_008","bivariate_shared_tenth","source_temperature_130"]
    # 4 contrasts x 7 EPL presentations including overlapping archival sensitivity, plus five carryover scores.
    scores=score_arrays(p,y,w,names,33)
    return dict(season=season,completed=len(fixtures),n=len(rows),post_form_clamps=sum(r["clamped"] for r in rows),
                metrics=scores,paired_blocks={names[i]:blocks(p[:,[0,i]],y,w,33) for i in (1,2,3,4)})

def carried_elo(fixtures, old_ratings):
    ratings=defaultdict(float,{team:.75*value for team,value in old_ratings.items()})
    appeared=set()
    predictions={}
    for day,group in groupby(sorted(fixtures,key=lambda r:r["date"]),key=lambda r:r["date"]):
        deltas=defaultdict(float)
        for g in group:
            h,a=g["team1"],g["team2"]
            appeared.update([h,a])
            ratio=10**((ratings[h]+60-ratings[a])/400)
            strength=np.array([ratio,.70*np.sqrt(ratio),1])
            p=strength/strength.sum()
            key="|".join([day,h,a])
            assert key not in predictions
            predictions[key]=p
            gh,ga=g["score"]["ft"]
            step=20*((1 if gh>ga else .5 if gh==ga else 0)-(p[0]+.5*p[1]))
            deltas[h]+=step
            deltas[a]-=step
        for team,step in deltas.items():
            ratings[team]+=step
    return predictions,{team:ratings[team] for team in appeared}

def transport(folder,pins,core):
    state={}
    results={}
    for year in range(2020,2026):
        s=f"{year}-{str(year+1)[2:]}"
        path=folder/(s+".json")
        data=path.read_bytes()
        assert hashlib.sha256(data).hexdigest()==pins[path.name]
        fixtures=json.loads(data)["matches"]
        if year==2025:
            expected=verify_text((folder/"england.txt").read_bytes())
            for g in fixtures:
                ft=g["score"] if isinstance(g["score"],list) else g["score"]["ft"]
                assert expected.pop((g["date"],canonical(g["team1"]),canonical(g["team2"])))==ft
                g["score"]={"ft":ft}
            assert not expected
        assert len(fixtures)==380
        elo,state=carried_elo(fixtures,state)
        if year==2020:
            continue
        rows=evaluate(fixtures,core)
        p=np.array([[r["p"],(.5*np.array(r["p"])+.5*elo[r["id"]])] for r in rows])
        y=np.array([r["y"] for r in rows])
        w=[date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        results[s]=dict(metrics=score_arrays(p,y,w,["source_recent_form","carry_075_pool"],33),
                        paired_blocks=blocks(p,y,w,33))
    return results

def run(folder):
    pins=json.loads((HERE/"pins.json").read_text())
    source=subprocess.check_output(["git","-C",HERE,"show",PIN+":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()==BLOB
    summary,comparison={},{}
    with tempfile.TemporaryDirectory() as td:
        core=Path(td)/"pinned.cjs"
        core.write_bytes(source)
        for file,digest in pins.items():
            raw=(folder/file).read_bytes()
            assert hashlib.sha256(raw).hexdigest()==digest
            season=file[:7]
            league=file[8:-5] if len(file)>12 else "en.1"
            matches=json.loads(raw)["matches"]
            fixtures=[r for r in matches if isinstance(r.get("score"),dict) and len(r["score"].get("ft",[]))==2]
            rows=evaluate(fixtures,core)
            if season>="2024-25":
                ref=REPORTED[league][int(season[:4])-2024]
                item={"n":len(rows),"printed_loss":ref,"correct_top_predictions":sum(int(np.argmax(r["p"]))==r["y"] for r in rows)}
                for field in ["p","unclipped"]:
                    val=float(np.mean([-np.log(r[field][r["y"]]) for r in rows]))
                    item[field]=val
                    item[field+"_matches_print_precision"]=abs(val-ref)<=.000005
                comparison[file]=item
            if league=="en.1":
                summary[season]=summarize(rows,season,fixtures)
                if season=="2025-26":
                    expected=verify_text((folder/"england.txt").read_bytes())
                    full=[]
                    for game in matches:
                        ft=game["score"] if isinstance(game["score"],list) else game["score"]["ft"]
                        assert expected.pop((game["date"],canonical(game["team1"]),canonical(game["team2"])))==ft
                        full.append(dict(game,score={"ft":ft}))
                    assert not expected
                    summary[season+"-complete"]=summarize(evaluate(full,core),season,full)
        carry=transport(folder,pins,core)
    assert len(comparison)==10 and len(summary)==7
    return dict(comparator_source=PIN,code_blob=BLOB,summary_report_reconciliation=comparison,
                development=summary,carryover_development=carry)
if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
