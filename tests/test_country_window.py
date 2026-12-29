"""Program windows are independent of finance. All applicant dates here are hypothetical."""
from datetime import date
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'swt-fieldbook' / 'scripts'))
from country_window import _TABLE, check, over_limit

OFFER = dict(year=2027, earliestStart='2027-06-11', latestStart='2027-06-25',
             earliestEnd='2027-09-10', latestEnd='2027-10-08')


class TestCountryWindow(unittest.TestCase):
    def test_snapshot_rows(self):
        rows = _TABLE['rows']
        self.assertEqual(len(rows), 130)
        for col in range(3):
            self.assertEqual(len({row[col] for row in rows}), 125)
        self.assertEqual({r[5] for r in rows}, set(range(1, 7)))
        for label, code, zh, start, end, page in rows:
            a = '2027-' + start
            b = ('2028-' if end < start else '2027-') + end
            self.assertLess(date.fromisoformat(a), date.fromisoformat(b))
            for name in (label, code, zh):
                r = check(dict(start=a, end=a), {'country': name})
                self.assertEqual(r['country'], label)
                self.assertIn([a, b], [m['season'] for m in r['matches']])
                self.assertTrue(r['links'][0]['url'].endswith(f'#page={page}'))

    def test_no_language_inference(self):
        r = check(OFFER, {})
        self.assertEqual(r['status'], 'example')
        self.assertIsNone(r['country'])
        self.assertIsNone(r['bounds'])
        self.assertEqual(r['matches'][0]['bounds']['latestEnd'], '2027-09-15')
        r = check(dict(start='2027-05-20', end='2027-08-12'), {})
        self.assertFalse(r['matches'])
        self.assertFalse(r['block'])

    def test_confirmed_calendar(self):
        r = check(OFFER, {'country': '中国', 'windows': {
            'break': ['2027-06-17', '2027-09-14'], 'program': ['2027-06-18', '2027-09-14'],
            'onsite': ['2027-06-13', '2027-09-12']}})
        self.assertEqual(r['status'], 'match')
        self.assertEqual(r['bounds'], dict(earliestStart='2027-06-18', latestStart='2027-06-25',
                                           earliestEnd='2027-09-10', latestEnd='2027-09-12'))
        self.assertFalse(r['missing'])
        self.assertFalse(r['block'])

    def test_no_truncating_fixed_offer(self):
        for windows in ({'offer': ['2027-06-19', '2027-09-16']},
                        {'break': ['2027-06-01', '2027-09-09']},
                        {'program': ['2027-06-26', '2027-09-30']}):
            r = check(OFFER, {'country': 'China', 'windows': windows})
            self.assertEqual(r['status'], 'conflict')
            self.assertTrue(r['block'])
            self.assertFalse(r['bounds'])
        self.assertTrue(check(dict(start='2027-05-30', end='2027-08-30'),
                              {'country': 'CN'})['block'])

    def test_unknown_row_and_other_year(self):
        for offer, country in ((OFFER, 'Not listed'), (dict(OFFER, year=2028), 'China'),
                               (dict(start='2026-06-01', end='2026-08-01'), 'cn')):
            r = check(offer, {'country': country})
            self.assertEqual(r['status'], 'unresolved')
            self.assertFalse(r['example'])
            self.assertFalse(r['matches'])

    def test_manual_season_window(self):
        r = check(dict(OFFER, year=None), {'windows': {'season': ['2027-06-13', '2027-09-11']}})
        self.assertEqual(r['bounds']['earliestStart'], '2027-06-13')
        self.assertEqual(r['bounds']['latestEnd'], '2027-09-11')
        self.assertFalse(r['example'])

    def test_multiple_rows_are_never_spliced(self):
        r = check(dict(start='2027-03-06', end='2027-06-22'), {'country': 'Japan'})
        self.assertEqual(r['status'], 'conflict')
        r = check(dict(start='2027-05-10', end='2027-07-22'), {'country': 'Thailand'})
        self.assertEqual(r['status'], 'multiple')
        self.assertTrue(r['block'])
        self.assertIsNone(r['bounds'])
        self.assertEqual(len(r['matches']), 2)

    def test_exact_season_selects_matching_row(self):
        r = check(dict(start='2027-05-10', end='2027-07-22'),
                  {'country': 'Thailand', 'windows': {'season': ['2027-05-07', '2027-09-07']}})
        self.assertEqual(r['status'], 'match')
        self.assertEqual(len(r['matches']), 1)

    def test_ds_program_must_also_fit_duration(self):
        r = check(OFFER, {'country': 'cn', 'windows': {'program': ['2027-05-01', '2027-10-15']}})
        self.assertTrue(r['block'])
        self.assertIsNone(r['bounds'])

    def test_cross_year(self):
        r = check(dict(start='2027-12-19', end='2028-03-06'), {'country': 'Malaysia'})
        self.assertEqual(r['status'], 'match')
        self.assertEqual(r['matches'][0]['season'], ['2027-11-25', '2028-03-15'])
        self.assertEqual(r['bounds']['latestEnd'], '2028-03-06')

    def test_four_calendar_months(self):
        self.assertFalse(over_limit('2027-10-31', '2028-02-29'))
        self.assertTrue(over_limit('2027-10-31', '2028-03-01'))
        r = check(dict(start='2027-04-15', end='2027-09-10'), {'country': 'Canada'})
        self.assertTrue(r['block'])
        r = check(dict(OFFER, earliestStart='2027-04-15', latestStart='2027-05-24'), {'country': 'ca'})
        self.assertEqual(r['bounds']['earliestStart'], '2027-05-10')

    def test_unconfirmed_change_vs_reviewed_pair(self):
        pair = ['2027-06-02', '2027-08-24']
        context = {'country': 'CN', 'windows': {'offer': pair}}
        r = check(OFFER, context)
        self.assertEqual(r['status'], 'conflict')
        self.assertTrue(r['block'])
        self.assertIsNone(r['bounds'])
        self.assertIn('书面更新', ''.join(r['lines']))
        revised = dict(start=pair[0], end=pair[1])
        r = check(dict(OFFER, **revised), dict(context, fields=revised))
        self.assertFalse(r['block'])
        self.assertEqual(r['bounds']['latestEnd'], pair[1])
        self.assertIn('超出原件范围', ''.join(r['lines']))
        self.assertIn('人工复核', ''.join(r['lines']))

    def test_whole_program_check_not_just_job(self):
        for ctx in (
            {'country':'CN', 'windows': {'program': ['2027-06-10', '2027-09-16']}},
            {'country':'CN', 'windows': {'program': ['2027-06-17', '2027-09-13'],
                                          'break': ['2027-06-18', '2027-09-14']}},
            {'windows': {'season': ['2027-06-01', '2027-09-15'],
                         'program': ['2027-05-31', '2027-09-12']}},
        ):
            r = check(OFFER, ctx)
            self.assertEqual(r['status'], 'conflict')
            self.assertTrue(r['block'])
            self.assertIsNone(r['bounds'])
            self.assertFalse(r['matches'])
        # A conditional China illustration alone must never veto the user's timeline.
        r = check(OFFER, {'windows': {'program': ['2027-06-10', '2027-09-16']}})
        self.assertFalse(r['block'])
        r = check(dict(start='2027-05-10', end='2027-07-22'),
                  {'country': 'Thailand', 'windows': {'program': ['2027-04-10', '2027-07-31']}})
        self.assertEqual(r['status'], 'match')
        self.assertEqual(r['matches'][0]['season'], ['2027-03-07', '2027-08-01'])

    def test_confirmed_cross_year_anchor(self):
        for year, status in ((2026, 'unresolved'), (2027, 'match')):
            start, end = f'{year+1}-01-02', f'{year+1}-03-26'
            ctx = {'country': 'Argentina', 'windows': {
                'season': [f'{year}-12-01', f'{year+1}-04-01'],
                'program': [start, end]}}
            r = check(dict(start=start, end=end, year=year+1), ctx)
            self.assertEqual(r['status'], status)
            self.assertFalse(r['block'])
            self.assertEqual(r['bounds']['earliestStart'], start)
            self.assertEqual(r['bounds']['latestEnd'], end)

    def test_season_cashflow_respects_calendar_decision(self):
        import analyze_offer
        body = """Work and Travel USA
Employer: Sample Summit
Position: Guide
Location: Boyne Falls, MI
Hourly wage: $15
Average hours/week: 32
Eligible for tips: No
Earliest Start Date: 06/11/2027
Latest Start Date: 06/25/2027
Earliest End Date: 09/10/2027
Latest End Date: 10/08/2027
"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'test.txt'
            path.write_text(body, encoding='utf-8')

            def season(**extra):
                r = analyze_offer.create(path, dict(country='CN', **extra))['report']
                return r['seasonPath']

            dates = ['2027-06-02', '2027-08-24']
            self.assertFalse(season(windows={'offer': dates})['cases'])
            self.assertFalse(season(windows={'program': ['2027-05-30', '2027-09-20']})['cases'])
            revised = season(fields={'start': dates[0], 'end': dates[1]})
            self.assertEqual((revised['start'], revised['end']), tuple(dates))
            self.assertEqual(revised['weeks'], 12)
            self.assertTrue(revised['cases'])

    def test_missing_or_invalid(self):
        self.assertEqual(check({'year': 2027}, {'country': 'CN'})['status'], 'unresolved')
        self.assertTrue(check(OFFER, {'windows': {'break': ['bad', 'bad']}})['block'])
        self.assertTrue(check(dict(OFFER, latestStart='2027-06-10'), {})['block'])
        self.assertTrue(check(dict(start='2027-06-01', end='2027-09-10'),
                              {'windows': {'offer': ['2027-06-02', '2027-09-10']}})['block'])
        with self.assertRaises(ValueError):
            check(OFFER, {'country': ['cn']})


if __name__ == '__main__':
    unittest.main()
