"""Independent uniform or equipment deposits. No real employer data."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'swt-fieldbook' / 'scripts'))
import conditions
import offer_reader


def read(text):
    raw=offer_reader.read_text(text)
    conditions.details(text,raw)
    return raw


class SeparateDeposits(unittest.TestCase):
    def test_equal_amounts_different_purposes(self):
        result=read('\f\fThere is a $100 refundable uniform deposit\nPay Notes:\f\f\f'
                    'Housing is $189 per person per week. Security deposit is $100.')
        self.assertEqual(result['fields']['deposit'],100)
        self.assertEqual(result['equipmentDeposit'],dict(amount=100,pages=[3],refundable=True))
        self.assertTrue(any(x['code']=='equipment_deposit' for x in result['issues']))

    def test_repetition_is_one_deposit(self):
        result=read('Equipment deposit: USD 72.50\fEquipment deposit: USD 72.50')
        self.assertEqual(result['equipmentDeposit'],dict(amount=72.50,pages=[1,2],refundable=None))

    def test_unknown_composite_or_disagreement(self):
        for text in ('A single $100 uniform deposit covers housing.',
                     'A $72.50 deposit for your equipment.',
                     'Uniform deposit of $100.\fUniform deposit of $200.',
                     'Equipment deposit is up to $50.', 'Uniform deposit amount to be determined.'):
            with self.subTest(text=text):
                result=read(text)
                self.assertNotIn('equipmentDeposit',result)
                self.assertTrue(any(x['code']=='equipment_deposit' for x in result['issues']))

    def test_purchases_and_no_deposit(self):
        for text in ('Uniform fee $100. Housing deposit $100.', 'Uniform deposit of $100 waived.',
                     'No uniform deposit is required.', 'A security deposit of $125 is refundable.'):
            with self.subTest(text=text):
                self.assertNotIn('equipmentDeposit',read(text))
