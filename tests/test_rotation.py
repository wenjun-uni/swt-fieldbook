"""Synthetic rotating schedules. Pay is checked independently of the parser."""
import json
from datetime import date,timedelta
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import pay_calendar
import rotation


def evaluate(text='',spec=None,weeks=1,start='2027-05-13',state='AK',rate=15,block=False,
             tips=True,training=0):
    fields=dict(state=state,rate=rate,tips=tips)
    context={} if spec is None else dict(rotation=spec)
    path=dict(start=start,end=(date.fromisoformat(start)+timedelta(days=weeks*7-1)).isoformat(),
              weeks=weeks,pct=10,trainingWeeks=training,
              cases=[dict(after=8640,remaining=4133.48)] if weeks==16 else [])
    report=dict(payCalendar=pay_calendar.model(fields,{}),seasonPath=path,countryWindow=dict(block=block))
    original=json.dumps(report)
    result=rotation.analyze(text,fields,context,report)
    assert original==json.dumps(report)
    json.dumps(result,allow_nan=False)
    return result


class Rotation(unittest.TestCase):
    def test_split_pay_cycle(self):
        r=evaluate(['Clerk','Usually 3 days on/2 days off. Work 12 hr shift then 12 hrs back. '
                    'Then 16 hour day, split shift. Typical Schedule: >40'],weeks=16)
        self.assertEqual(r['pages'],[2])
        self.assertEqual([c['hours'] for c in r['cases']],[728,772,904])
        self.assertEqual([c['gross'] for c in r['cases']],[12300,13290,16260])
        self.assertEqual([c['remaining'] for c in r['cases']],[6563.48,7454.48,10127.48])
        c=r['cases'][1]
        self.assertEqual((c['dailyOT'],c['weeklyOT'],c['shifts']),(228,0,68))
        self.assertEqual([w['gross'] for w in c['weekly']][:5],[1005,750,795,960,585])

    def test_explicit_split_breaks(self):
        x=evaluate('Resort desk 4 on 3 off split shifts 07:00-10:00 and 15:00-20:00')
        self.assertEqual(x['spans'],[13]*4+[0]*3)
        self.assertEqual(x['cases'][0]['gross'],480)
        y=evaluate('4 days on / 3 days off. 21:00 to 06:00 with 30-minute unpaid break.')
        self.assertEqual(y['cases'][0]['gross'],525)
        self.assertTrue(y['alerts'])

    def test_workweek_boundary_and_partial_weeks(self):
        r=evaluate('Hotel\f5 days on / 1 day off 9-hour shifts',weeks=2)
        c=r['cases'][0]
        self.assertEqual((c['hours'],c['dailyOT'],c['weeklyOT']),(108,12,16))
        s=evaluate(spec={'days':[9]*5+[0],'weekStart':0,'offset':2},weeks=2)['cases'][0]
        self.assertEqual(len(s['weekly']),3)
        self.assertEqual(s['weekly'][0]['start'],'2027-05-10')
        self.assertEqual(s['weekly'][0]['paid'],[0,0,0,9,9,9,0])
        self.assertEqual(s['hours'],108)
        self.assertEqual(s['weeklyOT'],8)

    def test_lag_and_spanning_midnight(self):
        r=evaluate(spec={'days':[{'segments':[['21:00','23:30'],['01:00','03:00']]},0]})
        self.assertEqual(r['cases'][0]['hours'],18)
        self.assertEqual(r['spans'][0],6)
        y=evaluate('20 days on 7 days off 10 hour shifts',state='CA',rate=20)
        self.assertEqual(y['cases'][0]['doubleOT'],2)
        self.assertEqual(y['cases'][0]['otHours'],30)

    def test_no_guesses(self):
        self.assertFalse(evaluate('Work five days a week.')['summary'])
        for text in ['split shift 9:00-17:00','4 on/2 off up to 10 hrs',
                     '2 days on 3 days off, 8-12 hour shifts',
                     '5 on 2 off 12 hour shifts.\f4 on 3 off 10 hour shifts.']:
            r=evaluate(text)
            self.assertTrue(r['alerts'])
            self.assertEqual(r['cases'],[])
        for kwargs in [dict(tips='included'),dict(training=1),dict(block=True)]:
            self.assertFalse(evaluate(spec={'days':[8,0]},**kwargs)['cases'])
        self.assertFalse(evaluate(spec={'days':[10,0]},start='2028-01-06')['cases'][0]['covered'])

    def test_assistant_override_and_bad_inputs(self):
        days=[{'span':11,'paid':[5,9]},10,0,0]
        r=evaluate('4 on 3 off 12 hour shifts',spec={'days':days})
        self.assertEqual([c['hours'] for c in r['cases']],[30,38])
        overnight={'start':'21:00','end':'06:00'}
        for spec in [{'days':[]},{'days':[False]},{'days':[float('nan')]},{'days':[24.1]},
                     {'days':[12],'weekStart':7},{'days':[12],'offset':1},{'days':[0,0]},
                     {'days':[{'span':11,'paid':[12]}]},{'days':[{'span':10,'paid':[9,8]}]},
                     {'days':[overnight,{'start':'05:00','end':'09:00'}]},
                     {'days':[{'segments':[['06:00','13:00'],['12:00','14:00']]}]},
                     {'days':[dict(overnight,unpaid=10)]},{'days':[{'code':'test'}]}]:
            with self.assertRaises(ValueError,msg=str(spec)):
                evaluate(spec=spec)

    def test_dated_floors_and_zero_days(self):
        c=evaluate(spec={'days':[8,8,8,8,8,0,0]},rate=14,start='2027-06-28')['cases'][0]
        self.assertEqual((c['topUp'],c['gross']),(16,576))
        c=evaluate(spec={'days':[0]*7+[10]},weeks=2)['cases'][0]
        self.assertEqual([w['gross'] for w in c['weekly']],[0,165])
        c=evaluate(spec={'days':[{'span':15,'paid':[0,6]},0]})['cases']
        self.assertEqual([a['hours'] for a in c],[0,24])

    def test_no_invented_weekly_hours(self):
        import analyze_offer
        import tempfile
        source="""Employer: Test Museum
Position: Gallery Guide
Location: Fairbanks, AK
Year: 2027
Pay Rate: USD 17.00
Tipped Position: No
Earliest Start Date: 06/03/2027
Latest Start Date: 06/25/2027
Earliest End Date: 09/10/2027
Latest End Date: 09/21/2027
Typical Schedule: 4 on 3 off. 12 hour shifts.
"""
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'offer.txt'
            p.write_text(source,encoding='utf-8')
            j=analyze_offer.create(p,{})
            path=j['report']['seasonPath']
            self.assertFalse(path['cases'])
            self.assertIsNone(j['fields']['hours'])
            x=rotation.analyze(source,j['fields'],{},j['report'])
            self.assertEqual(x,j['report']['rotation'])
            self.assertIn(x['summary'],j['report']['sections'][8]['lines'])
            self.assertEqual(x['cases'][0]['gross'],12*(4*8*17+4*4*25.5))
            self.assertIsNone(x['cases'][0]['remaining'])

    def test_clock_formats(self):
        self.assertEqual(evaluate('four days on, three days off 8:30 pm to 5:30 am.')['cases'][0]['hours'],36)
        self.assertEqual(evaluate('5 on 2 off split shifts 7am-11am / 3pm-7pm')['cases'][0]['hours'],40)
        self.assertEqual(evaluate('4 on 4 off 10 hours including a 30-minute unpaid break.')['cases'][0]['hours'],38)
        self.assertFalse(evaluate('4 on 4 off 10 hours and a 30-minute unpaid break.')['cases'])

    def test_explicit_paid_over_elapsed(self):
        for text in ['8:00–18:00 (8 paid hours).','22:00-07:00 paid hours: 8','22:00-08:00, 8 hours paid.',
                     '10 hour shifts, paid for 8 hours.',
                     '08:00-16:30, 30 minute unpaid lunch break (8 paid hours).']:
            x=evaluate('4 on 3 off '+text)['cases'][0]
            self.assertEqual((x['hours'],x['gross']),(32,480))
        for text in ['08:00–18:00 (11 paid hours)', '22:00-04:00 (7 paid hours)',
                     '08:00-16:30 unpaid 45 minute break (8 paid hours)',
                     '09:00-21:00 lunch 12:00-13:00', '08:00-18:00 8 or 10 paid hours']:
            self.assertFalse(evaluate('4 on 3 off '+text)['cases'],text)

    def test_opening_hours_are_not_paid(self):
        for label in ['Train schedule', 'Restaurant open', 'Cafe open', 'Pool operating hours',
                      'Ferry timetable', 'Dinner hours', 'Hours of operation']:
            t=label+' 06:00-23:00.'
            r=evaluate('4 days on 3 days off. 10 hour shifts. '+t)
            self.assertEqual(r['cases'][0]['hours'],40,t)
            self.assertFalse(evaluate('4 days on 3 days off. '+t)['cases'],t)

    def test_day_label_attaches_split_to_correct_shift(self):
        for text in ['3 days on 2 days off. Day 1: 12 hours. Day 2: 12 hours. Day 3: Split shift of 16 hours.',
                     '3 on 2 off 12 hrs, 12 hrs, split shift 16 hours',
                     '3 on 2 off 12 hrs, 12 hrs, then 16 hour day, split shift to the coast.']:
            self.assertEqual(evaluate(text)['cycles'],[[12,12,8,0,0],[12,12,10,0,0],[12,12,16,0,0]],text)
        self.assertFalse(evaluate('5 on 2 off 8:00 - 5:00')['cases'])
        self.assertEqual(evaluate('5 on 2 off 8:00 AM - 5:00 PM')['cases'][0]['hours'],45)
