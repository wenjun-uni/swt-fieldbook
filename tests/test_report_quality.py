"""Regression tests on independent, fictional jobs. No attachment or network dependency."""
from pathlib import Path
import tempfile
import unittest
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import analyze_offer, assignment_pay, employer_evidence, investigate, offer_reader
import pay_components, report_checks, roles

def run(body,ctx=None):
    with tempfile.TemporaryDirectory() as folder:
        p=Path(folder)/'job.txt'
        p.write_text(body,encoding='utf-8')
        return analyze_offer.create(p,ctx)['report']

HEAD="""Employer: Sample Lodge
Position: Banquet Set-up/Server
Location: Bar Harbor, ME
Year: 2027
Pay Rate: USD 18
Average Hours/Week: 32
Earliest Start Date: 06/01/2027
Latest Start Date: 06/15/2027
Earliest End Date: 09/07/2027
Latest End Date: 09/14/2027
"""

class QualityCases(unittest.TestCase):
    def test_tasks_over_courtesy_and_payroll(self):
        r=run(HEAD.replace('Banquet Set-up/Server','Pool Deck Attendant')+
              'Duties: Sweep pool deck. Open umbrellas and line up loungers. Offer to take photos.\n'
              'Rent will be $20 per day or $140 per week and is deducted directly from payroll.\n'
              'Estimated Weekly Cost: $140\nHousing deposit: $200')
        self.assertIn('泳池',r['review']['role'])
        self.assertFalse({'sales','shoot'} & {t['code'] for t in r['review']['activities']})
        self.assertEqual('payroll',r['data']['rentTiming'])
        self.assertTrue(r['seasonPath']['payroll'])
        self.assertEqual(roles.evaluate({'role':'Photographer'},'Shoot photos and sell prints.')['activities'][0]['code'],'shoot')

    def test_payroll_options_not_obligations(self):
        for example in ['Rent is not deducted from payroll.', 'Rent may be deducted from paychecks.',
                        'Rent $82 per week and a deposit will be deducted from payroll.',
                        'Rent paid to the owner. Uniform is deducted from paycheck.']:
            self.assertNotEqual(offer_reader.read_text(example)['fields']['rentTiming'],'payroll')

    def test_mobile_meal_service_and_teaser(self):
        body='Serve meals aboard the ferry. Process payments. Make PA announcements. Restock food and beverage supplies.'
        r=roles.evaluate({'role':'Dining Attendant'},body)
        self.assertIn('餐饮',r['name'])
        self.assertIn('onboard',[x['code'] for x in r['activities'] if x['priority']=='primary'])
        self.assertNotIn('onboard',[x['code'] for x in roles.evaluate({'role':'Cook'},'Area Description: Enjoy food aboard a ferry on days off.')['activities']])

    def test_event_roles_and_floor(self):
        report=run(HEAD+'Tipped Position: No\nDuties: Set up meeting rooms and prepare food.\n'
                   'Banquet Set-up rate is $15.10. Banquet Server rate is $18.00.\nOvertime Rate: $22.65')
        self.assertIn('布撤场',report['review']['role'])
        self.assertEqual(report['assignments']['delta'],92.80)
        self.assertIn('$0.60',report['assignments']['summary'])

    def test_compensation_branches(self):
        x=assignment_pay.analyze(['$8 plus tips for server and $16 no tips for cook.'],{'hours':24})
        self.assertEqual(x['delta'],192)
        self.assertEqual([v['tipped'] for v in x['rows']],[True,False])
        for spec in ['Cashier $90 / shift','Server $18 including tips','Server $15/hour tips included',
                     'Server $15-$25/hour','Server $120 per day','Server $120 a night']:
            self.assertFalse(assignment_pay.analyze([spec+'. Busser $12/hr'],{'hours':40})['rows'],spec)

    def test_non_hourly_and_included_fees(self):
        for text in ['Pay Rate: $96 per shift','Pay Rate: $100 per night','Pay Rate: $40 per room',
                     'Hourly Wage: $21 per hour\nCommission included.',
                     'Hourly Wage: $21 per hour\nService charge included.',
                     'Hourly Wage: $21 per hour\nBonus included.']:
            self.assertIsNone(offer_reader.read_text(text)['fields']['rate'],text)
        self.assertEqual(offer_reader.read_text('Hourly Wage: $18 not including tips')['fields']['rate'],18)

    def test_mismatched_menu_and_unresolved_pct(self):
        source=dict(title='Elsewhere',url='https://example.org/dining',evidence=dict(kind='menu',sameSite=False))
        with self.assertRaises(ValueError):
            pay_components.analyze([],{},dict(sources=[source],payComponents={'menuSource':1}),{})
        self.assertNotIn('chargePct',pay_components.analyze(['Service charge: 18% to 25%'],{}, {}, {})['signals'])
        ess=dict(employer='ESS Support Services',role='Bistro Attendant',city='Anchorage',state='AK',year=2027)
        for text in ['Arrival via Alaska Railroad. Onboard a shuttle.', 'Not working aboard Alaska Railroad.']:
            self.assertEqual([],employer_evidence.analyze([text],ess,{}, {})['rows'])

    def test_private_hints(self):
        for address in ['12 Main St','119 Pine Ave','100 Ocean Drive']:
            self.assertFalse(investigate._public(address,brand=True))
        for key in ['?access_token=abc','?contact=name%40example.com','#email=name@example.com','?sigNATure=y']:
            with self.assertRaises(ValueError):
                analyze_offer.valid_url('https://example.org/offer'+key)

    def test_one_difference_is_one_record_and_corruption_stops(self):
        source=dict(section=3,title='Official',date='2026-12-29',url='https://example.org/jobs',
                    fact='确认价目，适用批次待核。',compare=dict(employer='Sample Lodge',city='Bar Harbor',
                    state='ME',kind='official',role='Banquet Set-up/Server',sameSite=True,rate=19,hours=35))
        report=run(HEAD,{'sources':[source]})
        self.assertEqual(report['quality']['comparison']['different'],1)
        self.assertEqual(set(report['quality']['comparison']['fields']),{'rate','hours'})
        report['quality']['comparison']['different']=0
        with self.assertRaises(ValueError):
            report_checks.audit(report)

    def test_basis_is_a_traceable_scenario(self):
        r=run(HEAD+'Tipped Position: No\nBanquet Set-up $15.10. Banquet Server $18.\n')
        self.assertEqual(r['assignments']['basis']['original'],18)
        self.assertEqual(r['data']['rate'],15.10)
        q=HEAD.replace('Banquet Set-up/Server','Front Desk Agent').replace('USD 18','USD 9')
        r=run(q+'Server $9 plus tips. Front desk agent $17 no tips.')
        self.assertEqual(r['data']['rate'],17)
        self.assertIs(r['data']['tips'],False)
        self.assertIsNone(assignment_pay.basis(['Cook $12. Server $20.'],dict(role='Host',rate=20)))
        self.assertIsNone(assignment_pay.basis(['Cook $12. Server $20.'],dict(role='Cook',rate=23)))
        r=run(q+'Server $9 plus tips. Front desk agent $17 no tips.',{'fields':{'rate':20},'pages':{'rate':[1]}})
        self.assertEqual(r['data']['rate'],20)

    def test_empty_checkbox_airport_distance_and_split_due_date(self):
        import logistics
        res=logistics.inspect('FL\nState:\nYes\nCompany Provided Housing?\nSecond Job Allowed?\nYes\nAccepts Groups?\n'
                              'Less then 2 miles\nEstimated Distance to Company:\nAirport is 50 miles from housing.',{})
        self.assertIn('二工栏空白',str(res['lines']))
        self.assertIn('少于 2 英里',str(res['lines']))
        self.assertNotIn('50 英里',str(res['lines']))
        t=offer_reader.read_text('Housing deposit: $200 payable\nat arrival. Rent $150 per week.')
        self.assertEqual(t['lease']['depositDue'],'arrival')

    def test_one_listing_and_its_original_pdf(self):
        import source_compare
        fields=dict(employer='Example Club',role='Example Club-Events-Sum27',city='Bar Harbor',state='ME',year=2027)
        identity=investigate._identity(fields)
        self.assertEqual(identity[1],'Events')
        src=dict(url='https://example.org/job.pdf#page=2',season=2027,compare=dict(kind='peer',role='Host',
                 sameSite=True,employer='Example Club',city='Bar Harbor',state='ME',rate=16))
        listing=dict(url='https://orange.bg/en/jobs/host-example-club-maine/',pdfLead='https://example.org/job.pdf',
                     role='Host',sameRole=False,employer='Example Club',year=2027,rate=17)
        archive={'archive':{'candidates':[listing]}}
        rows,_=source_compare._records(fields,identity,{'sources':[src]},archive)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][1]['compare']['rate'],16)
        listing['pdfLead']='https://example.org/second.pdf'
        self.assertEqual(len(source_compare._records(fields,identity,{'sources':[src]},archive)[0]),2)

    def test_conditional_date_gap_and_cash_difference(self):
        r=run(HEAD.replace('09/07','09/30').replace('09/14','10/10').replace('Position: ','Position: Sample Lodge-')+
              'Tipped Position: No\nBanquet Set-up $15.10. Banquet Server $18.\nRent: $150 per week')
        self.assertEqual(r['title'],'Sample Lodge · Banquet Set-up/Server')
        self.assertIn('晚 15 天',r['countryWindow']['dateGap'])
        self.assertFalse(r['countryWindow']['block'])
        ref=next(c for c in r['seasonPath']['cases'] if c['label']=='参考排班')
        self.assertAlmostEqual(ref['topUp'],.60*32*r['seasonPath']['weeks'])
        self.assertTrue(any('已含' in h['text'] for h in r['quality']['highlights']))
        ref['topUp']+=1
        with self.assertRaises(ValueError):
            report_checks.audit(r)
