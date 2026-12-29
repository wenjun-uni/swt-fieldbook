"""Synthetic English contract fragments. No external documents required."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'swt-fieldbook' / 'scripts'))
import lease
import offer_reader


def parse(text, **fields):
    return lease.parse(text, fields, [])


class LeaseTest(unittest.TestCase):
    def test_alternatives_and_misleading_weekly_label(self):
        body = ("First rent payment of $750 and a security deposit of $300 due upon arrival. "
                "A total of $1050 is due at move in.\nJune 7: $750\nJuly 7: $750\n"
                "August DAY: $750\nTotal rent for the season is $3000.\n"
                "USD 3,000.00\nEstimated Weekly Cost:\n")
        r = offer_reader.read_text("Accommodation Option: A\n\f" + body.replace("DAY", "7") +
                                   "Accomodation Option: B\n\f" + body.replace("DAY", "5"))
        out = r["lease"]
        self.assertEqual((out["mode"],out["total"],out["deposit"],out["depositDue"]),
                         ("season",3000,300,"arrival"))
        self.assertIsNone(r['fields']['rent'])
        self.assertFalse(any(t["key"]=="rent" for t in r["terms"]))
        self.assertIn('lease_dates', [i['code'] for i in out['issues']])
        self.assertEqual([o['pages'] for o in out['options']], [[2],[3]])
        self.assertEqual([o['payments'][-1]['due'] for o in out['options']], ['08-07','08-05'])
        self.assertTrue(all(o['complete'] and o['paidTotal']==3000 for o in out['options']))

    def test_unequal_payments_split_across_pages(self):
        text = ("Housing Option 1\nRent for the entire stay:\nUSD 1,200.50 per person\n"
                "Security deposit: $100 due May 2, 2028.\n$200.25 upon arrival\n"
                "\fJune 5th: 300.25\n07/02/28 - USD 400\n2028-08-08: $300")
        out = parse(text, year=2028)
        self.assertEqual(out['depositDue'], '2028-05-02')
        o = out['options'][0]
        self.assertEqual(o['basis'], 'person')
        self.assertEqual(o['paidTotal'], 1200.5)
        self.assertTrue(o['complete'])
        self.assertEqual([p['page'] for p in o['payments']], [1,2,2,2])
        self.assertEqual([p['due'] for p in o['payments']],
                         ['arrival','2028-06-05','2028-07-02','2028-08-08'])

    def test_room_total_is_not_per_person(self):
        out = parse('Housing for the full season: $4,000 per apartment. 4 occupants.')
        self.assertIsNone(out['total'])
        self.assertTrue(out['suppressWeekly'])
        self.assertEqual(out['options'][0]['basis'], 'room')

    def test_conflicting_or_inclusive_prices(self):
        for t in ('Total rent $1600. Weekly rent $130.',
                  'Housing option A: Total rent $1750\nHousing option B: Total rent $1650',
                  'Total rent $1800 including a $300 security deposit.',
                  'Seasonal rents are up to $1950, paid in 8-10 installments.'):
            with self.subTest(t=t):
                r = parse(t)
                self.assertIsNone(r['total'])
                self.assertEqual(r['mode'], 'conflict')
                self.assertTrue(r['suppressWeekly'])

    def test_incomplete_not_silently_normalized(self):
        for final in ('', 'July 32: $500', 'July 10: $400', 'July 10: $600'):
            r = parse("Total rent $1,000\nJune 10: $500\n"+final)
            self.assertEqual(r['total'], 1000)
            self.assertFalse(r['options'][0]['complete'])
            self.assertIn('lease_schedule', [i['code'] for i in r['issues']])

    def test_repeated_page_same_bill(self):
        page = "Housing option 1: Rent for the summer $1050\nJun. 8: $550\nJuly 8: $500"
        r = parse(page+'\f'+page, year=2029)
        self.assertEqual(len(r['options']),1)
        self.assertEqual(r['options'][0]['paidTotal'],1050)
        self.assertTrue(r['options'][0]['complete'])

    def test_normal_weekly_and_nonhousing_content(self):
        for tail in ('Wage payment schedule: Weekly.\nJun 20: $200 bonus.',
                     'After-hours accommodation: Inn 513 Water St\nCheck in 3:45 pm',
                     'Arrive before the DS 2019 start date.\nSummer 2027',
                     'Housing deposit $175 due on arrival.\nUniform in two installments.',
                     '$100 - administrative fee $165 - weekly rent total due upon arrival $265'):
            with self.subTest(tail=tail):
                r = parse('Rent is $165 per person per week.\n'+tail, rent=165)
                self.assertEqual(r['mode'], 'weekly')
                self.assertFalse(r['suppressWeekly'])
        self.assertEqual(parse('Uniform $100 in installments. June 10: $50.')['mode'], 'none')

    def test_no_raw_data_no_mutation(self):
        text = "Address: 482 Private Road\nHousing for the summer $1350\nSecurity deposit $200"
        fields = {'rent':1350,'deposit':200}
        terms = [{'key':'rent','value':1350,'page':1}]
        old = copy.deepcopy((fields,terms))
        out = lease.parse(text, fields, terms)
        self.assertNotIn('Private', str(out))
        self.assertEqual((fields,terms), old)
        self.assertEqual(out['depositDue'], 'unknown')

    def test_moveout_deadline(self):
        r = parse('Housing: $125/week.\fYou must vacate the housing within 48 hours of termination.')
        self.assertTrue(any(i['code']=='lease_exit' and i['pages']==[2] and '48' in i['message']
                            for i in r['issues']))

    def test_daily_weekly_consistency(self):
        self.assertFalse(parse("Housing $15/day ($105/week)")['suppressWeekly'])
        for alternative in ('Housing $20/day', 'Rent $420 per month'):
            out = parse(alternative, rent=105)
            self.assertEqual(out['mode'], 'conflict')
            self.assertTrue(out['suppressWeekly'])
        out = parse("Housing is $15 per day.\nRent $105/week for the summer.", rent=105)
        self.assertIn('lease_daily', [i['code'] for i in out['issues']])
        self.assertEqual(out['mode'], 'weekly')

    def test_inline_schedule_and_arrival_total(self):
        out = parse('Rent $2000 for the season: $500 due on arrival, $500 June 5, $500 July 5, $500 August 5.')
        self.assertTrue(out['options'][0]['complete'])
        out = parse('Seasonal rent $1500. A total of $700 including a $200 security deposit and '
                    '$500 rent due upon arrival. June 8 $1000.')
        self.assertEqual(out['options'][0]['paidTotal'], 1500)
        self.assertTrue(out['options'][0]['complete'])
        self.assertEqual(out['deposit'],200)

    def test_deposit_due_before_arrival_is_not_assumed(self):
        out = parse('Rent per lease $1200. The $200 deposit must be paid prior to arrival.')
        self.assertEqual(out['deposit'],200)
        self.assertEqual(out['depositDue'],'unknown')
        self.assertEqual(out['total'],1200)
