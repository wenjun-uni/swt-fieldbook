"""Single-workweek illustrations never change salary or a season budget."""
import json
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import earnings

RULE = dict(minimum=15,cashMinimum=3,noCredit=False)


def trial(text,policy=RULE,**kwargs):
    return earnings.analyze(text,dict(rate=10,hours=32,tips=True,**kwargs),{},[],policy)


class Earnings(unittest.TestCase):
    def test_counter_schedule(self):
        r=trial('Scheduled 5–6 days a week.\fPay rate $10 + tips.\n'
                'Tips can average $50.00+ Per shift, but tips are not guaranteed.',
                overtimeRate=15, overtimeAvailable=True)
        self.assertEqual(r['shiftRange'],[5,6])
        self.assertEqual(r['shiftBasis'],'day')
        self.assertEqual(r['quotes'],[dict(page=2,low=50,high=None,unit='shift',op='>=')])
        self.assertEqual([x['gross'] for x in r['rows']],[320,480,570,620])
        self.assertEqual([x['topUp'] for x in r['rows']],[None,160,0,0])
        self.assertEqual(r['overtime'],dict(listed=15,regular=15,credit=5,exampleCash=17.5,
                                            difference=2.5,cash45=487.5))
        json.dumps(r,allow_nan=False)

    def test_hourly_range_and_partial_gap(self):
        r=trial('Tips range from $2 to $7 per hour.',pct=5)
        self.assertEqual([x['tips'] for x in r['rows']],[None,0,64,224])
        self.assertEqual([x['topUp'] for x in r['rows']],[None,160,96,0])
        self.assertEqual(r['rows'][-1]['after'],516.80)

    def test_day_week_and_reverse(self):
        for text,expected in [
                ('4 days/week. Tips $30 a day',120),
                ('Up to $8 per hour in tips',256),
                ('Gratuities average $100 weekly',100),
                ('Tips $90 per week',90),
                ('3 shifts/week. $80/shift in tips',240)]:
            with self.subTest(text=text):
                self.assertEqual(trial(text)['rows'][-1]['tips'],expected)

    def test_no_conversion_without_matching_units(self):
        for text in ['Tips $5', 'Tips $50 per shift', 'Open 7 days per week. Tips $25/day',
                     '3 shifts/week. Tips $80/day', '3 shifts/week. 6 shifts/week. Tips $80/shift',
                     'Tips $45/month', 'Tip credit $5 per hour', 'Hourly rate $12 + tips',
                     'Hourly pay $12 per hour plus tips', 'Tips $5/hr\fTips $6/hr',
                     'Tips $5/hr\fNo tips allowed', 'Tips $4/hr. Tips are shared.',
                     'Service charge. Tips $7/hr', 'Other roles earn $8/hr in tips',
                     'Bartenders earn $5/hr in tips.']:
            with self.subTest(text=text):
                self.assertFalse(any(x['tips'] for x in trial(text)['rows']))

    def test_included_total(self):
        for text in ['Wage $25 per hour including tips','Pay rate $20 with tips',
                     'Tips included. Tips $5/hour']:
            self.assertFalse(trial(text, overtimeRate=15)['rows'])
        r=trial('Estimated weekly wages including tips: $500\nBase wage $10 + tips.\nTips $4/hour')
        self.assertEqual(r['rows'][-1]['tips'],128)

    def test_policy_or_ot_conflicts(self):
        for policy in [None,dict(minimum=15,noCredit=True),dict(minimum=15,cashMinimum=11)]:
            self.assertFalse(trial('Tips $8/hr',policy,overtimeRate=15)['overtime'])
        self.assertFalse(trial('No overtime available',overtimeRate=15)['overtime'])
        self.assertFalse(trial('OT rate $20\fOT rate $22')['overtime'])
        self.assertFalse(trial('OT rate $20. Other roles earn $8/hr in tips')['overtime'])
        self.assertEqual(trial('Tips $7/hour',None)['rows'][-1]['gross'],544)

    def test_role_and_availability(self):
        self.assertEqual(trial('Cashiers earn $8/hour in tips',role='Cashier')['rows'][-1]['tips'],256)
        self.assertFalse(any(x['tips'] for x in trial('Tips $8/hour for servers',role='Cashier')['rows']))
        for body in ['OT rate $20 for bartenders', 'Bartenders OT rate $20']:
            self.assertFalse(trial(body,role='Cashier')['overtime'])
        r=trial('OT rate $20',overtimeAvailable=False)
        self.assertFalse(r['overtime'])
        self.assertNotIn('ot_conflict',[w['code'] for w in r['warnings']])

    def test_no_credit_state(self):
        rule=dict(minimum=15,cashMinimum=15,noCredit=True)
        under=trial('Tips $8/hour',rule,overtimeAvailable=True)
        self.assertIn('cash_floor',[w['code'] for w in under['warnings']])
        self.assertFalse(under['overtime'])
        at=earnings.analyze('Tips $8/hour',dict(rate=15,hours=32,tips=True,overtimeAvailable=True),{},[],rule)
        self.assertEqual(at['overtime']['credit'],0)
        self.assertEqual(at['rows'][-1]['gross'],736)

    def test_untipped_straight_time(self):
        r=earnings.analyze('No tips. OT rate: $27',dict(rate=18,hours=35,tips=False),{},[],RULE)
        self.assertEqual(r['overtime']['exampleCash'],27)
        self.assertEqual(r['overtime']['credit'],0)
        self.assertEqual(r['rows'],[])

    def test_refuse_to_infer_hours(self):
        for hours in [None,41]:
            self.assertFalse(earnings.analyze('Tips $5/hour',dict(rate=8,hours=hours),{},[],RULE)['rows'])
