import unittest
from deuce_returns import parse


class DeuceTests(unittest.TestCase):
    def test_reconciled_repeated_deuce(self):
        scores=[("15","0"),("15","15"),("30","15"),("30","30"),("40","30"),("40","40"),("AD","40"),("40","40"),("40","AD"),("0","0")]
        winners=[1,2,1,2,1,2,1,2,2,2]
        rows=[dict(PointNumber=str(i+1),PointWinner=str(w),PointServer="1",GameWinner="2" if i==9 else "0",
            P1Score=s[0],P2Score=s[1]) for i,(w,s) in enumerate(zip(winners,scores))]
        self.assertEqual(parse(rows),("observed_deuce",1))
        self.assertEqual(parse(rows[:8])[0],"terminal_mismatch")
        rows[5]["P1Score"]="30"
        self.assertEqual(parse(rows)[0],"score_mismatch")
