"""Synthetic fixed-term and dated-payment cases. No external files or network."""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'swt-fieldbook' / 'scripts'))
import season


def option(final='06-07'):
    return dict(total=500, complete=True, payments=[
        dict(due='arrival', amount=200), dict(due=final, amount=300)])


class SeasonTest(unittest.TestCase):
    def setUp(self):
        self.lease = dict(mode='season', total=500, deposit=100, depositDue='arrival',
                          options=[option(), option('06-08')])
        self.fields = dict(start='2028-06-01', end='2028-06-21', payPeriod=1,
                           rate=15, hours=30, weekly=900, rent=500, deposit=100)

    def run_case(self, data=None, **extra):
        return season.analyze(self.lease, self.fields, data or {}, **extra)

    def test_same_day_expense_first_and_two_alternative_dates(self):
        before = copy.deepcopy((self.lease,self.fields))
        r = self.run_case(food=70, terms=[dict(key='gear', op='=', unit='USD', value=20)])
        self.assertEqual(before, (self.lease,self.fields))
        json.dumps(r, allow_nan=False)
        self.assertEqual(r['rows'][0], dict(weeks=3, hours=30, gross=1350, gear=20, rent=500,
                                           food=210, remaining=620, simulated=485))
        self.assertEqual([f['firstDay'] for f in r['flows']], [7,14,21]*2)
        a,b = r['flows'][::3]
        self.assertEqual((a['peak'],a['beforeFirst'],a['peakDate']), (690,690,'2028-06-07'))
        self.assertEqual((b['peak'],b['beforeFirst'],b['peakDate']), (390,390,'2028-06-07'))
        self.assertEqual(sum(p['total'] for p in b['payments']), 600)

    def test_unknown_or_contradictory_schedule_does_not_cross_fill(self):
        for due in ('02-31', 'unknown', None):
            self.lease['options'][0] = option(due)
            self.assertEqual([f['option'] for f in self.run_case()['flows']], [2]*3)
        self.lease['options'][0] = option()
        self.lease['options'][0]['payments'][0]['amount'] = 199
        self.lease['options'][1]['complete'] = False
        r = self.run_case()
        self.assertFalse(r['flows'])
        self.assertIsNone(r['rows'][0]['food'])
        self.assertIn('每周餐费', str(r['lines'][9]))

    def test_deposit_conflict_and_alternative_due_dates(self):
        r = self.run_case({'deposit':200})
        self.assertFalse(r['flows'])
        self.assertIn('不一致', str(r['lines'][1]))
        self.lease['options'] = [option(), option()]
        for opt, due in zip(self.lease['options'], ('arrival', '06-08')):
            opt.update(deposit=100, depositDue=due)
        a,b = self.run_case({'firstPayDay':7})['flows']
        self.assertEqual((a['peak'],b['peak']), (600,500))
        self.assertEqual(a['payments'][0]['deposit'],100)
        self.assertEqual(b['payments'][0]['deposit'],0)

    def test_training_and_no_wage_double_count(self):
        self.fields.update(trainingWeeks=1, trainingRate=12,trainingHours=10)
        r = self.run_case()
        self.assertEqual(r['rows'][0]['gross'], 120+450*2)
        self.fields['trainingHours'] = None
        self.assertFalse(self.run_case()['rows'])

    def test_no_fixed_price_or_no_base_wage(self):
        self.assertFalse(self.run_case({'tips':'included'})['rows'])
        for mode in ('conflict', 'weekly', 'none', 'other'):
            self.lease['mode'] = mode
            self.assertFalse(self.run_case()['rows'])

    def test_biweekly_partial_refund_and_overrides(self):
        r = self.run_case(dict(payPeriod=2, food=35, pct=0, refund=50, cash=400), food=70)
        self.assertEqual([f['firstDay'] for f in r['flows']], [14,21]*2)
        self.assertEqual(r['rows'][0]['simulated'], 695)
        self.assertEqual(r['flows'][0]['gap'], 270)
        self.assertEqual(len(self.run_case(dict(firstPayDay=8))['flows']), 2)

    def test_paired_calendar_and_no_cross_group(self):
        windows = [dict(start='2028-06-01', end='2028-06-14'),
                   dict(start='2028-08-01', end='2028-08-28')]
        r = self.run_case(windows=windows)
        self.assertEqual(r['weeks'], [2,4])
        self.assertEqual(r['flows'][0]['weeks'], 2)

    def test_prearrival_and_cross_year(self):
        self.lease.update(depositDue='2028-12-20',options=[option('01-02')])
        r = self.run_case(dict(arrivalDate='2028-12-30', weeks=3))
        self.assertEqual([p['date'] for p in r['flows'][0]['payments']],
                         ['2028-12-20','2028-12-30','2029-01-02'])
        self.lease.update(depositDue='unknown')
        self.assertFalse(self.run_case()['flows'])


if __name__ == '__main__':
    unittest.main()
