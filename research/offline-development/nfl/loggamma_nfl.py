"""Evaluate a fixed left-skew home-margin law with Elo tie probabilities."""
import json
import sys
from pathlib import Path
from margin_distribution import audit
from loggamma_margin import probability

if __name__=="__main__":
    names = ["home_elo","normal_margin","left_8_margin","half_left_8_home"]
    tails = (lambda z:probability(z,"left_8"),lambda z:probability(z,"right_8"))
    print(json.dumps(audit(Path(sys.argv[1]),names,tails),indent=2))
