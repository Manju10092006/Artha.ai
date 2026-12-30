import unittest
from backend.analysis import parse
class AggregatePrecisionTests(unittest.TestCase):
    def dataset(self, order):
        rows = {'positive': ['999999999999999'] * 10000, 'negative': ['-999999999999999'] * 10000, 'tiny': ['0.0000000001']}
        return parse(("Amount,Region\n"+"\n".join(v+",East" for key in order for v in rows[key])+"\n").encode())
    def test_ledger_sum_cancellation(self):
        ds=self.dataset(['positive','tiny','negative'])
        self.assertEqual(ds.analyze(plan={'op':'sum','measure':'Amount'})['points'][0]['value'],1e-10)
    def test_order_independent_sum(self):
        a=self.dataset(['positive','tiny','negative'])
        b=self.dataset(['positive','negative','tiny'])
        plan={'op':'sum','measure':'Amount','group':'Region'}
        self.assertEqual(a.analyze(plan=plan)['points'],b.analyze(plan=plan)['points'])
        self.assertEqual(a.analyze(plan=plan)['points'][0]['value'],1e-10)
    def test_profile_and_ledger_mean_agree(self):
        ds=self.dataset(['positive','tiny','negative'])
        expected=1e-10/20001
        self.assertAlmostEqual(ds.analyze(plan={'op':'mean','measure':'Amount'})['points'][0]['value'],expected,places=27)
        self.assertAlmostEqual(ds.profile()['columns'][0]['mean'],expected,places=27)
    def test_usual_signed_decimal_control(self):
        ds=parse(b"Amount,Region\n2.5,East\n-0.25,East\n0.75,West\n")
        self.assertEqual(ds.analyze(plan={'op':'sum','measure':'Amount'})['points'][0]['value'],3)
        self.assertEqual(ds.profile()['columns'][0]['mean'],1)
