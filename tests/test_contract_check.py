"""Synthetic clauses. Regrouping bill fragments must not create new charges."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'swt-fieldbook' / 'scripts'))
from contract_check import check


class Deposits(unittest.TestCase):
    def test_conflicting_cross_page_schedule_and_inspection(self):
        result = check(['A $410 security deposit will be deducted in',
                        'Position Details\n2/3\n$80 payments from your first five paychecks.',
                        'Damages will be deducted from the $400 room deposit.'])
        dep = result['deposit']
        self.assertEqual((dep['total'], dep['count'], dep['each'], dep['period']), (410, 5, 80, 'paycheck'))
        self.assertEqual((dep['installmentsTotal'], dep['gap']), (400, 10))
        self.assertTrue(dep['conflict'] and dep['payroll'] and dep['startAtFirst'])
        self.assertTrue(dep['excludeBeforeFirst'])
        self.assertEqual(result['issueDetails'][0]['pages'], [1, 2, 3])
        self.assertEqual(result['evidence'][-1]['kind'], 'damageReference')

    def test_exact_cents_and_repeated_clauses(self):
        text = 'Housing deposit is USD 100.20. It will be deducted from the first 3 pay checks at $33.40 each.'
        d = check([text, '', text])['deposit']
        self.assertEqual((d['total'], d['installmentsTotal'], d['count'], d['gap']), (100.2, 100.2, 3, 0))
        self.assertEqual(d['pages'], [1, 3])
        self.assertFalse(d['conflict'])

    def test_not_equal_unless_written(self):
        text = 'A $240 deposit is required and is taken as payroll deduction out of the first three paychecks.'
        d = check(['Housing Option 1. '+text, 'Housing Option 2. '+text+' $40 of this fee is nonrefundable.'])['deposit']
        self.assertEqual((d['total'], d['count'], d['period']), (240, 3, 'paycheck'))
        self.assertIsNone(d['each'])
        self.assertIsNone(d['installmentsTotal'])
        self.assertTrue(d['startAtFirst'] and d['excludeBeforeFirst'])

    def test_weekly_and_one_check(self):
        d = check(['Housing deposit of $120.', 'The deposit will be deducted from payroll at $20 per week for six weeks.'])['deposit']
        self.assertEqual((d['period'], d['count'], d['each'], d['gap']), ('week', 6, 20, 0))
        self.assertFalse(d['startAtFirst'])
        d = check(['$125 security deposit which is taken from your first paycheck.'])['deposit']
        self.assertEqual((d['count'], d['each'], d['installmentsTotal']), (1, 125, 125))

    def test_other_charges_and_refunds(self):
        d = check(['Direct deposit $1,100. Uniform deposit $45. $20 key deposit. $50 deposit for your bike.',
                   'Security deposit of $600 due on arrival. $450 of the deposit is refundable.',
                   'We will return the $450 security deposit on the last paycheck.'])['deposit']
        self.assertEqual(d['total'], 600)
        self.assertFalse(d['conflict'] or d['payroll'] or d['excludeBeforeFirst'])
        self.assertEqual(d['pages'], [2])

    def test_unrelated_rent_deduction(self):
        result = check(['The deposit is $140.', 'Weekly rent is $100 deducted from the first 4 paychecks.'])
        self.assertFalse(result['deposit']['payroll'])
        self.assertIsNone(result['deposit']['count'])

    def test_optional_deductions_or_prepayment(self):
        for text in ('A $290 deposit will not be deducted from your paycheck.',
                     'A $290 deposit may be deducted from the first two paychecks.',
                     'Security deposit $290, $90 due at arrival and balance taken from two paychecks.',
                     'Housing deposit $290. It will be refunded in your final paycheck.',
                     'Deposit: $290 due on arrival. The deposit will be deducted from payroll.'):
            with self.subTest(text=text):
                self.assertFalse(check([text])['deposit']['excludeBeforeFirst'])

    def test_options_are_not_one_ledger(self):
        d = check(['Housing option A. $120 deposit deducted in 2 payments of $60 from payroll.',
                   'Housing option B. $300 deposit due upon arrival.'])['deposit']
        self.assertIsNone(d['total'])
        self.assertIsNone(d['gap'])
        self.assertFalse(d['conflict'] or d['excludeBeforeFirst'])

    def test_no_raw_content(self):
        doc = json.dumps(check(['Private 123-456-7890. Deposit $100 due upon arrival.']))
        self.assertNotIn('Private', doc)
        self.assertNotIn('123-456', doc)
        self.assertEqual(check([])['lines'], [])


class HousingCosts(unittest.TestCase):
    def test_laundry(self):
        s = check(['FREE laundry.', 'Onsite laundry ($1.25 wash, $1 dry).'])
        self.assertEqual(s['laundry'], dict(freePages=[1], paidPages=[2], conflict=True))
        self.assertEqual(sorted(e['value'] for e in s['evidence'] if e['kind']=='laundryFee'), [1, 1.25])
        self.assertFalse(check(['No free laundry. Free laundry soap.', 'Dryer $2.'])['laundry']['conflict'])

    def test_rebate_lost_on_early_exit(self):
        s = check(['Rent is $185 per week. Refund of their housing equaling',
                   '$15 for each week worked. Actual rent $170 per week (after housing refund).',
                   'Early departures are not eligible for a refund of the housing deposit or for the $40 housing refund for each week.',
                   '$15 per week housing rebate if all terms are met.'])
        self.assertEqual(s['weeklyRebates'], [15, 40])
        self.assertEqual(s['weeklyRebateExclusions'], [40])
        self.assertEqual(s['issueDetails'][0]['pages'], [1,2,3,4])
        self.assertEqual([e['value'] for e in s['evidence'] if e['kind']=='netRent'], [170])

    def test_rebate_math(self):
        s = check(['Rent is $140 per week. Housing refund of $25 per week. $120/week after rebate.'])
        self.assertEqual(s['weeklyRebates'], [25])
        self.assertEqual(s['issueDetails'][0]['code'], 'weekly_rebate_conflict')
        self.assertEqual(check(['Rent is $140 per week. Housing refund of $20 per week. $120/week after rebate.'])['issues'], [])

    def test_rebate_no_mixing_or_double_count(self):
        s = check(['$75 housing deposit refund. Rent is $120/week after rebate. Meals $30 per week.',
                   'Deposit refund of $150. Housing rebate $100 per month. Refund of housing deposit $50 per week.'])
        self.assertEqual(s['weeklyRebates'], [])
        self.assertIsNone(s['deposit']['total'])
        s = check(['Option A. $30 per week rent rebate.', 'Option B. $10 per week rent rebate.'])
        self.assertEqual(s['weeklyRebates'], [])
        self.assertFalse(s['issues'])

    def test_negative_only(self):
        s = check(['If you leave early you forfeit the $12/week housing rebate.'])
        self.assertEqual(s['weeklyRebateExclusions'], [12])
        self.assertEqual(s['issueDetails'][0]['code'], 'weekly_rebate_exclusion')


if __name__ == '__main__':
    unittest.main()
