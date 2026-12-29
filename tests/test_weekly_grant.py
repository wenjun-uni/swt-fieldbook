"""Personal rent comparisons outside finite installment plans."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'swt-fieldbook' / 'scripts'))
from weekly_grant import analyze


def issue(text, rent=150, weeks=10):
    data = {'rent': rent, 'weeks': weeks}
    result, = analyze(text, {'rent': rent}, data)
    assert data == {'rent': rent, 'weeks': weeks}
    assert result['code'] == 'weekly_grant'
    return result


class WeeklyGrantTests(unittest.TestCase):
    def test_periodic_support(self):
        for phrase in ['The employer contributes $20/week toward rent.',
                       'The company provides a $20 weekly housing subsidy.',
                       'Employer pays USD 20 per week towards accommodation.']:
            with self.subTest(phrase=phrase):
                out = issue('Rent is $150/week.\f' + phrase)
                self.assertEqual(out['pages'], [2])
                for expected in ('$150', '$20', '$130', '$1300', '$1500', '假设'):
                    self.assertIn(expected, out['message'])

    def test_decimal_and_missing_weeks(self):
        msg = issue('Host company covers $25.25 of rent each week.', 125, None)['message']
        self.assertIn('$99.75', msg)
        self.assertNotIn('合计', msg)

    def test_first_only(self):
        for phrase in ['The host company will pay for your first week’s rent.',
                       'First week of housing is free.', 'Rent $150/week. First week free.', 'Rent is waived for week 1.']:
            with self.subTest(phrase=phrase):
                m = issue(phrase)['message']
                self.assertIn('首周自付 $0', m)
                self.assertIn('之后每周仍付 $150', m)
                self.assertIn('$1350', m)
        self.assertIn('$1480', issue('Employer covers $20 of rent for the first week.')['message'])

    def test_repayment_or_delayed(self):
        for text, keyword in [
            ('Company advances $70 toward housing.', '代垫'),
            ('The employer contributes $20 per week to rent.\fYou must repay this amount.', '代垫'),
            ('The company reimburses $20/week for rent if you finish the season.', '附条件'),
            ('The host reimburses $20 each week toward housing.', '报销'),
        ]:
            out = issue(text)
            self.assertIn(keyword, out['message'])
            self.assertNotIn('自付', out['message'])
            self.assertEqual(out['pages'], [1, 2] if '\f' in text else [1])

    def test_uncertainty_or_net(self):
        for text in ['Weekly rent includes a $20 housing subsidy.',
                     'Rent is $150 after subsidy. Company covers $20 per week toward rent.',
                     'Employer may contribute $20 per week to rent.',
                     'Employer contributes up to $20 per week toward housing.',
                     'Company contributes $20 per room each week toward rent.',
                     'Company contributes $20 toward rent.',
                     'Company pays $200/week toward housing.',
                     'Employer contributes $20 per week toward rent. Employer pays $30/week for housing.']:
            with self.subTest(text=text):
                self.assertNotIn('自付', issue(text)['message'])
        self.assertNotIn('自付', issue('Employer contributes $20/week toward rent.', None)['message'])

    def test_irrelevant(self):
        for line in ['Meal subsidy already included.', 'Company pays $40/week for meals.', 'Rent is $150 weekly. No housing subsidy.',
                     'Employer does not subsidize housing.', 'Housing is provided by the employer for $100/week.']:
            self.assertEqual(analyze(line, {}, {'rent': 150}), [])
