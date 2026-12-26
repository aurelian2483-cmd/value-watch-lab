"""Transport the same earlier-loss pooling rule to tennis and NFL controls."""
import json
import sys
from pathlib import Path
import numpy as np
from simplex_pool import train,realized
from nfl import replay_nfl
from nov27_sensitivity import blocks
from replay import score_arrays
sys.path.insert(0,str(Path(__file__).parent/"tennis"))
from bayes_patterns import laws
from service_order import edition_table


def tennis(folder):
    past,history,out=np.zeros(16),[],{}
    for year in range(2011,2015):
        models,_=laws(past)
        w,record=train(history,4)
        table,_,_=edition_table(folder,year)
        counts=table.sum(axis=0)
        if year>2011:
            p=np.vstack([models[0],models.mean(axis=0),w@models])
            losses=-table@np.log(p).T
            totals=losses.sum(axis=0)
            ix=np.random.default_rng(2612+year).integers(len(table),size=(20000,len(table)))
            draws=losses[ix].sum(axis=1)
            freq=counts/counts.sum()
            out[year]=dict(fit=record,eligible=int(counts.sum()),matches=len(table),
                metrics=[dict(loss=loss/counts.sum(),brier=1+q@q-2*q@freq,bias=(q-freq).tolist()) for loss,q in zip(totals,p)],
                comparisons={f"{j}_vs_{i}":dict(gain=100*(1-totals[j]/totals[i]),
                    interval=np.quantile(100*(1-draws[:,j]/draws[:,i]),[.025/9,1-.025/9]).tolist()) for i,j in [(0,1),(0,2),(1,2)]})
            history.append(np.repeat(models.T,counts.astype(int),axis=0))
        past+=counts
    return out


def nfl(path):
    games,_=replay_nfl.load(path)
    years=iter(sorted({g[0] for g in games}))
    out,history={},[]
    refs=json.loads((Path(__file__).parent/"nfl/results.json").read_text())["development"]
    def observe(p,y,weeks,names,_):
        year=next(years)
        members=p[:,:3]
        if year>=2017:
            w,record=train(history,3)
            arr=np.stack([members[:,0],members.mean(axis=1),np.einsum("ijk,j->ik",members,w)],axis=1)
            arr=np.concatenate([arr,members[:,1:]],axis=1)
            metrics=score_arrays(arr,y,weeks,["home_elo","equal","earlier_pool","no_home_advantage","margin_elo"],20)
            assert abs(metrics[0]["loss"]-refs[str(year)]["models"][0]["loss"])<1e-12
            out[year]=dict(fit=record,metrics=metrics,intervals={f"{j}_vs_{i}":blocks(arr[:,[i,j]],y,weeks,20)
                for i,j in [(0,1),(0,2),(1,2),(3,2),(4,2)]})
        history.append(realized(members,y))
    replay_nfl.run(games,first_scored=2012,scorer=observe)
    return out


if __name__=="__main__":
    folder=Path(sys.argv[1])
    print(json.dumps(dict(tennis=tennis(folder/"wimbledon"),nfl=nfl(folder/"nfl.csv")),indent=2,allow_nan=False))
