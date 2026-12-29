"""Prior score-margin tilt on 3-way home Elo with margin-weighted Elo control."""
import json
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.special import expit,logit

from replay_nfl import load,run,score_arrays
from nov27_sensitivity import blocks


def replay(path):
    games,_=load(path)
    features,history=defaultdict(list),defaultdict(list)
    for season,day,h,a,neutral,diff in games:
        def form(team):
            values=[m for d,m in history[team] if 2<=(day-d).days<=365][-6:]
            return sum(values)/(3+len(values))
        features[season].append(form(h)-form(a))
        history[h].append((day,np.clip(diff,-21,21)))
        history[a].append((day,np.clip(-diff,-21,21)))
    years=iter(sorted(k for k in features if k>=2017))
    ref=json.loads((Path(__file__).parent/"results.json").read_text())["development"]
    def assess(p,y,weeks,names,_):
        season=next(years)
        base,margin=p[:,0],p[:,2]
        draw=base[:,1]
        offset=.025*np.array(features[season])
        adjusted=expit(logit(base[:,0]/(1-draw))+offset)
        model=np.column_stack([(1-draw)*adjusted,draw,(1-draw)*(1-adjusted)])
        preds=np.stack([base,margin,model],axis=1)
        metrics=score_arrays(preds,y,weeks,["home_elo","margin_weighted","short_margin_form"],8)
        assert abs(metrics[0]["loss"]-ref[str(season)]["models"][0]["loss"])<1e-12
        return dict(metrics=metrics,versus={name:dict(gain_pct=100*(1-metrics[2]["loss"]/metrics[i]["loss"]),
                    interval=blocks(preds[:,[i,2]],y,weeks,8)) for i,name in enumerate(["home_elo","margin_weighted"])})
    return run(games,scorer=assess)


if __name__=="__main__":
    print(json.dumps(replay(Path(sys.argv[1])),indent=2,allow_nan=False))
