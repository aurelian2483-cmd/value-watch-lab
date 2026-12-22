"""Freeze the earlier-window win and top-four weights before replaying later races."""
import json
import sys
from pathlib import Path
from finish_pool import replay


if __name__=="__main__":
    path = Path(sys.argv[1])
    fit = replay(path,True,export_fit=True)
    report = replay(path,False,freeze=fit)
    print(json.dumps(dict(earlier_fit=fit,later=report),indent=2,allow_nan=False))
