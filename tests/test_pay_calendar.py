"""Fictional schedules and independently calculated dollar expectations."""
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import pay_calendar as cal
import wage_reference


def scenario(state='AK',rate=14,tips=True,year=2027,ctx=None):
    return cal.model(dict(state=state,rate=rate,tips=tips,year=year,overtimeRate=21),ctx or {})


def local(**patch):
    row=dict(state='DE',minimum=15,cashMinimum=2.23,noCredit=False,
             start='2027-01-01',end='2027-12-31',daily=None,
             url='https://example.org/pay',scope='虚构的适用标准',checked='2026-01-01')
    row.update(patch)
    return row


class PayCalendar(unittest.TestCase):
    def test_change_within_week(self):
        # Mon-Wed 24 x 14, Thu-Fri 16 x 15. Midnight rule is inclusive.
        w=cal.week(scenario(),'2027-06-28',[8,8,8,8,8,0,0],tips=100)
        self.assertEqual([d['minimum'] for d in w['days']],[14]*3+[15]*4)
        self.assertEqual((w['gross'],w['cash'],w['topUp'],w['premium']),(676,576,16,0))
        self.assertTrue(w['covered'])
        # Six 7.5-hour shifts split 3:3. All 5 OT hours at the blended basis.
        w=cal.week(scenario(),'2027-06-28',[7.5]*6+[0])
        self.assertEqual((w['premium'],w['gross']),(36.25,688.75))
        self.assertIn('加权',str(w['notes']))

    def test_twelve_weeks(self):
        from datetime import date,timedelta
        for hours,amount in [(32,5664),(40,7080),(45,8407.5)]:
            q,r=divmod(hours*100,6)
            shifts=[(q+(i<r))/100 for i in range(6)]+[0]
            weekly=[cal.week(scenario(),(date(2027,6,10)+timedelta(weeks=i)).isoformat(),shifts) for i in range(12)]
            self.assertEqual(sum(w['gross'] for w in weekly),amount)
            self.assertTrue(all(w['hours']==hours for w in weekly))

    def test_daily_without_stacking(self):
        m=scenario()
        d='2027-07-01'
        x=cal.week(m,d,[9,7,6,6,6,6,0])
        self.assertEqual((x['dailyOT'],x['weeklyOT'],x['gross']),(1,0,607.5))
        x=cal.week(m,d,[10,10,10,10,10,3,0])
        self.assertEqual((x['dailyOT'],x['weeklyOT'],x['otHours'],x['gross']),(10,3,13,892.5))
        self.assertEqual(sum(t['weeklyOT'] for t in x['days']),x['weeklyOT'])
        self.assertEqual(cal.week(m,d,[10]*4+[0]*3)['gross'],660)
        self.assertEqual(cal.week(dict(m,rate=16),d,[10]*4+[0]*3)['gross'],704)

    def test_ca_general_daily_double_and_seventh(self):
        m=scenario('CA',20)
        d='2027-08-01'
        x=cal.week(m,d,[13,0,0,0,0,0,0])
        self.assertEqual((x['dailyOT'],x['doubleOT'],x['gross']),(5,1,320))
        x=cal.week(m,d,[8]*6+[10])
        self.assertEqual((x['dailyOT'],x['weeklyOT'],x['doubleOT'],x['gross']),(10,8,2,1360))
        self.assertEqual(cal.week(m,d,[0]+[5]*6)['otHours'],0)

    def test_uncovered_gap_retains_cash_only(self):
        self.assertFalse(cal.week(scenario(),'2028-06-01',[8]*5+[0]*2)['covered'])
        low=[local(end='2027-06-30'),local(start='2027-07-02',minimum=16)]
        m=scenario('DE',10,ctx={'payCalendar':low})
        x=cal.week(m,'2027-06-28',[8]*5+[0,0])
        self.assertEqual(x['gross'],24*15+8*10+8*16)
        self.assertFalse(x['covered'])
        with self.assertRaises(ValueError):
            cal.week(m,'2027-06-28',[8]*5+[0,0],tips=60)
        m=scenario('DE',10,ctx={'wageCheck':wage_reference.lookup('DE')})
        x=cal.week(m,'2027-06-28',[8]*5+[0,0])
        self.assertEqual(x['gross'],400)
        self.assertFalse(x['covered'])

    def test_retained_tips_not_double_counted(self):
        # Weekly 45h x 10 direct, floor 15, 5 x 7.50 additional premium.
        m=scenario('DE',10,ctx={'payCalendar':[local()]})
        for tips,extra,gross in [(0,225,712.5),(200,25,712.5),(300,0,787.5)]:
            x=cal.week(m,'2027-07-02',[9]*5+[0,0],tips)
            self.assertEqual((x['topUp'],x['gross'],x['premium']),(extra,gross,37.50))
            self.assertEqual(x['gross'],x['cash']+tips)
        x=cal.week(dict(m,rate=2),'2027-07-02',[8]*5+[0,0],300)
        self.assertEqual(x['topUp'],520)
        self.assertEqual(cal.week(scenario('MI',10,tips=False),'2027-03-01',[8]*5+[0,0])['cash'],600)
        with self.assertRaises(ValueError):
            cal.week(scenario('MI',10,tips=False),'2027-03-01',[8]*5+[0,0],15)
        ma=scenario('MA',10,ctx={'payCalendar':[local(state='MA',cashMinimum=6.75)]})
        with self.assertRaises(ValueError):
            cal.week(ma,'2027-06-28',[8]*5+[0,0],tips=300)

    def test_florida_midseason(self):
        m=scenario('FL',11)
        shifts=[8]*5+[0,0]
        self.assertEqual(cal.week(m,'2026-09-28',shifts)['gross'],2*8*14+3*8*15)
        x=cal.week(m,'2027-04-01',shifts,200)
        self.assertEqual(x['cash'],600)
        self.assertEqual(cal.week(scenario('FL',12),'2027-04-01',shifts,200)['cash'],480)

    def test_bad_terms_and_dates(self):
        bad=[dict(state='AK'),dict(start='2027-02-29'),dict(start='2029-01-01'),
             dict(checked='2099-01-01'),dict(checked='01-01-2027'),dict(noCredit=True),
             dict(url='https://a@sample.org/'),dict(url='https://x.com/?token=sample'),
             dict(url='file:///tmp/test'),dict(scope='a@sample.org'),dict(scope=''),
             dict(minimum=0),dict(minimum=1),dict(minimum=16.001),dict(cashMinimum=True),
             dict(minimum=float('nan')),dict(daily=9),dict(daily=0),dict(weekly=44)]
        for patch in bad:
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                scenario('DE',10,ctx={'payCalendar':[local(**patch)]})
        for rows in [[],[local()]*2,[local(),local(start='2027-12-31')]]:
            with self.assertRaises(ValueError):
                scenario('DE',10,ctx={'payCalendar':rows})
        for shifts in ([1]*8,[1]*6,[False]*7,[-1]*7,[24.1]*7,[float('inf')]*7):
            with self.assertRaises(ValueError):
                cal.week(scenario(),'2027-06-01',shifts)

    def test_review_override_and_schedule_provenance(self):
        rows=[local(start='2027-07-01',minimum=16,daily=10,otUrl='https://example.org/ot'),local(end='2027-06-30')]
        m=scenario('DE',10,ctx={'payCalendar':rows})
        self.assertEqual(m['periods'][0]['start'],'2027-01-01')
        self.assertEqual(cal.week(m,'2027-07-02',[11]*2+[0]*5)['gross'],368)
        self.assertTrue(m['reviewed'])
        for state,expected in dict(AK=14,FL=15,CA=17.40,MN=11.87,ME=15.70,MI=15,VA=13.75,WA=17.73,SD=12.30,RI=17).items():
            self.assertEqual(wage_reference.for_season(state,2027)['minimum'],expected)
            sample=scenario(state)
            report={'sections':[dict(lines=[],links=[]) for i in range(15)]}
            cal.integrate(report,sample)
            self.assertTrue(report['sections'][8]['links'])
            json.dumps(report,allow_nan=False)
        report={'sections':[dict(lines=[],links=[]) for i in range(15)]}
        cal.integrate(report,scenario())
        self.assertIn('2027-07-01',str(report['sections'][8]))
        self.assertIn('$607.50',str(report['sections'][12]))

    def test_only_overlap_contributes_to_reviewed_single_week(self):
        opts={'payCalendar':[local(end='2027-06-30'),local(start='2027-07-01',minimum=16)]}
        m=scenario('DE',10,ctx=opts)
        self.assertEqual(cal.single_reference(m)['asOf'],'2027-01-01')
        x=cal.single_reference(dict(m,start='2027-07-04'))
        self.assertEqual(x['minimum'],16)
        self.assertIn('2027-07-01',x['scope'])
        self.assertEqual(set(x),set(wage_reference.lookup('DE')))
        self.assertIsNone(cal.single_reference(dict(m,year=2026)))
        self.assertIsNone(cal.single_reference(scenario()))
        self.assertEqual(cal.single_reference(dict(m,year=None))['minimum'],15)

    def test_half_up_money(self):
        m=scenario('DE',10.01)
        w=cal.week(m,'2027-05-01',[10,10,10,10,1,0,0])
        self.assertEqual(w['premium'],5.01)
        self.assertEqual(Decimal(str(w['gross'])),Decimal('415.42'))
        self.assertIsNone(cal.week(scenario(tips='included'),'2027-07-01',[8]*5+[0,0])['gross'])
