import unittest
import numpy as np
from opponent_strength import forecast

class TimeOrder(unittest.TestCase):
    def test_same_day_scores_and_labels_are_invisible_to_all_candidates(self):
        fixtures=[]
        reference={}
        for i in range(1,11):
            day=f"2021-01-{i:02}"
            for h,a in [("A","B"),("C","D")]:
                game=dict(date=day,team1=h,team2=a,score={"ft":[1,1]})
                fixtures.append(game)
                if i>=6:
                    reference[f"{day}|{h}|{a}"]={"p":[.4,.3,.3],"y":1}
        _,before=forecast(fixtures,reference,[])
        fixtures[-4]["score"]["ft"]=[6,0]
        reference["2021-01-09|A|B"]["y"]=0
        _,after=forecast(fixtures,reference,[])
        for b,a in zip(before,after):
            if b[0][:10]<="2021-01-09":
                np.testing.assert_array_equal(b[1],a[1])
        self.assertFalse(np.allclose(before[-2][1][1],after[-2][1][1]))
