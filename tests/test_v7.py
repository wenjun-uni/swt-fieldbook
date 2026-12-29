"""End-to-end checks with synthetic leases. No employer or job-title shortcuts."""
from pathlib import Path
import tempfile
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import analyze_offer
import stress

OFFER="""Work and Travel USA
Employer: Example Harbor
Position: Dock Host
Location: Ocean City, MD
Hourly wage: $16
Average hours/week: 30
Pay frequency: Weekly
"""
LEASE="""Housing Option 1
Rent for the entire stay: $1,800 per person
First rent payment of $600 and a security deposit of $210 due upon arrival.
July 1: $600
August 1: $600
Estimated weekly cost: $1800
"""
PLAN=dict(weeks=12,trainingWeeks=0,pct=10,food=70,transport=10,other=20,
          upfront=1200,arrival=30,gear=35,departure=40,travel=25,refund=210,
          arrivalDate='2028-06-01',firstPayDay=14,payPeriod=1)


class WholeReport(unittest.TestCase):
    def run_report(self,body,budget=None):
        with tempfile.TemporaryDirectory() as work:
            p=Path(work)/'offer.txt'
            p.write_text(OFFER+'\f'+body,encoding='utf-8')
            return analyze_offer.create(p,{'budget':budget or {}})['report']

    def test_only_the_fixed_cost_survives(self):
        report=self.run_report(LEASE,PLAN)
        self.assertEqual(report['data']['seasonRent'],1800)
        self.assertNotIn('rent',report['data'])
        self.assertEqual(report['finance']['base']['net'],854)
        self.assertEqual(report['season']['rows'][0]['simulated'],854)
        self.assertEqual(report['season']['flows'][0]['payments'][0]['total'],810)
        self.assertEqual(report['finance']['thresholds']['maxRent'],2654)
        short=next(row for row in report['finance']['cases'] if row['code']=='shorter')
        self.assertEqual(short['totalCost'],4130)
        self.assertNotIn('个人周租',report['finance']['missing'])
        self.assertIn('整季租金',str(report['sections'][9]))

    def test_incomplete_schedule(self):
        report=self.run_report(LEASE.replace('July 1: $600',''),PLAN)
        self.assertEqual(report['season']['flows'],[])
        self.assertEqual(report['finance']['base']['net'],854)

    def test_incompatible_prices(self):
        report=self.run_report(LEASE.replace('cost: $1800','cost: $115'),PLAN)
        self.assertIsNone(report['finance']['base']['net'])
        self.assertNotIn('rent',report['data'])
        self.assertNotIn('seasonRent',report['data'])
        self.assertFalse(report['season']['flows'])

    def test_no_weekly_override(self):
        with self.assertRaisesRegex(ValueError,'逐周'):
            self.run_report(LEASE,dict(PLAN,rent=100))
        self.assertIsNone(stress.analyze(dict(PLAN,rate=16,hours=30,deposit=210,rent=100,seasonRent=1800))['base']['net'])

    def test_weekly_deposit_split(self):
        example="""Housing will cost approximately $149 per week per person.
Estimated Weekly Cost: $149
A security deposit will be required $385
$311 of the deposit will be returned after inspection.
$74 of the security deposit is a non-refundable
cleaning charge.
"""
        report=self.run_report(example)
        parts=report['lease']['depositTerms']
        self.assertEqual((parts['total'],parts['nonrefundable'],parts['refundCap']),(385,74,311))
        self.assertNotIn('refund',report['data'])
        self.assertEqual(report['data']['rent'],149)
        with self.assertRaisesRegex(ValueError,'退款'):
            self.run_report(example,dict(PLAN,refund=312))
        self.assertTrue(self.run_report(example.replace('311','321'))['lease']['depositTerms']['conflict'])

    def test_seasonal_deposit_floor(self):
        report=self.run_report(LEASE+'$45 of the deposit is non-refundable.\n',dict(PLAN,refund=None))
        self.assertEqual(report['season']['rows'][0]['simulated'],809)
        self.assertIsNone(report['finance']['base']['net'])

    def test_hours_kept_separate(self):
        report=self.run_report('You will average 28 hours per week.\nExpect 5 days a week; 5-7 hours per day.')
        self.assertTrue(any('正文平均' in check for check in report['review']['checks']))
        shift=next(t for t in report['review']['terms'] if t['key']=='scheduleRange')
        self.assertEqual((shift['value'],shift['high']),(25,35))
        self.assertEqual(report['data']['hours'],30)

    def test_waiver_and_explicit_installment_count(self):
        text="""Total rent for the season is $1800.
Security deposit of $200 is not required.
Rent in three equal installments of $600 on June 1, July 1 and August 1.
"""
        report=self.run_report(text,dict(PLAN,refund=0))
        self.assertEqual(report['data']['deposit'],0)
        self.assertEqual(report['season']['flows'][0]['payments'][-1]['date'],'2028-08-01')
        incomplete=self.run_report(text.replace('three equal','four equal'),dict(PLAN,refund=0))
        self.assertFalse(incomplete['season']['flows'])

    def test_weekly_deposit_timing_and_refund_condition(self):
        example="""Housing is $133 per week per person.
A $165 housing deposit will also be due upon arrival.
If you leave housing early, you will not be refunded your deposit.
"""
        r=self.run_report(example)
        self.assertEqual((r['lease']['deposit'],r['lease']['depositDue']),(165,'arrival'))
        self.assertTrue(any(t['key']=='refundRisk' for t in r['review']['terms']))
        self.assertIn('入住支付',str(r['sections'][5]['lines']))
        self.assertNotIn('refund',r['data'])
        self.assertEqual(r['data']['rent'],133)
