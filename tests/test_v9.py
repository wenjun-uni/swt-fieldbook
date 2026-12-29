"""Fictitious records. Test one raw file and the same file after documented review."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import analyze_offer
import portable_pdf
import season_path

OFFER="""Work and Travel USA
Employer: Example Inlet
Position: Server
Location: Whittier, AK
Hourly wage: $14
Average hours/week: >40
Pay frequency: Bi-Weekly
Eligible for tips: Yes
Overtime Rate: $21
Earliest Start Date: 05/01/2027
Latest Start Date: 06/15/2027
Earliest End Date: 09/01/2027
Latest End Date: 09/30/2027
You will receive at least 32 hours per week.
6 days on, 1 day off. First week of employment will focus on training.
Meals provided during shifts.
Supplies Cost: $60
Housing deducted from paycheck. Housing fee reimbursed as a bonus if entire season is completed at a high level of performance. This is not guaranteed.
Estimated Weekly Cost: $75
$150 housing deposit, refundable as long as you finish contract and leave the house clean and undamaged. There may be some
deduction for a small cleaning fee.
"""


def run(body=OFFER,review=None):
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'offer.txt'
        path.write_text(body,encoding='utf-8')
        return analyze_offer.create(path,review)


class TestSeasonPath(unittest.TestCase):
    def test_attachment_only(self):
        obj=run()
        report=obj['report']
        s=report['seasonPath']
        self.assertIsNone(obj['fields']['hours'])
        self.assertIsNone(report['finance']['base']['net'])
        self.assertEqual((s['start'],s['weeks']),('2027-06-10',12))
        self.assertEqual([c['gross'] for c in s['cases']],[5664,7080,8407.5])
        self.assertEqual([c['remaining'] for c in s['cases']],[3048.96,4323.36,5518.11])
        self.assertEqual([c['amount'] for c in s['cases'][1]['checks']],[858,894]+[930]*4)
        self.assertEqual([w['needs'] for w in s['wait']],[391.44,482.16,572.88])
        self.assertEqual([s['mealSaving'],s['bonusAfter'],s['extraPremium']],[311.04,810,50])
        self.assertEqual(s['cases'][1]['tipIncrease'],660)
        self.assertEqual([s['shock'],s['shockFood'],s['threshold'],s['step']],[2466.96,2226.96,31.7,159.3])
        self.assertEqual(len(report['sections'][13]['rows']),3)
        self.assertEqual(len(report['investigation']['topics']),11)
        json.dumps(obj,allow_nan=False)

    def test_shift_change_and_delay(self):
        r=run(review={'shiftHours':[9,7,6,6,6,6,0]})['report']['seasonPath']
        self.assertEqual(r['cases'][-1]['weekly'][4]['gross'],607.5)
        with self.assertRaises(ValueError):
            run(review={'shiftHours':[25,2,1,2,0,0,0]})
        a=run(review={'fields':{'rentTiming':'weekly'}})['report']['seasonPath']
        self.assertEqual(a['wait'][0]['needs'],541.44)
        self.assertEqual(a['cases'][1]['checks'][0]['amount'],1008)
        self.assertEqual(a['cases'][1]['remaining'],4323.36)

    def test_missing_non_guarantees(self):
        s=run(review={'fields':{'rent':None}})['report']['seasonPath']
        self.assertIsNone(s['cases'][0]['remaining'])
        self.assertNotIn('bonus',s)
        self.assertFalse(s['wait'])
        self.assertNotIn('threshold',s)
        s=run(review={'fields':{'earliestEnd':None}})['report']['seasonPath']
        self.assertFalse(s['cases'])

    def test_reviewed_costs_and_pay_period(self):
        period=dict(state='AK',start='2027-05-01',end='2027-10-01',minimum=16,cashMinimum=16,
                    daily=8,noCredit=True,url='https://example.org/rates',checked='2025-11-13',scope='虚构试算')
        r=run(review={'payCalendar':[period],'budget':{'gear':0,'food':90,'pct':0}})['report']
        self.assertEqual(r['earnings']['policy']['minimum'],16)
        s=r['seasonPath']
        self.assertEqual(s['cases'][1]['gross'],7680)
        self.assertEqual(s['cases'][1]['remaining'],5700)
        self.assertNotIn('mealSaving',s)
        self.assertEqual(s['wait'][0]['needs'],330)
        with self.assertRaises(ValueError):
            run(review={'payCalendar':[dict(period,state='CA')]})

    def test_no_invented_workweek(self):
        v,msg=season_path.period({},[dict(start='2027-06-06',end='2027-06-16')],None)
        self.assertEqual(v[1],1)
        self.assertIn('4 天',msg)
        self.assertIsNone(season_path.period({},[{},{}],None)[0])
        self.assertEqual(sum(map(season_path.cents,season_path.distribute(32,6))),3200)

    def test_pdf_unavailable_preserves_html(self):
        with tempfile.TemporaryDirectory() as d, patch.object(portable_pdf,'browser',return_value=None):
            self.assertFalse(portable_pdf.export('',Path(d))['ok'])
            self.assertFalse(list(Path(d).iterdir()))


    def test_reviewed_training_and_contract_take_priority(self):
        r=run(review={'fields':{'trainingWeeks':2,'trainingRate':16}})['report']
        self.assertEqual(r['seasonPath']['trainingWeeks'],2)
        self.assertEqual([w['gross'] for w in r['seasonPath']['cases'][1]['weekly'][:3]],[640,640,560])
        r=run(OFFER+'\nEmployment dates: 06/10/2027 to 09/01/2027',
              {'fields':{'start':'2027-07-01','end':'2027-08-25'}})['report']
        self.assertEqual(r['seasonPath']['weeks'],8)
        self.assertEqual(r['seasonPath']['cases'][1]['gross'],4800)
        r=run(review={'windows':{'onsite':['2027-07-01','2027-08-25']}})
        self.assertFalse(r['report']['seasonPath']['cases'])

    def test_partial_budget_and_extra_rent(self):
        r=run(review={'budget':{'minRentWeeks':16,'upfront':8000}})['report']['seasonPath']
        self.assertEqual(r['outsidePayroll'],300)
        self.assertEqual(r['extra'],8000)
        self.assertTrue(r['missingExtra'])
        self.assertNotIn('threshold',r)
        self.assertEqual(r['rent'],sum(row['held'] for row in r['cases'][0]['checks'])+r['outsidePayroll'])

    def test_numbers_in_public_venue_only(self):
        import investigate
        place=dict(employer='Example Cinemas 24 ( Anchorage, AK)',city='Anchorage',state='AK',role='Box Office-Sum27')
        self.assertEqual(investigate._identity(place)[:2],('Example Cinemas 24','Box Office'))
        for name in ('Example 123456','Room 22','ID 854','Visitor 7549','Code 125','Avenue 3 123'):
            self.assertFalse(investigate._identity(dict(place,employer=name))[0])
        r=run(OFFER.replace('Example Inlet','Example Cinemas 24'))['report']
        self.assertTrue(any('213#b_27' in l['url'] for l in r['sections'][12]['links']))
