"""Offer stress cases. All prices and schedules are illustrative inputs."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'swt-fieldbook' / 'scripts'))
import stress


CEDAR = dict(rate=15, hours=32, hoursLow=25, hoursHigh=50, weekly=448,
             trainingHours=25, trainingWeeks=1, tips=False, weeks=12,
             rent=84, rentTiming='payroll', payPeriod=2, firstPayDay=21,
             food=80, transport=0, other=25, upfront=2500, arrival=100,
             gear=75, departure=100, travel=0, deposit=0, pct=10, target=1000)


def run_case(**kw):
    return stress.analyze(dict(CEDAR, **kw))


def indexed(**kw):
    return {x['code']: x for x in run_case(**kw)['cases']}


class StressTest(unittest.TestCase):
    def test_reference(self):
        result = run_case()
        json.dumps(result, allow_nan=False)
        self.assertEqual(result['missing'], [])
        base = result['base']
        expected = dict(hours=377, gross=5655, after=5089.5, net=46.5, totalCost=5043,
                        weeklyGross=480, reserve=2990, peak=2990, first=21, back=91)
        for key, value in expected.items():
            self.assertEqual(base[key], value, key)
        self.assertIsNone(base['gap'])
        self.assertEqual(run_case(cash=2800)['base']['gap'], 190)

    def test_thresholds(self):
        thresholds = run_case()['thresholds']
        expected = dict(breakEven=31.69, targetHours=38.43, hourImpact=148.5,
                        maxRent=87.87, maxUpfront=2546.50, allWeeksBreakEven=31.13)
        for key, value in expected.items():
            self.assertEqual(thresholds[key], value, key)
        for time, goal in [(31.69, 0), (38.43, 1000)]:
            self.assertGreaterEqual(run_case(hours=time)['base']['net'], goal)
            self.assertLess(run_case(hours=round(time-.01, 2))['base']['net'], goal)
        self.assertLess(run_case(rent=87.88)['base']['net'], 0)
        self.assertIsNone(run_case(upfront=5000)['thresholds']['maxRent'])
        self.assertIsNone(run_case(target=None)['thresholds']['targetHours'])

    def test_sensitivity_independent(self):
        cases = indexed()
        expected = dict(low=-993, base=46.5, high=2719.5, quoted=-270.3,
                        shorter=-439.5, longer=532.5, unpaid=-385.5,
                        food=-193.5, transport=-193.5, trip=-453.5,
                        tax=-236.25, delay=46.5)
        for key, value in expected.items():
            self.assertEqual(cases[key]['net'], value, key)
        self.assertEqual(cases['delay']['reserve'], 3095)
        self.assertEqual(cases['unpaid']['hours'], 345)
        self.assertIsNone(cases['quoted']['hours'])
        self.assertIsNone(cases['quoted']['reserve'])
        self.assertEqual(indexed(low=28)['low']['hours'], 333)
        self.assertNotIn('quoted', indexed(weekly=480))

    def test_unknown_payment_dates(self):
        for kw in [dict(firstPayDay=None), dict(payPeriod=None), dict(rentTiming=None),
                   dict(firstPayDay=8), dict(deposit=200, refund=200, refundDay=None)]:
            with self.subTest(kw=kw):
                r = run_case(**kw)
                self.assertEqual(r['base']['net'], 46.5)
                for row in [r['base']] + r['cases']:
                    if row['code'] == 'lostDeposit' and 'refundDay' in kw:
                        self.assertEqual(row['reserve'], 3190)
                        continue  # No refund in this scenario, so no date required.
                    for field in ('reserve','peak','first','back','gap','peakGap'):
                        self.assertIsNone(row[field], (row['code'],field))

    def test_timing_minimum_rent_and_deposit(self):
        self.assertEqual(run_case(rentTiming='weekly')['base']['reserve'], 3242)
        self.assertEqual(indexed(minRentWeeks=12)['shorter']['net'], -607.5)
        cases = indexed(deposit=200, refund=200, refundDay=120)
        self.assertEqual(cases['base']['reserve'], 3190)
        self.assertEqual(cases['base']['back'], 120)
        self.assertEqual(cases['lostDeposit']['net'], -153.5)
        self.assertIsNone(cases['lostDeposit']['back'])

    def test_no_implied_income(self):
        for tips in (True, None):
            self.assertNotIn('quoted', indexed(tips=tips))
            self.assertEqual(run_case(tips=tips, premium=100, side_pay=[[1, 100]])['base']['net'], 46.5)
        self.assertIsNone(run_case(tips='included')['base']['gross'])

    def test_partial_and_invalid(self):
        self.assertIsNone(stress.analyze({})['base']['net'])
        self.assertIsNone(stress.analyze(dict.fromkeys(CEDAR))['base']['reserve'])
        for kw in (dict(food=None), dict(transport=None), dict(deposit=200), dict(refund=20),
                   dict(rate=True), dict(trainingHours=None), dict(trainingWeeks=None),
                   dict(upfront=float('nan')), dict(pct=100), dict(minRentWeeks=-1)):
            with self.subTest(kw=kw):
                r = run_case(**kw)
                self.assertTrue(r['missing'])
                self.assertIsNone(r['base']['net'])
                self.assertIsNone(r['thresholds']['breakEven'])
        self.assertEqual(run_case(food=None)['base']['gross'], 5655)
        self.assertIsNone(run_case(pct=None)['base']['after'])

    def test_short_windows_and_zero_hours(self):
        self.assertNotIn('unpaid', indexed(weeks=1, trainingWeeks=0))
        self.assertIsNone(run_case(weeks=1)['thresholds']['breakEven'])
        self.assertEqual(run_case(trainingWeeks=0, trainingHours=None)['base']['hours'], 384)
        base = run_case(trainingWeeks=0, hours=0)['base']
        self.assertEqual(base['net'], -5043)
        self.assertIsNone(base['first'])
        self.assertIsNone(base['reserve'])


if __name__ == '__main__':
    unittest.main()
