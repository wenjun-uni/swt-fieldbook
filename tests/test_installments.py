"""Exercise English rent clauses without names, private forms or network access."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'swt-fieldbook' / 'scripts'))
import lease
import offer_reader

BILL = 'Total rent $1500. Rent is $150/week for the first 10 weeks. '


def parse(text, **fields):
    return lease.parse(text, fields, [])


class FiniteRentTests(unittest.TestCase):
    def test_amounts_do_not_reconcile(self):
        text = ('Tips can average $50 per shift.\f'
                'Housing cost is $2,800 for the season with payments being made at $250 a week for the first 13 weeks. '
                'The host company will pay for your first week’s rent ($250), so participants would only be '
                'responsible for 12 weeks of rent @$250 per week. '
                'For a program 16 weeks long this would mean paying equal to $175 per week. '
                'A $500 housing deposit is due upon arrival.\nEstimated weekly cost: $175')
        result = offer_reader.read_text(text)
        out = result['lease']
        plan, = out['plans']
        self.assertEqual((plan['pages'],plan['period'],plan['amount'],plan['count'],plan['gross']),([2],'week',250,13,3250))
        self.assertEqual((plan['kind'],plan['subsidy'],plan['firstCovered']),('direct',250,1))
        self.assertEqual((plan['personalCount'],plan['personal'],plan['stated'],plan['difference']),(12,3000,2800,200))
        self.assertEqual((plan['average'],plan['averageWeeks']),(175,16))
        self.assertIn('$450',str(out['lines']))
        self.assertEqual((out['mode'],out['total'],out['deposit']),('conflict',None,500))
        self.assertTrue(plan['conflict'] and out['suppressWeekly'])
        self.assertIsNone(result['fields']['rent'])

    def test_matching_cap_and_competing_due_dates(self):
        body = ('Housing is $2850 for the season. Weekly rent will be $285 per week for the first 10 weeks. '
                'A $300 security deposit and initial $285 housing payment are due prior to arrival. '
                '$300 deposit due at move in.\nEstimated weekly cost: $285\n')
        out = offer_reader.read_text('Housing Option A\n'+body+'\fHousing Option B\n'+body)['lease']
        plan, = out['plans']
        self.assertTrue(plan['initialIncluded'] and plan['timingConflict'])
        self.assertEqual(plan['initial'],285)
        self.assertEqual((out['mode'],out['total'],out['deposit'],out['depositDue']),('season',2850,300,'unknown'))
        self.assertFalse(out['options'][0]['complete'])
        self.assertTrue(out['suppressWeekly'])
        self.assertIn('lease_deposit_due',[x['code'] for x in out['issues']])

    def test_direct_and_periodic_subsidies(self):
        for grant, personal, first, credit in [
                ('Employer pays for the first two weeks of rent.',1200,2,None),
                ('The company covers the first installment.',1350,1,None),
                ('The employer contributes $20/week toward housing.',1300,0,20),
                ('Employer provides a $20 weekly housing subsidy.',1300,0,20)]:
            with self.subTest(grant=grant):
                out = parse(BILL+grant)
                plan, = out['plans']
                self.assertEqual((out['total'],plan['personal'],plan['firstCovered']),(personal,personal,first))
                self.assertEqual((plan['kind'],plan['subsidy'],plan['subsidyPerPeriod']),('direct',1500-personal,credit))

    def test_no_credit_for_repayment_or_completion(self):
        for grant, kind in [
                ('Employer pays your first week of rent. You must repay this amount.','advance'),
                ('Company advances $150 toward rent, deducted from your paycheck.','advance'),
                ('The company reimburses $150 of rent.','reimburse'),
                ('Employer reimburses $150 of rent after completion of the season.','conditional'),
                ('Employer covers the first rent payment if you finish your contract.','conditional')]:
            with self.subTest(grant=grant):
                out = parse(BILL+grant)
                plan, = out['plans']
                self.assertEqual((out['total'],plan['kind'],plan['firstCovered']),(1500,kind,0))
                self.assertEqual((plan['subsidy'],plan['nominal']),(None,150))

    def test_distinct_payer_and_period(self):
        text = ('Housing Option A\nTotal rent $1500. Five monthly payments of $300. Employer covers the first month of rent.\n'
                '\fHousing Option B\nRent is $250 per paycheck for the first 6 paychecks. No further payments are required.')
        out = parse(text)
        self.assertIsNone(out['total'])
        self.assertEqual([(p['period'],p['personal'],p['kind'],p['pages']) for p in out['plans']],
                         [('month',1200,'direct',[1]),('paycheck',1500,'none',[2])])
        self.assertEqual([o['total'] for o in out['options']],[1200,1500])

    def test_preserve_weekly_and_one_time(self):
        for text in ('Rent $145/week per employee.', 'Housing $145/week for a minimum of 10 weeks.',
                     'Rent $145/week for 10 weeks minimum.', 'Rent averages $145/week for 10 weeks.',
                     'Rent $145/week. Security deposit paid in two installments of $100.',
                     'Rent $145/week. The employer will refund the $200 housing deposit when you finish the season.',
                     'Housing $145 per week. Uniform in 2 weekly installments of $40.'):
            with self.subTest(text=text):
                out = parse(text,rent=145)
                self.assertFalse(out['plans'])
                self.assertFalse(out['suppressWeekly'])
        self.assertFalse(parse('Total rent $1500 for 10 weeks.')['plans'])

    def test_dated_installments_preserved_and_mismatch_stops(self):
        out = parse('Rent in three equal installments of $600 on June 1, July 1 and August 1. Total rent $1800.')
        self.assertTrue(out['options'][0]['complete'])
        self.assertEqual(out['total'],1800)
        out = parse('Total rent $1800. Rent in four equal installments of $600.')
        self.assertTrue(out['plans'][0]['conflict'])
        self.assertIsNone(out['total'])

    def test_unrelated_weekly_quote_blocks_result(self):
        out = parse(BILL,rent=129)
        self.assertIsNone(out['total'])
        self.assertTrue(out['suppressWeekly'])

    def test_joint_charge_or_inclusive_deposit_not_personal(self):
        for text in ('Rent $1,500 per apartment for the summer. 10 weekly payments of $150.',
                     'Rent for the summer $1500. 10 weekly payments of $150 per room.',
                     'Rent $1,500 for the summer including a $500 security deposit. 10 weekly payments of $150.'):
            with self.subTest(text=text):
                out = parse(text)
                self.assertTrue(out['suppressWeekly'])
                self.assertIsNone(out['total'])
                self.assertIsNone(out['plans'][0]['personal'])

    def test_ignored_deposit_credit_and_no_double_deduction(self):
        out = parse(BILL+'Employer covers the $100 housing deposit.')
        self.assertEqual(out['total'],1500)
        self.assertIsNone(out['plans'][0]['subsidy'])
        out = parse('Total rent $1500. 10 weekly payments of $150 after subsidy. Employer pays $20/week toward rent.')
        self.assertIsNone(out['total'])
        self.assertIn('重复减免',str(out['lines']))

    def test_periodic_credit_cannot_extend_beyond_covered_period(self):
        out = parse(BILL+'Employer covers $20 per week for the first two weeks of rent.')
        self.assertEqual(out['total'],1460)
        self.assertIsNone(out['plans'][0]['subsidyPerPeriod'])
        out = parse(BILL+'Employer refunds $20 per week for housing following completion.')
        self.assertEqual(out['total'],1500)
        self.assertIsNone(out['plans'][0]['subsidyPerPeriod'])
        self.assertEqual(out['plans'][0]['nominal'],200)

    def test_other_schedule_phrasings_and_precise_amounts(self):
        for text in ('Total rent $1500. Weekly rent $150 for the first 10 weeks.',
                     'Housing: $1,500 in ten equal weekly payments of $150.',
                     'Rent $150 weekly for 10 weeks. No further payments required.',
                     'Rent for first 10 weeks: $150 per week. No rent after that.'):
            with self.subTest(text=text):
                self.assertEqual(parse(text)['total'],1500)
        self.assertEqual(parse('Housing: $1,500.20 in 10 weekly payments of $150.02.')['total'],1500.20)
        self.assertIsNone(parse('Housing: $1,550 payable in 10 weekly payments of $150.')['total'])

    def test_ambiguous_grant_or_payment_count(self):
        for grant in ('Employer covers first week of rent. You are responsible for 8 weeks.',
                      'Employer may subsidize rent up to $150.',
                      'Employer covers half of the first week of housing.',
                      'Employer offers a $75 monthly housing subsidy.'):
            with self.subTest(grant=grant):
                out = parse(BILL+grant)
                self.assertIsNone(out['total'])
                self.assertTrue(out['plans'][0]['conflict'])

    def test_same_rate_with_and_without_a_cap(self):
        out = parse('Housing Option A: Rent $150/week. Housing Option B: Total rent $1500. 10 weekly payments of $150.')
        self.assertIsNone(out['total'])
        self.assertTrue(out['suppressWeekly'])
        self.assertEqual(out['mode'],'conflict')
        self.assertEqual(out['plans'][0]['personal'],1500)
