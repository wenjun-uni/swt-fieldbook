"""End-to-end, fictitious offers. No names or files from trial participants."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import analyze_offer
import earnings
import wage_reference

BASE="""Work and Travel USA
Employer: Example Pier
Position: Snack Stand Assistant
Location: Rehoboth Beach, DE
Hourly wage: $10
Average hours/week: 32
Pay frequency: Bi-Weekly
Eligible for tips: Yes
Tips average $50 per shift.
5-6 days per week.
Overtime rate: $15
"""
ROOM="""Housing cost is $2800 for the season with payments being made at $250 a week for the first 13 weeks.
The host company will pay for your first week's rent ($250), so participants would only be responsible for 12 weeks of rent @$250 per week.
For a program 16 weeks long this would mean paying equal to $175 per week.
A $500 housing deposit is due upon arrival.
Estimated weekly cost: $175
"""

def read(body,ctx=None):
    with tempfile.TemporaryDirectory() as work:
        f=Path(work)/'offer.txt'
        f.write_text(body,encoding='utf8')
        return analyze_offer.create(f,ctx)['report']


class Combined(unittest.TestCase):
    def test_disputed_numbers_are_alternatives(self):
        r=read(BASE+'\f'+ROOM,{'assumptions':{'food':82.53}})
        x=r['comparison']
        self.assertEqual([o['value'] for o in x['rents']],[3000,2800,2550])
        self.assertEqual([t['needs'] for t in x['wait']],[915.06,1247.59,1580.12])
        self.assertEqual(x['wait'][0]['fronted'],1165.06)
        self.assertEqual(x['wait'][0]['payrollOnly'],665.06)
        self.assertEqual(x['examples'][2]['remaining'],[3887.52,4087.52,4337.52])
        self.assertEqual(r['earnings']['overtime']['exampleCash'],17.5)
        self.assertIsNone(r['finance']['base']['net'])
        self.assertFalse(set(r['data']) & {'seasonRent','rent'})
        self.assertEqual(len(r['sections'][13]['rows']),3)
        json.dumps(r,allow_nan=False)

    def test_independent_payment_period(self):
        offer="""Work and Travel USA
Employer: Example Wharf
Position: Luggage Handler / Concierge
Location: Northeast Harbor, ME
Hourly wage: $15.70
Average hours/week: 32
Pay frequency: Weekly
Eligible for tips: No
Luggage attendants may receive some tips. Concierge is a non-tipped position.
Overtime Rate: $23.55
Workers may receive a new job offer.\fHousing Option A
Rent is deducted biweekly from paychecks ($300 every two weeks). No deposit is collected.
Estimated weekly cost: $150"""
        r=read(offer)
        self.assertEqual(r['data']['deposit'],0)
        self.assertEqual(r['data']['payPeriod'],1)
        self.assertEqual(r['lease']['cycle']['weeks'],2)
        self.assertEqual(r['comparison']['checkPair']['deductedAfter'],152.16)
        self.assertNotIn('rentTiming',r['data'])
        self.assertTrue(any(t['code']=='tip_mixed' for t in r['earnings']['warnings']))
        self.assertFalse(r['earnings']['rows'])
        self.assertEqual(r['earnings']['overtime']['cash45'],745.75)
        self.assertIn('重发 Offer',str(r['sections'][0]))
        wrong=read(offer.replace('$300','$330'))
        self.assertTrue(wrong['lease']['suppressWeekly'])
        self.assertNotIn('checkPair',wrong['comparison'])

    def test_two_purposes_two_deposits(self):
        r=read(BASE+'\fThere is a $100 refundable uniform deposit.\fHousing is $189 per person per week. Security deposit is $100.\nEstimated weekly cost: $189',{'assumptions':{'food':105}})
        self.assertEqual(r['comparison']['bothDeposits'],200)
        self.assertEqual(r['data']['deposit'],100)
        self.assertIn('$788.00',str(r['sections'][8]))

    def test_current_sources_do_not_cross_states(self):
        src=wage_reference.lookup('DE')
        src.update(minimum=16)
        r=read(BASE,{'wageCheck':src})
        self.assertEqual(r['earnings']['rows'][1]['gross'],512)
        self.assertEqual(wage_reference.for_season('ME',2027)['minimum'],15.70)
        for k,v in [('noCredit',True),('url','javascript:alert(1)'),('state','CA'),('cashMinimum',17)]:
            with self.assertRaises(ValueError):
                read(BASE,{'wageCheck':dict(src,**{k:v})})

    def test_blended_and_distinct_pay(self):
        r=read(BASE.replace('wage: $10','wage: $10 including tips'))
        self.assertFalse(r['earnings']['rows'])
        self.assertNotIn('rate',r['data'])
        r=read(BASE+'Estimated weekly wages including tips: $600')
        self.assertEqual(r['earnings']['rows'][2]['gross'],570)
        self.assertEqual(r['data']['rate'],10)
        r=earnings.analyze('Tips $3 per hour',dict(rate=10,hours=32,tips=True),{},[],wage_reference.lookup('MA'))
        self.assertFalse(any(x['tips'] for x in r['rows']))

    def test_mixed_units_and_rounding(self):
        r=read(BASE.replace('$10','$10.33').replace('32','31.5').replace('$50 per shift','$3.13/hour'))
        for x in r['earnings']['rows']:
            self.assertAlmostEqual(x['cash']+(x['tips'] or 0)+(x['topUp'] or 0),x['gross'])

    def test_offer_hours_over_forty(self):
        r=read(BASE.replace('32','43'))
        self.assertEqual(r['earnings']['atHours'],dict(hours=43,extra=3,cash=452.50,premium=22.50,statedCash=445))
        self.assertEqual(r['finance']['base']['weeklyGross'],430)
        x=earnings.analyze('No overtime available',dict(rate=19,hours=42),{},[])
        self.assertTrue(any(i['code']=='ot_hours' for i in x['warnings']))

    def test_weekly_friday_rent_is_not_biweekly(self):
        r=read(BASE+'\nBy check. (Every two weeks) Student must pay rent every Friday, cost is $125 per week.\nEstimated weekly cost: $125')
        self.assertEqual(r['data']['rent'],125)
        self.assertFalse(r['lease'].get('cycle'))
