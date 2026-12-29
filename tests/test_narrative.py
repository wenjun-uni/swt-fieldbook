"""Synthetic contracts for the cross-page, training and reimbursement reader."""
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import narrative
import offer_reader
import roles
import earnings


def read(text,ctx=None):
    return narrative.inspect(text,offer_reader.read_text(text),ctx)


def item(n,key):
    return next(x for x in n['items'] if x['key']==key)


class Clauses(unittest.TestCase):
    def test_weekly_floor_distinct_from_average(self):
        text=('Average Hours/Week: >36\nYou will receive at least 29 hours per week. '
              'Work 6 days on, 1 day off. First week of employment will focus on training.')
        raw=offer_reader.read_text(text)
        facts=narrative.inspect(text,raw)
        self.assertEqual((facts['minimumHours'],facts['averageAbove']),(29,36))
        self.assertEqual((facts['days'],facts['daysMax'],facts['trainingWeeks']),(6,6,1))
        self.assertIsNone(raw['fields']['guaranteed'])
        self.assertIsNone(raw['fields']['hours'])
        self.assertIn('>36',item(facts,'minimumHours')['message'])

    def test_seasonal_minimum_availability_and_disputes(self):
        for text in ['You will average a minimum of 25 hours each week.',
                     'At least 25 hours a week over the course of the season.',
                     'You need to be available to work at least 25 hours per week.',
                     'We cannot guarantee at least 25 hours each week.',
                     'Peak weeks may have at least 25 hours a week.',
                     'At least 25 hours per week during August.',
                     'At least 25 hours a week. Hours are not guaranteed.',
                     'At least 25 hours a week.\fA minimum of 29 hours per week.']:
            with self.subTest(text=text):
                self.assertIsNone(read(text)['minimumHours'])

    def test_opening_and_meal_schedule_do_not_count_as_workdays(self):
        n=read('The inn operates 7 days a week. Employees work 4-5 days each week. '
               'Meals are provided daily for 6 days a week. Must be available 7 days a week.')
        self.assertEqual((n['days'],n['daysMax']),(4,5))
        self.assertIsNone(read('Employee housing is open 24 hours a day, 7 days a week.')['days'])
        self.assertIsNone(read('Laundry runs 24 hours a day and 7 days a week.')['days'])
        n=read('3 days on/2 days off.')
        self.assertIsNone(n['days'])
        self.assertEqual(item(n,'rotation')['pages'],[1])

    def test_nonwork_hours_excluded_from_tip_estimates(self):
        for text in ['Housing is open 24 hours a day, 7 days a week.',
                     'Meals are provided 6 days a week.', '3 days on and 2 days off.']:
            self.assertFalse(earnings.scan(text+' Tips $24 a day.')[2],text)
        self.assertEqual(earnings.scan('4 days on and 3 days off. Tips $24 a day.')[2],{(4,4,'d')})

    def test_reimbursement_conditions_and_exclusions(self):
        n=read('A housing fee may be reimbursed as a bonus if the season is completed '
               'with satisfactory performance. This is not guaranteed.')
        self.assertTrue(n['housingBonus'])
        for text in ['期限','绩效','不保证']:
            self.assertIn(text,item(n,'housingBonus')['message'])
        for text in ['Housing fee will not be reimbursed.', 'Housing fee reimbursed? No.',
                     'No rent reimbursement.', 'Rent deposit refunded after checkout.',
                     'There is a performance bonus. Security deposit is refundable.']:
            self.assertFalse(read(text)['housingBonus'],text)

    def test_partial_housing_award_does_not_trigger_full_rent(self):
        for text in ['Housing costs reimbursed up to $250.', 'A $500 housing bonus if you finish.',
                     'Partial rent reimbursement.', 'Housing fee reimbursed at 50%.']:
            n=read(text)
            self.assertFalse(n['housingBonus'],text)
            self.assertIn('暂不演算全额',item(n,'limitedBonus')['message'])

    def test_cross_page_source(self):
        n=read('Housing fee will be\fPosition Details\n2/2\nreimbursed after a completed season.')
        self.assertTrue(n['housingBonus'])
        self.assertEqual(item(n,'housingBonus')['pages'],[1,2])
        self.assertFalse(read('No\fPosition Details\n2/2\nrent reimbursement.')['housingBonus'])

    def test_detached_fee_continuation_and_pii(self):
        text=('Housing deposit, refundable as long as you finish the contract and leave the room clean. '
              'There may be some\nAdditional Cost Description:\n'
              '1 Main St.\nprivate@example.invalid\fPosition Details\n2/2\n'
              'Yes\nCommute Options:\ndeduction for a small cleaning fee.')
        n=read(text)
        self.assertTrue(n['cleaning'])
        self.assertEqual(item(n,'cleaning')['pages'],[1,2])
        self.assertIn('金额待核',item(n,'cleaning')['message'])
        self.assertEqual(item(n,'depositCondition')['pages'],[1])
        self.assertNotIn('example.invalid',json.dumps(n))
        self.assertNotIn('Main St',json.dumps(n))
        self.assertFalse(read('No cleaning fee is charged.')['cleaning'])
        self.assertIn('$48.00',item(read('$48 one-time cleaning fee.'),'cleaning')['message'])

    def test_cleaning_fee_not_linked_to_unrelated_page(self):
        n=read('Cash deposit required.\fRoom service includes cleaning fees.')
        self.assertEqual(item(n,'cleaning')['pages'],[2])

    def test_work_meal_does_not_imply_free(self):
        n=read('Meals provided during shifts.')
        self.assertTrue(n['mealPerShift'])
        self.assertFalse(n['freeMeal'])
        n=read('Employees receive free meals during their work shifts.')
        self.assertTrue(n['mealPerShift'])
        self.assertTrue(n['freeMeal'])
        for msg in ['No shift meals.','Free meals for the summer.','Meals are not provided during shifts.']:
            self.assertFalse(read(msg)['mealPerShift'],msg)

    def test_arrival_time_is_not_commute(self):
        n=read('Arrive between 9am and 5pm.\fOffice hours 8am-6pm. Book a room at the airport for $120/night. '
               'The employer can arrange pick-up at the airport if arrival time is between 9am-5pm.')
        self.assertEqual(n['arrivalHotel'],120)
        self.assertEqual(n['arrivalWindow'],['09:00','17:00'])
        self.assertEqual(item(n,'arrivalWindow')['pages'],[1,2])
        self.assertIsNone(read('Dorm room $35/night.')['arrivalHotel'])
        self.assertFalse(read('The airport office is open 10am–7pm.')['arrivalWindow'])

    def test_tip_pool_and_check_on_different_days(self):
        n=read('Tips are shared and split on Saturdays. Pay checks are dispersed on Wednesdays.')
        self.assertTrue(n['tipPool'])
        self.assertEqual((n['tipDay'],n['payDay']),('Saturday','Wednesday'))
        self.assertFalse(read('No tip pool.')['tipPool'])

    def test_training_and_multiple_workstations(self):
        n=read('Server: $4/hr + tips. ($10/hr when runner; $8/hr training) '
               'Training usually lasts 2-3 scheduled shifts.')
        self.assertIsNone(n['trainingWeeks'])
        self.assertEqual(n['trainingShifts'],[2,3])
        self.assertEqual(n['trainingRate'],8)
        self.assertEqual([i['value'] for i in n['otherRates']],[4,10])
        self.assertEqual(read('Training period wage is $12.75 p/hr.')['trainingRate'],12.75)
        self.assertIsNone(read('Training rate $9/hr. Training wage $11/hr.')['trainingRate'])
        self.assertIsNone(read('Tips up to $12/hour during training.')['trainingRate'])

    def test_prices_not_page_counts(self):
        text='Position Details\n1/5\nSupplies Cost:\nShirt provided.\nSupplies Required:\nAK\nState:\n'
        self.assertIsNone(read(text)['gear'])
        wage=text+'\fPosition Details\n2/5\nDifferent Training Period Wage:\nTraining Dates:'
        self.assertIsNone(offer_reader.read_text(wage)['fields']['trainingRate'])
        self.assertEqual(read(text.replace('1/5','1/5\n60.00'))['gear'],60)
        self.assertIsNone(read('Supplies cost: $25\nUniform cost: $15')['gear'])
        self.assertEqual(read('Supplies cost: $25\nUniform cost: $25')['gear'],25)
        self.assertIsNone(read('Supplies cost: $25 per week')['gear'])

    def test_exclusion_suppresses_arithmetic(self):
        text='Supplies cost: $17\nFree meals per shift. Work 4 days a week. Rent reimbursed.'
        n=read(text)
        self.assertEqual(n['gear'],17)
        filtered=read(text,{'excludeSignals':[narrative._line(x) for x in n['items']]})
        self.assertFalse(filtered['items'])
        self.assertIsNone(filtered['days'])
        self.assertIsNone(filtered['daysMax'])
        self.assertIsNone(filtered['gear'])
        self.assertFalse(filtered['mealPerShift'])
        self.assertFalse(filtered['freeMeal'])
        self.assertFalse(filtered['housingBonus'])

    def test_call_to_action_preserves_three_and_sponsor(self):
        f=read('Will receive at least 30 hours a week. Rent reimbursed if contract completed.')
        r={'sections':[dict(lines=[],rows=[]) for _ in range(15)]}
        questions=r['sections'][13]['rows']=[['人事与薪资','原问题','sample'],['负责人','原问题','sample'],['住宿','原问题','sample']]
        narrative.integrate(r,f,{})
        self.assertEqual(len(questions),3)
        self.assertIn('30',questions[0][1])
        self.assertIn('housing reimbursement',questions[-1][2])
        for row in questions:
            row[0]='项目 Sponsor'
        before=str(questions)
        narrative.integrate(r,f,{})
        self.assertEqual(str(questions),before)

    def test_catch_all_is_not_a_qualifier_for_every_task(self):
        obj=roles.evaluate({'role':'Server'},'Servers take orders, handle transactions, deliver food, '
                            'bussing tables, other duties as requested.')
        self.assertEqual(obj['name'],'餐厅前场')
        self.assertEqual({x['code']:x['priority'] for x in obj['activities']},{'service':'primary','cashier':'support'})
        self.assertIn('送餐',obj['activities'][0]['label'])
        obj=roles.evaluate({'role':'Server'},'May bus tables, other duties as assigned.')
        self.assertEqual(obj['activities'][0]['status'],'conditional')
