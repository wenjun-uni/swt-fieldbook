"""v12 reader regressions. Only invented employers and terms, no source PDFs needed."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'swt-fieldbook' / 'scripts'))
import conditions
import offer_reader

read = offer_reader.read_text


class ContractClauses(unittest.TestCase):
    def test_both_table_layouts(self):
        for sep in ('\n', '    ', '\t'):
            raw = read('\n'.join(k+sep+v for k,v in [
                ('Employer','Riverstone House'), ('Position','Guide'),
                ('Location','Portland, ME'),('Work dates','June 7, 2027 through August 29, 2027 (12 weeks)')]))
            f=raw['fields']
            self.assertEqual((f['employer'],f['role'],f['city'],f['state']),
                             ('Riverstone House','Guide','Portland','ME'))
            self.assertEqual((f['start'],f['end']), ('2027-06-07','2027-08-29'))

    def test_blank_columns_cross_pages_or_missing_year(self):
        raw=read('Position\nLocation\nPortland, ME\nEmployer\fA Different Page\n'
                 'Work dates: December 8 to January 2, 2030')
        for key in ('employer','role','start','end'):
            self.assertIsNone(raw['fields'][key])
        self.assertIsNone(read('Work dates: April 12 to May 20')['fields']['start'])

    def test_forecast_hours_not_minimum_or_overtime_offer(self):
        r=read('Pay rate: USD 16 per paid hour. A non-tipped role.\n'
               'Average hours/week: 32 expected. No minimum hours are guaranteed.\n'
               'A slow week may have 24 paid hours and a busy week may have 44. '
               'Overtime is not guaranteed. Hours worked above 40 in one Monday-Sunday workweek\n'
               'are paid at 1.5 times the base rate.')
        f=r['fields']
        self.assertEqual([f[k] for k in ('hoursLow','hours','hoursHigh','overtimeRate')],[24,32,44,24])
        self.assertIsNone(f['guaranteed'])
        self.assertIsNone(f['overtimeAvailable'])
        facts=r['contractFacts']
        self.assertEqual([facts[k] for k in ('overtimeThreshold','overtimeMultiplier','overtimeGuaranteed','hoursGuaranteed')],
                         [40,1.5,False,False])

    def test_mixed_overtime_is_not_used_for_pay(self):
        for clause in ('No overtime is paid at 1.5 times after 40 hours per week.',
                       'After 40 hours a week overtime is paid at 1.5 times or 2 times the base rate.',
                       'Overtime rate: $22.50. Overtime available: No.',
                       'After 8 hours a day, pay is 1.5 times the base rate.'):
            r=read('Pay rate: $15.\nA non-tipped position. '+clause)
            self.assertNotIn('overtimeMultiplier',r['contractFacts'])
        r=read('Pay rate: $5 + tips.\nOvertime is paid at 1.5 times after 40 hours per week.')
        self.assertIsNone(r['fields']['overtimeRate'])

    def test_arrival_before_first_pay_and_rebate(self):
        raw=read('Work dates: June 7, 2027 to August 29, 2027.\nPay is issued every two weeks. '
                 'The first paycheck is due Friday, June 25, 2027.\fRent agreement\n'
                 'A separate refundable deposit of USD 250 is due at check-in on June 7. '
                 'The company will issue a USD 240 housing rebate with the final paycheck '
                 'only if you work through August 29 and pay all installments on time.')
        f=raw['fields']
        self.assertEqual((f['arrivalDate'],f['firstPayDay'],f['payPeriod']),('2027-06-07',19,2))
        self.assertEqual(raw['evidence']['firstPayDay'],[1,2])
        facts=raw['contractFacts']
        self.assertEqual((facts['housingRebate'],facts['firstPayDate']),(240,'2027-06-25'))
        for flag in ('rebateConditional','rebateCompletion','rebateTimelyPayments','rebateFinalPay'):
            self.assertTrue(facts[flag])

    def test_checkin_ambiguity_or_not_housing(self):
        for clause in ('Office check-in on June 1.', 'Deposit due before check-in on June 1.',
                       'Housing check-in on June 2. Room check-in on June 5.'):
            raw=read('Summer 2027\n'+clause+' First paycheck due June 22, 2027.')
            self.assertIsNone(raw['fields']['arrivalDate'])
            self.assertIsNone(raw['fields']['firstPayDay'])

    def test_dated_bills_with_week_annotations(self):
        raw=read('Total rent is $1370 per person. The three payments below cover that total.\n'
                 'June 8, 2027\nUSD 510 on arrival (week 1)\n'
                 'June 29, 2027   USD 460 at the start of week 4\n'
                 'July 20, 2027 - $400 (week 7)\nJuly 21, 2027 USD 50 equipment (week 7)')
        option=raw['lease']['options'][0]
        self.assertTrue(option['complete'])
        self.assertEqual(raw['contractFacts']['paymentCount'],3)
        self.assertEqual([p['amount'] for p in option['payments']],[510,460,400])
        self.assertEqual(option['paidTotal'],1370)
        self.assertIsNone(raw['fields']['rent'])

    def test_count_must_match_even_when_sum_balances(self):
        raw=read('Total rent $1000. Three rent payments.\nJune 8: $500\nJuly 8: $500')
        self.assertFalse(raw['lease']['options'][0]['complete'])
        self.assertIn('lease_count',[issue['code'] for issue in raw['issues']])

    def test_conditional_fee_separate_from_refund(self):
        text=('Housing terms. Weekly average price varies from $155 to $195 per week with 13 weeks, '
              'as a minimum length of stay.\nEstimated weekly cost: USD 195\n'
              'Tenants must pay a $480 housing deposit prior to arrival.\n'
              'Housing deposit: $480 ($330 of the deposit is refundable).\n'
              'We hold a housing deposit. Of this amount, $100 will be non-refundable as an administrative fee. '
              'If the room has a washer, another $50 will be deducted from the deposit.\n'
              'The owner will return the $330 security deposit to the tenant.')
        raw=read(text)
        conditions.details(text,raw)
        f=raw['fields']
        self.assertEqual((f['minRentWeeks'],f['rent'],f['deposit']),(13,195,480))
        self.assertEqual(raw['lease']['depositDue'],'prior')
        fact=raw['contractFacts']
        self.assertEqual((fact['rentLow'],fact['rentHigh']),(155,195))
        terms=raw['depositTerms']
        self.assertEqual((terms['nonrefundable'],terms['conditionalFee'],terms['refundCap']),(100,50,330))
        broken=read(text.replace('$330','$340'))
        conditions.details(text.replace('$330','$340'),broken)
        self.assertTrue(broken['depositTerms']['conflict'])

    def test_training_is_a_scenario_not_a_fixed_rate_or_hours(self):
        raw=read('Average Hours/Week: 34. During the initial three weeks of training '
                 'you should expect 16–22 hours per week.')
        facts=raw['contractFacts']
        self.assertEqual((facts['trainingWeeks'],facts['trainingHoursLow'],facts['trainingHoursHigh']),(3,16,22))
        self.assertEqual(raw['fields']['hours'],34)
        for key in ('trainingRate','trainingHours','trainingWeeks'):
            self.assertIsNone(raw['fields'][key])
        for timing in ('After the','Before the','Following the'):
            self.assertNotIn('trainingWeeks',read(timing+' first two weeks of training, '
                              'you should expect 25-30 hours per week.')['contractFacts'])

    def test_deposit_weeks_and_estimate_not_combined(self):
        sentence=('Housing is typically between $130-160 per week per person. '
                  'Most housing requires a deposit of one or two weeks’ rent due upon arrival. ')
        raw=read(sentence+sentence+'\nEstimated weekly cost: USD 145')
        f=raw['contractFacts']
        self.assertEqual((f['rentLow'],f['rentHigh'],f['depositLow'],f['depositHigh']),(130,160,130,320))
        self.assertTrue(f['depositOnArrival'])
        self.assertIsNone(raw['fields']['deposit'])
        self.assertEqual(raw['fields']['rent'],145)
        self.assertEqual(sum(t['key']=='depositWeeks' for t in raw['terms']),1)
        raw=read('Rent: $115–$140 per week.\nDeposit: 1 to 2 weeks rent')
        self.assertIsNone(raw['fields']['deposit'])
        self.assertEqual(raw['contractFacts']['depositHigh'],280)

    def test_room_or_multiple_bands_not_personal_deposit(self):
        for text in ('Housing is usually between $150 and $220 per week per room.',
                     'Housing: $150-180 per week. Housing: $90-120 per week.',
                     'Housing cost: $1250 per month.'):
            raw=read(text+' A deposit of one or two weeks rent due on arrival.')
            self.assertNotIn('depositLow',raw['contractFacts'])

    def test_exclude_unrelated_charges(self):
        raw=read('Housing agreement. No minimum stay of 11 weeks is required.\n'
                 'Not required to pay a $400 deposit before arrival.\n'
                 'Equipment in three payments. No $85 housing rebate.')
        for key in ('paymentCount','depositPrior','minRentWeeks','housingRebate'):
            self.assertNotIn(key,raw['contractFacts'])


if __name__=='__main__':
    unittest.main()
