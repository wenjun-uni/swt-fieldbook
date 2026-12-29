"""Integration checks using fictional forms. No applicant files, addresses or live calls."""
from pathlib import Path
import sys
import tempfile
import unittest
from datetime import date,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import analyze_offer

HEADER="""Employer: North Test Lodge
Position: Activity Guide
Location: Fairbanks, AK
Year: 2027
Pay Rate: USD 17.00
Pay Frequency: Bi-Weekly
Tipped Position: No
Average Hours/Week: 32
Earliest Start Date: 06/03/2027
Latest Start Date: 06/25/2027
Earliest End Date: 09/10/2027
Latest End Date: 09/21/2027
Weekends (Friday-Sunday) are required.
Required Duties: Meet, greet and register guests.
"""

def run(t,context=None):
    with tempfile.TemporaryDirectory() as folder:
        p=Path(folder)/'offer.txt'
        p.write_text(HEADER+t,encoding='utf-8')
        return analyze_offer.create(p,context or {})

class TestIntegration(unittest.TestCase):
    def test_conflict_and_weekend(self):
        raw=run("""Estimated Weekly Cost: $90
Free laundry.
A $325 security deposit that will be deducted in $75 payments from your
\ffirst four paychecks. Onsite laundry ($1 wash, $1 dry).
""",{'assumptions':{'food':80}})
        x=raw['report']
        self.assertIsNone(raw['fields']['deposit'])
        self.assertEqual(x['contractCheck']['deposit']['gap'],25)
        self.assertNotIn('front',[a['code'] for a in raw['activities']])
        y=x['seasonPath']
        self.assertEqual(y['wait'][0]['needs'],340)
        self.assertEqual(y['wait'][0]['ifPayroll'],160)
        item=next(c for c in y['cases'] if c['hours']==32)
        self.assertEqual([q['depositHeld'] for q in item['checks']],[75,75,75,75,0,0])
        self.assertAlmostEqual(item['remaining']-item['pendingRefund'],300)
        shift_days={(date.fromisoformat(y['start'])+timedelta(days=n)).weekday() for n in y['dayOffsets']}
        self.assertTrue({4,5,6}<=shift_days)
        self.assertEqual(x['countryWindow']['status'],'example')
        self.assertEqual(x['countryWindow']['matches'][0]['bounds']['latestEnd'],'2027-09-15')

    def test_deposit_net_not_double_counted(self):
        x=run("""Estimated Weekly Cost: $90
Rent will be deducted from paycheck.
A $250 deposit is required and is taken as payroll deduction out of the first two paychecks. $50 of this fee is nonrefundable as a cleaning fee.
""",{'assumptions':{'food':80}})['report']['seasonPath']
        self.assertTrue(x['splitAssumed'])
        self.assertEqual(x['nonrefundable'],50)
        c=next(v for v in x['cases'] if v['hours']==32)
        self.assertEqual(len(c['checks']),6)
        self.assertEqual(c['checks'][0]['amount'],674.2)
        self.assertEqual(c['checks'][2]['amount'],799.2)
        self.assertEqual(c['remaining'],3785.2)
        self.assertEqual(c['atRefundCap'],c['remaining'])
        self.assertEqual(c['pendingRefund'],3585.2)
        self.assertEqual(c['withoutDepositReturn'],3585.2)
        self.assertEqual(x['wait'][0]['needs'],160)
        self.assertAlmostEqual(sum(q['amount'] for q in c['checks'])-960,c['pendingRefund'])

    def test_different_seasons_same_page(self):
        x=run("""Accommodation Option: Dorm for Summer 2027
\fEstimated Weekly Cost: $90
Estimated Distance to Company: 5 minute walk
Gender Restrictions: None
Accomodation Option: Dorm for Winter 2026
Airport pickup 24/7.
Estimated Weekly Cost: $240
Gender Restrictions: None
""")
        self.assertTrue(x['report']['contractCheck']['housingScope']['filtered'])
        self.assertEqual(x['fields']['rent'],90)
        self.assertEqual(x['evidence']['rent'],[2])
        self.assertTrue(any('5 分钟' in line for line in x['report']['sections'][6]['lines']))

    def test_compare_receipts_never_replace_contract(self):
        x=run('Estimated Weekly Cost: $90\n4 students per room.',{'sources':[{
            'title':'Published staff benefits','url':'https://example.org/jobs','section':6,
            'date':'2026-12-20','fact':'员工住宿方案，同分店。','topic':'housing',
            'compare':dict(kind='official',employer='North Test Lodge',city='Fairbanks',
                           state='AK',sameSite=True,beds=2,rent=80)}]})['report']
        self.assertTrue(x['sourceCompare']['rows'][0]['differences'])
        self.assertEqual(x['data']['rent'],90)
        self.assertGreaterEqual(len(x['verification']['searchLanguages']),3)
        self.assertEqual(x['verification']['reviewed'],1)


class TestRoleAttribution(unittest.TestCase):
    def test_non_human_and_tourism_actions(self):
        import roles
        def active(phrase):
            return {k['code'] for k in roles.evaluate({'role':'Luggage Handler'},phrase)['activities']}
        self.assertNotIn('performance',active('The lights dance above. Birds sing in the morning.'))
        self.assertNotIn('performance',active('AK\nState:\n\fCultural Opportunities:\nSing and dance at the festival.\nCompany Arranged: Yes'))
        self.assertIn('performance',active('Required duties: You must sing and dance for our guests.'))

if __name__=='__main__':
    unittest.main()
