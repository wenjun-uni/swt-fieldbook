"""Independent expectations from the 2026-11-05 US DOL tipped wage table."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'swt-fieldbook' / 'scripts'))
from wage_reference import lookup


class WageReferenceCases(unittest.TestCase):
    def test_delaware_and_source_dates(self):
        item = lookup(' de ')
        self.assertEqual(item['state'], 'DE')
        self.assertEqual((item['minimum'], item['cashMinimum'], item['noCredit']), (15, 2.23, False))
        self.assertEqual(item['asOf'], '2026-11-05')
        self.assertEqual(item['checked'], '2026-12-29')
        self.assertEqual(item['url'], 'https://www.dol.gov/agencies/whd/state/minimum-wage/tipped')
        self.assertIn('超过 30', item['scope'])
        self.assertEqual(json.loads(json.dumps(item)), item)
        item['minimum'] = 0
        self.assertEqual(lookup('DE')['minimum'], 15)

    def test_no_credit(self):
        for state, floor in [('AK', 14), ('CA', 16.90), ('MN', 11.41), ('NV', 12), ('WA', 17.13)]:
            with self.subTest(state=state):
                item = lookup(state)
                self.assertTrue(item['noCredit'])
                self.assertEqual((item['minimum'], item['cashMinimum']), (floor, floor))

    def test_combined_cash_and_credit(self):
        # Check cash and combined figures against the separate maximum-credit column.
        for state, total, credit in [
            ('AR', 11, 8.37), ('AZ', 15.15, 3), ('CO', 15.16, 3.02), ('DC', 18.40, 8.10),
            ('DE', 15, 12.77), ('FL', 15, 3.02), ('IA', 7.25, 2.90), ('ID', 7.25, 3.90),
            ('IL', 15, 6), ('MA', 15, 8.25), ('MD', 15, 11.37), ('ME', 15.10, 7.55),
            ('MI', 13.73, 8.24), ('MO', 15, 7.50), ('ND', 7.25, 2.39), ('NE', 15, 12.87),
            ('NH', 7.25, 3.98), ('NM', 12, 9), ('PA', 7.25, 4.42), ('RI', 16, 12.11),
            ('SD', 11.85, 5.92), ('VA', 12.77, 10.64), ('VT', 14.42, 7.21),
        ]:
            with self.subTest(state=state):
                item = lookup(state)
                self.assertFalse(item['noCredit'])
                self.assertEqual(item['minimum'], total)
                self.assertAlmostEqual(item['cashMinimum'], total - credit)
                self.assertIn(item['asOf'], item['scope'])

    def test_federal_scope_is_explicit(self):
        for state in 'AL GA IN KS KY LA MS NC SC TN TX UT WY'.split():
            item = lookup(state)
            self.assertEqual((item['minimum'], item['cashMinimum'], item['noCredit']), (7.25, 2.13, False))
            self.assertIn('FLSA', item['scope'])

    def test_ambiguous_or_missing_does_not_default(self):
        for state in 'CT HI MT NJ NY OH OK OR WI WV ZZ Delaware'.split() + ['', None, 1, {}]:
            self.assertIsNone(lookup(state))
