"""Prior-season NFL margin scale with the source tie probability retained."""
import json
import sys
from itertools import groupby
from pathlib import Path
import numpy as np
from scipy.special import ndtr
from replay_nfl import load,run,score_arrays
from nov27_sensitivity import blocks
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"benchmark-audit"))
from nig_margin import probability

NAMES = ["home_elo","normal_margin","nig_4_margin","half_nig_home"]


def audit(path, names=NAMES, tails=None, season_tail_fit=None):
    if tails is None:
        cdf = lambda z:probability(z,"nig_4_0")
        tails = (cdf,cdf)
    games,coverage = load(path)
    seasons = iter((y,list(s)) for y,s in groupby(games,key=lambda r:r[0]))
    history = []
    out = {}
    def evaluate(p,y,weeks,source_names,_):
        year,season = next(seasons)
        base = p[:,0]
        x = np.log(base[:,0]/base[:,2])
        margin = np.array([r[-1] for r in season])
        np.testing.assert_array_equal(y,np.where(margin>0,0,np.where(margin==0,1,2)))
        if year>=2017:
            past,labels = map(np.concatenate,zip(*history))
            slope = past@labels/(past@past+1.)
            sd = np.sqrt(np.mean((labels-slope*past)**2))
            forecasts = [base]
            extra_tails=tails
            if season_tail_fit is not None:
                extra_tails,receipt=season_tail_fit((labels-slope*past)/sd)
            for lower,reflected in ((ndtr,ndtr),extra_tails):
                win = reflected((slope*x-.5)/sd)
                lose = lower((-.5-slope*x)/sd)
                decisive = (1-base[:,1])/(win+lose)
                forecasts.append(np.column_stack([decisive*win,base[:,1],decisive*lose]))
            forecasts.append((base+forecasts[-1])/2)
            arr = np.stack(forecasts,axis=1)
            assert np.all(arr>0) and np.allclose(arr.sum(axis=2),1)
            out[year] = dict(training=len(past),slope=slope,sd=sd,metrics=score_arrays(arr,y,weeks,names,16),
                intervals={names[j]+"_vs_"+names[i]:blocks(arr[:,[i,j]],y,weeks,16) for i,j in [(0,1),(0,2),(0,3),(1,2)]})
            if season_tail_fit is not None:
                out[year]["tail_fit"]=receipt
                out[year]["changed_from_normal"]=int(np.any(np.abs(arr[:,1]-arr[:,2])>1e-12,axis=1).sum())
        history.append((x,margin))
    run(games,first_scored=2012,scorer=evaluate)
    return dict(coverage=coverage,seasons=out)


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
