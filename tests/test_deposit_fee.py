"""Fixed deductions from a housing deposit. Synthetic terms, no personal details."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'swt-fieldbook' / 'scripts'))
import conditions
import offer_reader


def read(text):
    obj = offer_reader.read_text(text)
    conditions.details(text, obj)
    return obj


class CleaningFees(unittest.TestCase):
    def test_alternative_phrasings(self):
        for clause in ('Housing deposit is refunded minus $30 cleaning fee.',
                       'The deposit will be returned less a cleaning charge of USD 30.00.',
                       'A $30 cleaning fee will be deducted from your security deposit.',
                       'Cleaning fee of $30 is withheld from the housing deposit.',
                       '$30 of this fee is non-refundable as a\ncleaning fee.'):
            with self.subTest(clause=clause):
                raw = read('A $180 deposit is required and is taken from the first two paychecks. '+clause)
                terms = raw['depositTerms']
                self.assertEqual((terms['nonrefundable'], terms['refundCap']), (30, 150))
                self.assertFalse(terms['conflict'])

    def test_same_fee_in_two_housing_descriptions(self):
        t = ('Housing option A. A $220 deposit is required. Housing deposit is refunded minus $40 cleaning fee.\f'
             'Housing option B. Commute Options:\nA $220 deposit is required. $40 of this fee is nonrefundable as a cleaning fee.')
        raw = read(t)
        self.assertEqual(raw['depositTerms'], dict(total=220, nonrefundable=40, refundCap=180, pages=[1, 2], conflict=False))
        self.assertFalse(any(t['basis']=='separate' for t in raw['terms'] if t['key']=='fees'))
        self.assertEqual(sum(m['code']=='deposit_limit' for m in raw['issues']), 1)

    def test_conflicting_amounts_and_missing_coverage(self):
        for other in ('Housing deposit is refunded minus $35 cleaning fee.',
                      'The housing deposit is fully refundable.',
                      'Dormitory, shared kitchen.'):
            with self.subTest(other=other):
                text = ('Housing option A. A $220 deposit is required. Housing deposit is refunded minus $40 cleaning fee.\f'
                        'Housing option B. A $220 deposit is required. '+other)
                parts = read(text)['depositTerms']
                self.assertTrue(parts['conflict'])
                self.assertNotIn('refundCap', parts)

    def test_unknown_variable_separate_or_not_housing(self):
        for clause in ('A $35 cleaning fee is charged separately.',
                       'The housing deposit is refunded minus up to $35 cleaning fee.',
                       'The housing deposit is refunded minus $35 cleaning fee if the kitchen is dirty.',
                       'A $35 cleaning fee may be deducted from your deposit.',
                       '$35 of the deposit is nonrefundable as a cleaning fee if the room is dirty.',
                       'No $35 cleaning fee will be deducted from your deposit.',
                       'If the room is damaged,\nhousing deposit is refunded minus $35 cleaning fee.',
                       'A $35 cleaning fee is deducted from your deposit unless you leave it clean.',
                       'You also pay a $200 application fee. $35 of this fee is nonrefundable as a cleaning fee.',
                       'An equipment deposit is refunded minus $35 cleaning fee.',
                       'A $35 cleaning fee is deducted from the last paycheck.',
                       'A $35 cleaning fee is deducted from your deposit per week.',
                       'A $35-75 cleaning fee will be deducted from the deposit.'):
            with self.subTest(clause=clause):
                self.assertNotIn('depositTerms', read('A $200 deposit is required. '+clause))

    def test_conditional_included_clause(self):
        self.assertNotIn('depositTerms', read('A $200 deposit includes a $35 cleaning fee if the room is dirty.'))

    def test_existing_breakdown_still_checked(self):
        text = 'Housing deposit: $250.\nDeposit is refunded minus a $20 cleaning fee.\n$220 of the deposit will be returned.'
        self.assertTrue(read(text)['depositTerms']['conflict'])


if __name__ == '__main__':
    unittest.main()
