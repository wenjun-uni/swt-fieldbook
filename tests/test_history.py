"""Public-source comparisons only. No test makes real network requests."""
import json
from pathlib import Path
import sys
from threading import Event
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / 'swt-fieldbook'
sys.path.insert(0, str(ROOT / 'scripts'))
import history
import market


class PublicHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogue = market.read('employers')
        cls.hits = market.query('OH', 'Sandusky', 'Cedar Point', 'Lifeguard', 2026)['公开岗位候选']

    def test_index_covers_exactly_public_pdfs(self):
        sources = [s for r in self.catalogue for s in (r, r.get('alternate')) if s and s['sha256']]
        index = json.loads(history.INDEX.read_text(encoding='utf-8'))['pdfs']
        self.assertEqual(set(index), {s['sha256'] for s in sources})
        self.assertEqual(len(index), 174)
        self.assertEqual(sum('weekly' in r for r in index.values()), 133)
        for record in index.values():
            self.assertIn(set(record), ({'count', 'pages'}, {'count', 'pages', 'weekly'}))
            if 'weekly' in record:
                amount = record['weekly']
                self.assertEqual(set(amount), {'amount', 'page'})
                self.assertGreater(amount['amount'], 0)
                self.assertIn(amount['page'], range(1, record['count'] + 1))
            self.assertGreater(record['count'], 0)
            self.assertEqual(record['count'], len(record['pages']))
            for digest in record['pages']:
                if digest is not None:
                    self.assertRegex(digest, '^[0-9a-f]{64}$')

    def test_one_season_expands_four(self):
        with patch.object(history.employers, 'recheck') as fetch:
            result = history.compare(self.hits, self.catalogue)
            fetch.assert_not_called()
        self.assertEqual(result['checks'], [])
        group, = result['groups']
        self.assertEqual([r['year'] for r in group['rows']], [2023, 2024, 2025, 2026])
        self.assertNotEqual(group['rows'][2]['sha256'], group['rows'][3]['sha256'])
        notes = ' '.join(group['notes'])
        for term in ['13.5→15', '2、4', '35→32', '40→32', '2025→2026', '8 页', '提取文字相同', '独立样本']:
            self.assertIn(term, notes)

    def test_listed_weekly_is_separate_and_citable(self):
        snapshot = json.dumps(self.catalogue)
        group, = history.compare(self.hits, self.catalogue)['groups']
        self.assertEqual(snapshot, json.dumps(self.catalogue))
        self.assertEqual([group['weekly'][r['id']] for r in group['rows']],
                         [{'amount': v, 'page': 2} for v in (472.5, 525, 448, 448)])
        issues = [s for s in group['notes'] if '表列比乘积' in s]
        self.assertEqual(len(issues), 2)
        for year, note in zip([2025, 2026], issues):
            for term in [str(year), 'p.2', '$448.00', '$15 × 预计平均 32', '$480.00', '低 $32.00', '无小费资格']:
                self.assertIn(term, note)

    def test_weekly_omissions_and_variants(self):
        groups = history.compare(self.catalogue, self.catalogue)['groups']
        self.assertEqual(sum(len(g['weekly']) for g in groups), 131)
        for group in groups:
            for row in group['rows']:
                if not row['sha256']:
                    self.assertNotIn(row['id'], group['weekly'])
                if row.get('alternate'):
                    self.assertIn('另一版 p.2 含小费预计周薪', ' '.join(group['notes']))
        self.assertTrue(any('差额不能当作小费' in n for g in groups for n in g['notes']))
        for bad in [dict(amount=150, page=0), dict(amount=300, page=4), dict(amount=True, page=1),
                    dict(amount=-100, page=2), dict(amount='unknown', page=1)]:
            self.assertIsNone(history._weekly({'sha256': 'x'}, {'x': {'count': 3, 'weekly': bad}}))

    def test_no_silent_merging(self):
        groups = history.compare(self.catalogue, self.catalogue)['groups']
        self.assertEqual(sum(len(g['rows']) > 1 for g in groups), 45)
        self.assertEqual(sum(len(g['rows']) for g in groups), len(self.catalogue))
        for group in groups:
            self.assertEqual(len({history.employers.series_key(x) for x in group['rows']}), 1)
        variants = [note for g in groups for note in g['notes'] if '异价' in note]
        self.assertEqual(len(variants), 2)
        self.assertTrue(any('$14.25/' in n and '$15/' in n for n in variants))
        self.assertTrue(any('$14/' in n and '$13/' in n for n in variants))

    def test_empty_or_incomplete_data_are_not_independent_evidence(self):
        self.assertFalse(history.compare([], self.catalogue, online=True)['groups'])
        hit = market.query('AK', 'Juneau', 'Aviator', 'front')['公开岗位候选']
        group, = history.compare(hit, self.catalogue)['groups']
        self.assertIn('仅一季', group['notes'][0])
        self.assertFalse(history._pages({'sha256': 'x'}, {'x': {'count': 2, 'pages': ['a' * 64, None]}}))
        self.assertNotIn('文字相同', history._difference((), ()))

    def test_missing_index_preserves_catalogue(self):
        with patch.object(history, 'INDEX', ROOT / 'does-not-exist.json'):
            result = history.compare(self.hits, self.catalogue)
        self.assertIn('索引缺失', ' '.join(result['notes']))
        self.assertEqual(len(result['groups'][0]['rows']), 4)
        self.assertEqual(result['groups'][0]['weekly'], {})
        self.assertNotIn('文字相同', ' '.join(result['groups'][0]['notes']))

    def test_online_allowlist_and_alternate(self):
        source = next(r for r in self.catalogue if r.get('alternate'))
        with patch.object(history.employers, 'recheck', return_value='PDF 已变动') as fetch:
            for mutation in [dict(source, url='https://www.speedwing.org/new.pdf'),
                             dict(source, alternate=dict(source['alternate'], url='https://example.org/')),
                             dict(source, rate=500)]:
                self.assertFalse(history.compare([mutation], [mutation], True)['checks'])
            history.compare([source], [source], online='false')
            fetch.assert_not_called()
            result = history.compare([source], [source], True)
            self.assertEqual({s['url'] for s in result['checks']}, {source['url'], source['alternate']['url']})
            self.assertIn('暂停引用', ' '.join(result['notes']))

    def test_online_limit(self):
        with patch.object(history.employers, 'recheck', return_value='未读取') as fetch:
            result = history.compare(self.catalogue, self.catalogue, True)
            self.assertEqual(fetch.call_count, 8)
            self.assertEqual(len(result['checks']), 8)

    def test_timeout(self):
        done = Event()
        with patch.object(history, 'WAIT_SECONDS', 0.01), patch.object(
                history.employers, 'recheck', side_effect=lambda item: done.wait(1)):
            try:
                result = history.compare(self.hits, self.catalogue, True)
                self.assertEqual(len(result['checks']), 4)
                self.assertTrue(all('超时' in x['status'] for x in result['checks']))
            finally:
                done.set()


if __name__ == '__main__':
    unittest.main()
