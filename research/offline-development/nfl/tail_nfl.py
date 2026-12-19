"""Estimate excess-margin severity before each NFL scoring season."""
import json
import sys
from pathlib import Path
from margin_distribution import audit
from tail_splice import fit,cdf


def season_fit(residuals):
    u=1.
    anchor,scale,shape,n=fit(residuals,u)
    def law(z):
        return cdf(z,u,scale,shape,anchor)
    return (law,law),dict(threshold=u,earlier_exceedances=n,anchor=anchor,scale=scale,shape=shape)


if __name__=="__main__":
    names=["home_elo","normal_margin","spliced_gpd","half_spliced_home"]
    print(json.dumps(audit(Path(sys.argv[1]),names,season_tail_fit=season_fit),indent=2))
