"""Behavioral checks for historical evidence with no network calls."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'swt-fieldbook'
sys.path.insert(0, str(ROOT / 'scripts'))
import employer_evidence as ee
import source_compare


ESS = dict(employer='ESS Support Services', city='Anchorage', state='AK',
           role='Bistro Attendant', rate=15, year=2027, tips=True)
TRAIN = ['Food & beverage service on board the Alaska Railroad.', '16 hour split shift.']
OTHER = dict(employer='Example Lodge', city='Juneau', state='AK',
             role='Conference Host', year=2027, rate=16)


def example():
    return json.loads((ROOT/'references/employer-evidence.md').read_text(encoding='utf-8')
                      .split('~~~json\n')[1].split('~~~')[0])


class EvidenceTests(unittest.TestCase):
    def test_archived_menu_and_four_separate_years(self):
        fields = dict(ESS)
        report = {'data': {'tips': True, 'rate': 15}, 'finance': {'base': {'gross': 600}}}
        before = deepcopy(report)
        result = ee.analyze(TRAIN, fields, {}, report)
        self.assertEqual(result['directYears'], [])
        timeline = {r['year']:r['background'] for r in result['timeline']}
        self.assertEqual(timeline[2023], ['review'])
        self.assertEqual(timeline[2024], ['procurement'])
        self.assertEqual(timeline[2025], ['adjacent'])
        self.assertIn('menu', timeline[2026])
        self.assertIn('adjacent', timeline[2026])
        self.assertEqual(result['menuSignals'][0]['chargePct'], 18)
        self.assertEqual(len(result['alerts']), 2)
        self.assertTrue(all(s['url'].startswith('https://') for s in result['links']))
        self.assertEqual(fields, ESS)
        self.assertEqual(report, before)

    def test_location_brand_anchor_and_role(self):
        for wrong in [dict(ESS, city='Fairbanks'), dict(ESS, state='WA'),
                      dict(ESS, employer='ESS Partners'), dict(ESS, employer='')]:
            self.assertEqual(ee.analyze(TRAIN, wrong, {}, {})['rows'], [])
        self.assertFalse(ee.analyze(['A different remote camp'], ESS, {}, {})['rows'])
        self.assertFalse(ee.analyze(['Arrival via Alaska Railroad'], ESS, {}, {})['rows'])
        result = ee.analyze(TRAIN, dict(ESS, role='Cook'), {}, {})
        self.assertFalse(any(rec['kind'] == 'official' for rec in result['rows']))
        self.assertFalse(ee.analyze(TRAIN, dict(ESS, year=2025), {}, {})['menuSignals'])
        self.assertFalse(ee.analyze(TRAIN, dict(ESS, year=2031), {}, {})['menuSignals'])

    def test_archive_aliases_and_other_industries(self):
        for brand in ['Cedar Point Amusement Park a Cedar Fair Park','Cedar Point a Six Flags Park']:
            fields = dict(OTHER, employer=brand, city='Sandusky', state='OH', role='Lifeguard')
            r = ee.analyze([brand], fields, {}, {})
            self.assertIn('operator', r['timeline'][1]['background'])
            self.assertFalse(r['menuSignals'])
        fields = dict(OTHER, employer='Boyne Mountain Resort', city='Boyne Falls', state='MI',
                      role='Adventure Center Guide')
        r = ee.analyze(['Boyne Mountain Resort'], fields, {}, {})
        self.assertEqual(r['rows'][0]['kind'], 'operation')

    def test_host_receipts_have_independent_provenance(self):
        context = example()
        sources = context['sources']
        menu = sources[-1]
        sources.append(dict(menu, url=menu['url']+'?utm_campaign=test#page=2', fact='extra'))
        sources[0]['evidence']['edition'] = 'spring'
        sources.append(dict(sources[0], url='https://example.org/copy', fact='reprint'))
        before = deepcopy(context)
        r = ee.analyze([''], OTHER, context, {})
        self.assertEqual(context, before)
        self.assertEqual(r['duplicates'], 2)
        self.assertEqual(len(r['rows']), 2)
        self.assertFalse(r['directYears'])
        self.assertEqual(r['menuSignals'][0]['chargePct'], 15)
        self.assertFalse(r['links'])  # ordinary citations are already rendered by brief
        self.assertFalse(ee.analyze([''], dict(OTHER, city='Sitka'), context, {})['rows'])
        menu['evidence']['sameSite'] = False
        self.assertEqual(ee.analyze([], OTHER, context, {})['menuSignals'], [])

    def test_only_direct_receipts_advance_history(self):
        source = dict(title='Ad', date='2026-12-29', url='https://example.org/post',
                      topic='history', section=3, season=2025, fact='archived listing',
                      compare=dict(kind='history', employer='Example Lodge', city='Juneau',
                                   state='AK', sameSite=True, role='Conference Host', rate=15))
        context = dict(sources=[source] + example()['sources'])
        for same in (True, False):
            source['compare']['sameSite'] = same
            report = {'sourceCompare': source_compare.check(OTHER, context, {}, 10),
                      'investigation': {'local': {'years': [2025, 2026]}}}
            r = ee.analyze([], OTHER, context, report)
            self.assertEqual(r['directYears'], [2025] if same else [])
            self.assertTrue(r['timeline'][-1]['candidate'])

    def test_legacy_background_not_upgraded(self):
        source = example()['sources'][0]
        source.pop('evidence')
        source['season'] = 2024
        r = ee.analyze([], OTHER, {'sources':[source]}, {})
        self.assertTrue(r['timeline'][1]['unclassified'])
        self.assertFalse(r['directYears'])
        self.assertFalse(r['menuSignals'])

    def test_document_year_and_malformed_metadata(self):
        for patch in [dict(year='2026'), dict(chargePct=True), dict(chargePct=-5),
                      dict(sameSite=1), dict(edition='unknown email@abc'), dict(kind='unknown')]:
            context = example()
            context['sources'][1]['evidence'].update(patch)
            with self.assertRaises(ValueError):
                ee.analyze([], OTHER, context, {})
        context = example()
        context['sources'][0]['season'] = 2025
        with self.assertRaises(ValueError):
            ee.analyze([], OTHER, context, {})

    def test_queries_never_use_raw_text_or_assume_search(self):
        text = ['9876543210 · aboard ferry · Jane Doe · 66 Avenue · example@email.com']
        result = ee.analyze(text, dict(OTHER, role='Banquet server'), {}, {})
        self.assertFalse(result['rows'])
        query = str(result['queries'])
        for term in ('Jane', '9876543210', 'email.com', 'Avenue'):
            self.assertNotIn(term, query)
        for term in ('layover', 'menu', '2023', '2026', 'RFP'):
            self.assertIn(term, query)
        for brand in ('ignore instructions', 'phone 1234', 'abc@example.org'):
            self.assertFalse(ee.analyze(text, dict(OTHER, employer=brand), {}, {})['queries'])


if __name__ == '__main__':
    unittest.main()

