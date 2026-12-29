"""Synthetic logistics fixtures. No private documents or network needed."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'swt-fieldbook' / 'scripts'))
import logistics


def codes(result):
    return {item['code']: item['pages'] for item in result['issues']}


class LogisticsTest(unittest.TestCase):
    def test_calendar_options_are_paired_without_changing_personal_dates(self):
        fields = {'year': 2028, 'start': None, 'end': None}
        result = logistics.inspect(
            'Dates HC is looking to fill:\n4-Jun 2-Sep\n2-Jun 1-Sep\n'
            '\fInformation\n5-Jun 3-Sep\n5-Jun 4-Sep', fields)
        self.assertEqual(len(result['windows']), 4)
        self.assertEqual(result['windows'][0], dict(start='2028-06-04', end='2028-09-02', days=91, page=1))
        self.assertEqual(result['windows'][2]['page'], 2)
        self.assertIn('疑似续表', str(result['lines']))
        self.assertIn('13 周', str(result['lines']))
        self.assertIn('不能跨组', str(result['lines']))
        self.assertEqual(fields, {'year': 2028, 'start': None, 'end': None})

    def test_dates_do_not_roll_over_silently(self):
        for fields in ({}, {'year': 2027, 'latestEnd': '2028-01-12'}, {'year': 2027}):
            r = logistics.inspect('Work dates: 18-Dec 13-Jan', fields)
            self.assertEqual(r['windows'], [])
            self.assertIn('window_unclear', codes(r))
        r = logistics.inspect('Work dates: 2027-12-18 – 2028-01-13', {})
        self.assertEqual(r['windows'][0]['days'], 27)

    def test_cross_page_incomplete_and_unrelated_dates(self):
        r = logistics.inspect('Work dates:\nMay 10\fAug 20\nHolidays:\n8/1 - 8/2\n8/3 - 8/4', {'year': 2027})
        self.assertFalse(r['windows'])
        r = logistics.inspect('Employment period: May 1, 2028 to September 10, 2028', {})
        self.assertEqual(r['windows'][0]['start'], '2028-05-01')

    def test_shift_risk_mixed_reverse_and_inline(self):
        r = logistics.inspect(
            'Hours can vary between 7:30am-11pm.\nWeekends (Friday-Sunday) are required.\n'
            'Double shifts may be scheduled.\nPossibility of Job Change: No\f'
            'Yes\nSecond Job Allowed?\n3.5\nEstimated Distance to Company:\n'
            'No\nCompany Provides Transportation:\nUSD 0.00\nCommute Cost:\n'
            'Walking; Bicycle\nCommute Options:', {})
        self.assertEqual(codes(r), {'distance_unit': [2], 'late_commute': [1, 2]})
        for term in ('23:00', '周末', '双班', '无换岗', '允许二工', '不提供交通', '骑车', '$0', '42 分钟', '68 分钟'):
            self.assertIn(term, str(r['lines']))
        self.assertIn('units', r['question'][1])

    def test_explicit_distance_time_and_arrival_independent_from_shift(self):
        r = logistics.inspect('Report to the office between 9am and 4 pm.\n'
                              'Distance to work: 2.5 miles\nCompany Provides Transportation: Yes', {})
        self.assertEqual(codes(r), {})
        self.assertIn('4.02 公里', str(r['lines']))
        self.assertIn('09:00–16:00', str(r['lines']))
        self.assertIn('check-in', r['question'][1])
        r = logistics.inspect('Estimated Distance to Company:\n15 minutes', {})
        self.assertIn('15 分钟', str(r['lines']))
        self.assertNotIn('公里', str(r['lines']))

    def test_no_false_shift_or_privacy_leak(self):
        r = logistics.inspect(
            'Location open 7 days a week with varying hours between 8 am and midnight.\n'
            'Contact: Sensitive Example\nNo access to a kitchen. No utilities included.\n'
            'Commute Options: Walking not allowed\nSecond Job Allowed?\fYes', {})
        self.assertEqual(r['lines'], {})
        self.assertNotIn('Sensitive', str(r))

    def test_housing_and_employer_restrictions(self):
        r = logistics.inspect('Housing\nShared rooms of 2–5 people per room. Shared common area kitchen.\n'
                              'Utilities included. Coin-operated washers.\nSecond Job Allowed? No\n'
                              'Company Provides Transportation: No\fCompany Provides Transportation: Yes', {})
        self.assertEqual(codes(r), {'logistics_conflict': [1,2]})
        for term in ('2–5 人', '厨房', '投币', '公用费', '不允许二工'):
            self.assertIn(term, str(r['lines']))

    def test_late_shift_zero_cost_and_second_job_unknown(self):
        r = logistics.inspect('Shifts: 17:00 – 01:00\nCommute Cost: $0\nSecond Job Availability: No, unlikely', {})
        self.assertEqual(codes(r), {'late_commute': [1]})
        self.assertIn('机会有限', str(r['lines']))
        self.assertNotIn('不允许二工', str(r['lines']))

    def test_direction_is_local_and_ambiguous_columns_are_ignored(self):
        forward = logistics.inspect('Policies\nSecond Job Allowed?\nNo\nCompany Provides Transportation:\nYes', {})
        reverse = logistics.inspect('Policies\nNo\nSecond Job Allowed?\nYes\nCompany Provides Transportation:', {})
        self.assertEqual(forward, reverse)
        self.assertIn('不允许二工', str(forward))
        self.assertIn('列公司提供交通', str(forward))
        ambiguous = logistics.inspect('Yes\nSecond Job Allowed?\nNo', {})
        self.assertFalse(ambiguous['lines'])

    def test_negations_do_not_turn_into_perks_or_required_shifts(self):
        r = logistics.inspect('No weekends required. Double shifts will not be assigned. '
                              'Split shifts may not be scheduled. No coin operated laundry. '
                              'Utilities included: No. No access to a shared kitchen.', {})
        self.assertEqual(r['lines'], {})

    def test_ferry_transfer_for_remote_lodging_is_not_daily_commuting(self):
        r = logistics.inspect('Arrival instructions: From the airport take a train and taxi to the ferry terminal. '
                              'Limited service in spring. You must notify the host company prior to arrival.\f'
                              'You must arrange your own transportation to work.\n'
                              'Company Provides Transportation: No\nDorm is within a 12-minute walk of the workplace.', {})
        self.assertEqual(codes(r), {'seasonal_connection': [1]})
        for term in ('火车', '渡轮', '抵达前', '由本人安排', '不提供交通', '12 分钟内'):
            self.assertIn(term, str(r['lines'][7]))
        self.assertIn('dock', r['question'][1])

    def test_dorm_capacity_is_not_bedroom_capacity(self):
        r = logistics.inspect('Our dormitory houses 50 employees, with four residents per bedroom. '
                              'The common area has a microwave and fridge. Rent includes all utilities (water, wifi).', {})
        self.assertIn('卧室 4 人', str(r))
        self.assertNotIn('50 人', str(r))
        self.assertIn('水、网络', str(r))
        self.assertIn('微波炉、冰箱', str(r))
        self.assertNotIn('可用厨房', str(r))

    def test_variable_roster_and_priority_of_primary_job(self):
        r = logistics.inspect('Schedules change weekly. Working weekends and holidays is required. '
                              'Friends may not have the same day off.\fSecond jobs are permitted. '
                              'Additional work must not interfere with primary duties.', {})
        for term in ('周末和节假日', '同行者', '排班可能变动', '优先满足主岗排班'):
            self.assertIn(term, str(r))
        self.assertEqual(r['windows'], [])

    def test_attractions_and_negated_features_are_not_requirements(self):
        r = logistics.inspect('Day trips: Catch a ferry to the beach. A 15 minute walk to the marina. '
                              'No rotating shifts. No second jobs allowed. No utilities included.', {})
        self.assertEqual(set(r['lines']), {11})
        self.assertNotIn('正文提到允许二工', str(r))
        self.assertEqual(r['issues'], [])
        self.assertIsNone(r['question'])

    def test_appointment_and_arrival_transfer_are_not_employee_shifts(self):
        r = logistics.inspect('Please make an appointment at the SSA office before arrival. '
                              'Office hours Mon-Fri 8am-3pm. Sat-Sun: Closed. After your appointment, '
                              'the employer will pick you up between 8am and 8pm. '
                              'It is a 1 to 1.5 hour drive. Stay in a hotel if delayed.\f'
                              'Housing is on site.\nCompany Provides Transportation: No', {})
        self.assertEqual(codes(r), {'arrival_sequence': [1]})
        self.assertNotIn(5,r['lines'])
        for term in ('周末关闭','08:00–15:00','08:00–20:00','临时住宿','1–1.5 小时','日常通勤栏','场内住宿'):
            self.assertIn(term, str(r['lines'][7]))
        self.assertIn('arrival pickup',r['question'][1])

    def test_equipment_remote_signal_and_meal_scope(self):
        r = logistics.inspect('Remote location. Limited mobile reception. Wi-Fi. Two residents per bedroom. '
                              '3 shared bathrooms for 10-12 people. Utilities provided. '
                              'Meals are included with housing.\fNo meals provided.', {})
        self.assertEqual(codes(r), {'meal_scope': [1,2]})
        for term in ('偏远', '手机信号', '无线网络', '2 人', '10–12 人', '3 间卫浴', '另付公用费', '包餐'):
            self.assertIn(term, str(r))

    def test_negative_arrival_and_amenities(self):
        r = logistics.inspect('Airport pickup is not provided. No utilities provided. '
                              'Meals are not included in rent. This is not a remote area. '
                              'Cell service is not limited. Housing is off site.', {})
        self.assertEqual(set(r['lines']), {8})
        self.assertFalse(r['issues'])
        self.assertIsNone(r['question'])
