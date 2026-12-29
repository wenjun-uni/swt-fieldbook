"""End-to-end amount and table reconciliation on fictitious, local offers."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import analyze_offer
import report_checks
import stress


HEAD = """Employer: Example Gallery
Position: Guide
Location: Ocean City, MD
Work dates  June 7, 2027 through August 29, 2027 (12 weeks)
Pay Rate: USD 16.00 per paid hour. This is a non-tipped position.
Average Hours/Week: 32 expected. No minimum hours are guaranteed.
For planning, a slow week may have 24 paid hours and a busy week may have 44.
Overtime is not guaranteed. Hours worked above 40 in one Monday-Sunday workweek
are paid at 1.5 times the base rate.
Pay is issued every two weeks. The first paycheck is due Friday, June 25, 2027.
"""
LEASE = """
Staff housing agreement
Total rent is USD 1,680 per person.
The three payments below cover that total.
June 7, 2027   USD 560 on arrival (week 1)
June 28, 2027  USD 560 at the start of week 4
July 26, 2027  USD 560 at the start of week 8
A separate refundable deposit of USD 250 is due at check-in on June 7.
The employer will pay a separate USD 240 housing rebate with the final paycheck
only if you work through August 29 and pay all three installments on time.
"""


def report(body=HEAD+LEASE,ctx=None):
    with tempfile.TemporaryDirectory() as root:
        offer=Path(root)/'offer.txt'
        offer.write_text(body,encoding='utf-8')
        return analyze_offer.create(offer,ctx)['report']


class CrossCheck(unittest.TestCase):
    def test_training_range_and_mixed_grocery_duties(self):
        r=report(HEAD.replace('Position: Guide','Position: Grocery Store Clerk').replace(
            'every two weeks','weekly')+"""
During the first two weeks of training you should expect to have 15-20 hours per week.
Service Clerk/Cashier
Lift and load bags into shopping carts.
Deli Clerk
Take orders and serve customers at the deli counter.
Produce Clerk
Stock shelves and prepare food.
Estimated Weekly Cost: USD 125
""")
        self.assertIn('超市',r['review']['role'])
        self.assertNotIn('luggage',{t['code'] for t in r['review']['activities']})
        self.assertIn('熟食、果蔬',''.join(r['sections'][3]['lines']))
        self.assertNotIn('培训周数 待核',''.join(r['sections'][3]['lines']))
        self.assertNotIn('桌区',str(r['sections'][13]['rows']))
        self.assertTrue(r['seasonPath']['cases'])
        self.assertFalse(any(c['checks'] for c in r['seasonPath']['cases']))
        self.assertEqual(r['crossCheck']['earlyCash']['trainingTotal'],[480,640])

    def test_cafe_support_not_table_service(self):
        r=report(HEAD.replace('Position: Guide','Position: Café Support Staff / Barista')+
                 'Wash dishes. Clean restrooms. Load bags to trash disposal areas.')
        self.assertIn('咖啡店',r['review']['role'])
        self.assertNotIn('桌区',str(r['sections'][13]['rows']))
        self.assertNotIn('luggage',{t['code'] for t in r['review']['activities']})

    def test_busy_week_and_rent(self):
        r=report()
        rows=r['crossCheck']['cases']
        self.assertEqual([(c['hours'],c['weekly'],c['gross'],c['afterRent']) for c in rows],
                         [(24,384,4608,2928),(32,512,6144,4464),(44,736,8832,7152)])
        self.assertEqual(rows[-1]['premium'],384)
        self.assertIn(['12 周','44','$8,832.00'],[row[:3] for row in r['sections'][8]['rows']])
        self.assertNotIn('$8,448.00',analyze_offer.render(r))
        self.assertEqual(r['crossCheck']['rents'][0],
                         dict(option=1,count=3,sum=1680,total=1680,complete=True,beforeFirst=810))
        flow=r['season']['flows'][0]
        self.assertEqual(len(flow['payments']),3)
        self.assertEqual([w['amount'] for w in flow['payroll']],[921.6]*6)
        self.assertTrue(r['crossCheck']['facts']['rebateConditional'])

    def test_missing_payment(self):
        body=(HEAD+LEASE).replace('July 26, 2027  USD 560 at the start of week 8','')
        r=report(body)
        self.assertFalse(r['crossCheck']['rents'][0]['complete'])
        self.assertFalse(r['season']['flows'])
        self.assertTrue(any('付款表' in t and '$560.00' in t for t in r['sections'][0]['lines']))

    def test_detect_inconsistent_tables(self):
        for change in (
            lambda r:r['sections'][8]['rows'][-1].__setitem__(2,'$8,448.00'),
            lambda r:r['sections'][5]['rows'].pop(-2),
            lambda r:r['seasonPath']['cases'][-1]['weekly'][0].update(premium=0),
            lambda r:r['season']['flows'][0]['payments'][0].update(total=560),
            lambda r:r['crossCheck']['cases'][0].update(weekly=400)):
            r=report()
            change(r)
            with self.assertRaises(ValueError):
                report_checks.audit(r)

    def test_conditional_only_when_confirmed(self):
        r=report(HEAD.replace('1.5 times','twice')+LEASE)
        self.assertFalse(r['data'].get('applyWeeklyOT'))
        r=report(HEAD.replace('non-tipped','tipped')+LEASE)
        self.assertFalse(r['data'].get('applyWeeklyOT'))

    def test_budget_training_and_overtime_break_even(self):
        budget=dict(hours=44,rate=16,applyWeeklyOT=True,weeks=12,trainingWeeks=1,trainingHours=24,
                    pct=0,seasonRent=1680,upfront=6800,deposit=0,food=0,transport=0,other=0,
                    arrival=0,departure=0,travel=0,gear=0,target=264)
        x=stress.analyze(budget)
        self.assertEqual(x['base']['gross'],8480)
        self.assertEqual(x['thresholds']['breakEven'],44)
        self.assertEqual(x['thresholds']['targetHours'],45)
        self.assertEqual(x['thresholds']['hourImpact'],264)
        self.assertLess(stress.analyze(dict(budget,hours=43.99))['base']['net'],0)
        self.assertEqual(stress.analyze(dict(budget,hours=45))['base']['net'],264)
        self.assertEqual(next(c['gross'] for c in x['cases'] if c['code']=='unpaid'),7744)

    def test_minimum_term_and_bracket(self):
        r=report(HEAD+"""
Housing
Weekly average price varies from $180 to $210 per week with 14 weeks, as a minimum length of stay.
Estimated Weekly Cost: USD 210.00
""")
        band=r['crossCheck']['rentBand']
        self.assertEqual(band['minimumRent'],[2520,2940])
        self.assertEqual(band['billed'],14)
        self.assertEqual(band['balances'][1],[3204,3624])


if __name__=='__main__':
    unittest.main()
