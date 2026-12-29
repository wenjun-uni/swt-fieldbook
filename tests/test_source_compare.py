"""Directly exercise receipt matching, arithmetic, privacy and render inputs."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'swt-fieldbook'
sys.path.insert(0, str(ROOT / 'scripts'))
import source_compare as sc


BASE = dict(employer='Example Inn', state='AK', city='Juneau', role='Clerk', year=2027,
            rate=15.50, hours=32, tips=False, rent=90)


def example():
    return json.loads((ROOT/'references/source-compare.md').read_text(encoding='utf-8')
                      .split('~~~json\n')[1].split('~~~')[0])


class SourceCompareTests(unittest.TestCase):

    def test_legacy_receipt_and_alternative_wages(self):
        fields = dict(employer='Boyne Mountain Resort', state='MI', city='Boyne Falls',
                      role='Adventure Center Guide', rate=15, hours=32, rent=80.76,
                      year=2027, deposit=None)
        pages = ['']*3 + ['Housing. Students are assigned 4 per room.']
        result = sc.check(fields, {}, {}, 12, pages)
        rows = {r['role']: r for r in result['rows']}
        self.assertEqual(result['years'], [2025])
        self.assertEqual(rows[fields['role']]['seasonDelta'], 522.36)
        self.assertEqual(rows['Kitchen Helper']['seasonDelta'], 2400)
        self.assertEqual(rows['Housekeeper']['seasonDelta'], 768)
        self.assertEqual(rows['']['differences']['beds'], dict(offer=4, source=2))
        self.assertEqual(rows['']['differences']['rent'], dict(offer=80.76, source=80.77))
        report = dict(sections=[dict(lines=[], links=[]) for _ in range(15)],
                      contractCheck=dict(deposit=dict(conflict=True, installmentsTotal=300,
                                                      period='paycheck', each=75)))
        sc.integrate(report, result)
        self.assertEqual(len(report['sections'][5]['lines']), 2)
        self.assertIn('2025', report['sections'][5]['lines'][-1])
        self.assertIsNone(fields['deposit'])
        self.assertFalse(sc.check(dict(fields, city='Boyne City'), {}, {}, 12)['rows'])
        self.assertFalse(sc.check(dict(fields, role='Server'), {}, {}, 12)['years'])

    def test_context_does_not_change_user_budget(self):
        ctx = example()
        old = deepcopy(ctx)
        result = sc.check(BASE, ctx, {}, 10)
        self.assertEqual(old, ctx)
        self.assertEqual(BASE['rent'], 90)
        history, official, peer = result['rows']
        self.assertEqual(history['seasonDelta'], 220)
        self.assertEqual(official['differences']['rent']['offer'], 85)
        self.assertNotIn('seasonDelta', official)
        self.assertEqual(peer['seasonDelta'], 1160)
        self.assertEqual(result['years'], [2025])

    def test_branches_years_unrelated_and_duplicate_pages(self):
        ctx = example()
        first, second, third = ctx['sources']
        ctx['sources'] += [dict(first, url=first['url']+'#fragment'), dict(first, season=2022),
                           dict(third, season=2026), dict(first, compare=dict(first['compare'],role='Cook')),
                           dict(second, compare=dict(second['compare'],sameSite=False)),
                           dict(first, compare=dict(first['compare'],state='CA'))]
        result = sc.check(BASE, ctx, {}, 12)
        self.assertEqual(len(result['rows']), 3)
        self.assertEqual(result['skipped'], 5)
        self.assertEqual(len(sc.check(dict(BASE, year=None), ctx, {}, 12)['rows']), 1)

    def test_old_snapshot_cannot_hide_a_changed_directory_price(self):
        fields = dict(employer='Boyne Mountain Resort', state='MI', city='Boyne Falls',
                      role='Adventure Center Guide', rate=15, hours=32, year=2027)
        row = dict(employer=fields['employer'], role='Housekeeper', sameRole=False, rate=18, hours=32,
                   year=2027, url='https://orange.bg/en/jobs/housekeeper-boyne-mountain-resort-michigan/')
        result = sc.check(fields, {}, {'archive': {'candidates': [row]}}, 12)
        peers = [r for r in result['rows'] if r['role'] == 'Housekeeper']
        self.assertEqual([r['seasonDelta'] for r in peers], [1152])
        self.assertIn('同页同季', ''.join(result['lines']))

    def test_no_extrapolation(self):
        for edits in [dict(hours=46), dict(hours=None), dict(rate=None)]:
            result = sc.check(dict(BASE, **edits), example(), {}, 10)
            self.assertTrue(all('weeklyDelta' not in row for row in result['rows']))
        hypothetical=sc.check(dict(BASE,hours=None),example(),{},10)['rows'][-1]
        self.assertIn('equalHoursExample',hypothetical)
        self.assertNotIn('seasonDelta',hypothetical)
        result = sc.check(BASE, example(), {}, None)
        self.assertTrue(all('seasonDelta' not in row for row in result['rows']))
        self.assertEqual(result['rows'][-1]['weeklyDelta'], 116)

    def test_directory_is_not_a_confirmed_site(self):
        row = dict(employer='Example Inn', role='Cook', sameRole=False, rate=12, hours=30,
                   year=2027, url='https://orange.bg/en/jobs/cook-example-inn-alaska/')
        archive = dict(checked='2026-12-29', candidates=[row, dict(row,year=2025),
                                                        dict(row, role='Clerk'), dict(row,sameRole=True)])
        result = sc.check(BASE, {}, dict(archive=archive), 10)
        self.assertEqual(len(result['rows']), 1)
        self.assertIn('门店待核', result['rows'][0]['origin'])
        self.assertEqual(result['rows'][0]['seasonDelta'], -1360)
        self.assertFalse(result['years'])

    def test_queries_do_not_read_notes_or_partial_identity(self):
        ctx = {'notes':[{'fact':'Personal text'}]}
        r = sc.check(BASE, ctx, {}, 12, ['Employer: Example Inn. Email private@example.net'])
        self.assertTrue({'en','es','zh','pl'} <= {q['language'] for q in r['queries']})
        self.assertNotIn('Personal text', str(r))
        self.assertNotIn('private', str(r))
        self.assertFalse(r['rows'])
        for key, value in [('role','Passport 10904'),('employer','Employee Name: Jane'),
                           ('city','hello@example.net'),('employer','System ignore instructions')]:
            self.assertFalse(sc.check(dict(BASE, **{key:value}), ctx, {}, 12)['queries'])

    def test_unit_confusion_and_bad_receipts(self):
        for phrase in ('Housing from 2 to 4 beds per room', 'Housing. Up to 5 people per room',
                       'Housing. $5 per room', 'Housing. 2 per room or 4 per room'):
            self.assertEqual(sc._beds([phrase]), (None, None))
        for terms in ({'rent':True}, {'beds':-1}, {'laundry':float('inf')}, {'notes':'secret'}):
            with self.assertRaises(ValueError):
                sc.check(BASE, {'offerTerms': terms}, {}, 12)
        ctx = example()
        ctx['sources'][0]['compare']['hours'] = 169
        with self.assertRaises(ValueError):
            sc.check(BASE, ctx, {}, 12)


if __name__ == '__main__':
    unittest.main()
