"""Separate customer-side charges, earned compensation, and the offer model."""
from copy import deepcopy
from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'swt-fieldbook'
sys.path.insert(0, str(ROOT / 'scripts'))
import pay_components as pc
import offer_reader


class ComponentTests(unittest.TestCase):
    def test_doc_example_and_independence(self):
        md = (ROOT/'references/pay-components.md').read_text(encoding='utf8')
        ctx = json.loads(md.split('~~~json')[1].split('~~~')[0])
        report = dict(data={'rate': 14}, seasonPath={'weeks': 12}, finance={'net': 2000})
        before = deepcopy((ctx, report))
        got = pc.analyze([], {}, ctx, report)
        json.dumps(got, allow_nan=False)
        self.assertEqual(got['scenario'], dict(retainedTips=140, charged=180, servicePaid=45,
                                               commission=25, bonus=20, includable=90, additionalOT=5))
        self.assertEqual((ctx,report), before)

    def test_customer_and_staff_are_separate(self):
        source = dict(title='Dining menu', season=2026, chargePct=18, url='https://example.org/menu')
        ref = dict(employerEvidence=dict(menuSignals=[source]))
        x = pc.analyze(['A tipped position'], {}, {}, ref)
        self.assertEqual(x['scenario'], {})
        self.assertIn(source['url'], [a['url'] for a in x['links']])
        ctx = dict(sources=[source], payComponents=dict(menuSource=1, eligibleSales=1234, chargePct=18))
        y = pc.analyze([], {}, ctx, ref)
        self.assertEqual(y['scenario'], dict(charged=222.12))
        self.assertEqual([a['url'] for a in y['links']].count(source['url']), 1)

    def test_numeric_provenance_and_percentages(self):
        text = ['Taxes 6%. Automatic gratuity of 18%. Tips are pooled.',
                'You keep 60% of your tips. You receive 10% of the service charge. 4% commission.']
        out = pc.analyze(text, {}, {}, {})
        for key, page, pct in [('chargePct',1,18), ('commissionPct',2,4), ('sharePct',2,10), ('tipKeepPct',2,60)]:
            self.assertEqual(out['signals'][key], [dict(page=page,pct=pct)])
        self.assertEqual(out['signals']['pool'], [1])
        self.assertFalse(out['scenario'])
        self.assertNotIn('chargePct',pc.analyze(['Sales tax: 7% Service charge applies'],{}, {}, {})['signals'])

    def test_pay_only_on_retained_shares(self):
        x = dict(servicePaid=0, retainedTips=103, bonus=120, hours=40, overtimeHours=4)
        out = pc.analyze([], {}, {'payComponents':x}, {})['scenario']
        self.assertEqual(out['additionalOT'], 6)
        self.assertEqual(out['servicePaid'], 0)
        y = pc.analyze([],{},dict(payComponents=dict(grossTips=200)),{})['scenario']
        self.assertNotIn('retainedTips', y)
        self.assertFalse(pc.analyze([],{},dict(payComponents=dict(hours=45,retainedTips=200)),{})['scenario'].get('additionalOT'))

    def test_reject_malformed_or_duplicate_values(self):
        for bad in [dict(hours=49, overtimeHours=50), dict(hours=0), dict(overtimeHours=2),
                    dict(retainedTips=20, grossTips=200), dict(sharePct=1,servicePaid=4),
                    dict(menuSource=1), dict(commission=-1), dict(eligibleSales='200'),
                    dict(chargePct=101), dict(tipKeepPct=True), dict(hours=float('nan')),dict(foo='x')]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pc.analyze([],{},dict(payComponents=bad),{})

    def test_official_delta_and_no_collisions(self):
        dr = dict(rate=dict(offer=15,source=16))
        rows = [dict(kind=k, differences=dr) for k in ('peer','history','official')]
        r = dict(seasonPath=dict(weeks=16),sourceCompare=dict(rows=rows))
        a = pc.analyze(['plus tips'], dict(hours=46), {}, r)
        self.assertEqual(len(a['comparisons']),1)
        self.assertEqual(a['comparisons'][0]['season'],640)
        rows[-1]['differences']['rate']['source']=14
        b = pc.analyze(['Salary including commission'], {}, {}, r)
        self.assertNotIn('season', b['comparisons'][0])
        self.assertEqual(pc.analyze([], dict(hours=30), {}, r)['comparisons'][0]['weekly'],-30)

    def test_credential_template_and_negative_evidence(self):
        x = pc.analyze(['TIPS certification. 3% housing service charge. Bonus: No. Eligible for Tips: No.',
                        'Estimated weekly wages including tips: $525'], dict(tips=False), {}, {})
        self.assertEqual(x['signals'], {'weeklyBox':[2]})
        self.assertFalse(x['alerts'])
        x = pc.analyze(['Tips not included. Estimated weekly pay including tips: $330'], {}, {}, {})
        self.assertTrue(x['alerts'])
        self.assertNotIn('bundled', x['signals'])

    def test_hourly_amount_including_variable_pay(self):
        for suffix in ['including commissions','with service charges','inclusive of mandatory gratuities']:
            line = 'Hourly Wage: $18 '+suffix
            self.assertTrue(pc.analyze([line],{}, {}, {})['signals'].get('bundled'))
            self.assertIsNone(offer_reader.read_text(line)['fields']['rate'], suffix)
        self.assertEqual(offer_reader.read_text('Hourly Wage: $18 plus commission')['fields']['rate'],18)
