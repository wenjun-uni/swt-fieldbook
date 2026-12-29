import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
from market import employers,query,read

class Facts(unittest.TestCase):
    def test_offers(self):
        rows=read('employers')
        employers.validate(rows)
        self.assertEqual((len(rows), len(set(x['employer'] for x in rows)),sum(x['previousHours'] is not None for x in rows)),(259,157,131))
        self.assertEqual(len({x['state'] for x in rows}),32)
        self.assertEqual(sum(x['sha256'] is not None for x in rows),172)
        self.assertFalse(any(x['kind']!='offer' for x in rows))

    def test_ocean_city(self):
        r=query('md',' ocean  city ',employer='dunes suites',days=5,rides=2,household=1)
        self.assertEqual(r['公开岗位候选'][0]['previousHours'],35)
        self.assertEqual(len(r['公开岗位候选']),2)
        self.assertEqual(r['食品参考']['mainlandReferences'],['70.56','88.68'])
        self.assertEqual(r['可能相关线路'][0]['普通票假设周费不计月票'],20)
        self.assertEqual(r['住房背景']['data']['median'],1159)

    def test_juneau(self):
        r=query('AK','Juneau',role='front')
        self.assertEqual(r['公开岗位候选'][0]['previousHours'],None)
        self.assertEqual(r['公开岗位候选'][0]['rent'],140)
        self.assertEqual(r['食品参考']['地区指数'][1],128.4)
        self.assertEqual(r['住房背景']['data']['median'],1444)
        self.assertNotIn('mainlandReferences',r['食品参考'])
        self.assertIn('当地限制',r['食品参考'])
        self.assertEqual(len(query('AK','Juneau',year=2026)['公开岗位候选']),2)

    def test_same_name(self):
        r=query('NJ','Ocean City')
        self.assertEqual(r['住房背景']['data']['fips'],'34009')
        self.assertFalse(r['公开岗位候选'])
        self.assertFalse(r['可能相关线路'])

    def test_temporary_fare(self):
        r=query('NV','Stateline',county='06017',days=4,rides=2)
        self.assertNotIn('普通票假设周费不计月票',r['可能相关线路'][0])
        self.assertEqual(r['住房背景']['state'],'CA')

    def test_all_counties_and_routes(self):
        acs,prices=read('costs'),read('prices')
        for ab,cities in prices['countyHints'].items():
            for k in cities.values():
                self.assertIn(k,[row[0] for row in acs['states'][ab]])
        self.assertTrue(all(r['url'].startswith('https://') for r in prices['routes']))

    def test_missing(self):
        for invalid in [dict(days=4),dict(household=0),dict(county='00000'),dict(days=8,rides=2)]:
            with self.assertRaises(ValueError):
                query('MD','Ocean City',**invalid)
        self.assertEqual(query('ME','Bar Harbor',days=3,rides=2)['可能相关线路'][0]['普通票假设周费不计月票'],0)
