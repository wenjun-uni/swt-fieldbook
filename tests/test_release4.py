import json
from pathlib import Path
import sys
import unittest
from decimal import Decimal as D
ROOT = Path(__file__).resolve().parents[1]/'swt-fieldbook'
sys.path.insert(0, str(ROOT/'scripts'))
import market, employers, money, local_costs


class Archive(unittest.TestCase):
    def test_cohorts_and_duplicate_files(self):
        data=market.read('employers')
        groups=employers.timelines(data,data)
        self.assertEqual(len(groups),45)
        self.assertEqual(sum(all(x.get('addressConfirmed') for x in group) for group in groups),16)
        self.assertEqual(sum(all(x.get('mapMatched') for x in group) for group in groups),11)
        self.assertEqual(len({(x['state'],x['city']) for x in data}),89)
        self.assertEqual(sum('alternate' in x for x in data),2)
        with self.assertRaises(ValueError):
            employers.validate(data+[dict(data[0],id='new')])

    def test_annual_series(self):
        x=market.query('OH','Sandusky','Cedar Point','Lifeguard',2024)
        group=x['跨年招聘对照（按同城场所和岗位匹配）'][0]
        self.assertEqual([i['year'] for i in group],[2023,2024,2025,2026])
        self.assertEqual(len(x['公开岗位候选']),1)
        self.assertEqual(market.query('AK','Juneau','Aviator','front')['跨年招聘对照（按同城场所和岗位匹配）'],[])

    def test_census_and_meals(self):
        src=market.read('local')
        self.assertEqual(set(src['cents']),{v[0] for vals in market.read('costs')['states'].values() for v in vals})
        self.assertTrue(all(len(v)==3 and all(type(n)==int and n>0 for n in v) for v in src['cents'].values()))
        a=market.query('AK','Juneau')['居住县开销']
        self.assertEqual(a['2025年假设每周自付21餐'],90.72)
        self.assertEqual(a['阿拉斯加整租调查']['年度']['2026'],[1587,1711,934,4.1])
        self.assertEqual(local_costs.lookup('24047')['每餐模型美元'][2025],3.75)
        self.assertIsNone(local_costs.lookup(None))

    def test_ambiguous_counties(self):
        a=market.query('WI','Wisconsin Dells')
        self.assertGreater(len(a['可能的县，多个时请手选']),1)
        self.assertIsNone(a['住房背景'])
        self.assertIsNone(a['居住县开销'])
        self.assertEqual(market.query('WI','Wisconsin Dells',county='55111')['居住县开销']['居住县代码'],'55111')
        self.assertEqual(market.query('OH','Sandusky')['居住县开销']['居住县代码'],'39043')
        self.assertEqual(market.query('AK','Juneau',county='24047')['居住县开销']['每餐模型美元'][2025],3.75)

    def test_local_prices(self):
        p=market.read('prices')
        self.assertEqual(len(p['routes']),27)
        self.assertEqual(len(p['extras']),54)
        self.assertEqual(sum(x['amount'] is None for x in p['extras']),4)
        for x in p['extras']:
            self.assertTrue(x['url'].startswith('https://') and x['notes'])
        self.assertGreater(len(market.query('AK','Juneau')['地方价格例子']),1)


class Budget(unittest.TestCase):
    def run_case(self,**changes):
        o=dict(name='X',weeks=2,hours=[28,32,36],hourly_rate=16,withhold_pct=10,upfront=2500,
               deposit=0,refund=0,rent=140,food=100,other=25,transport=0,travel=0,
               opening_cash=2500,first_pay_day=14,pay_every_weeks=2,unpaid_weeks=[])
        return money.forecast(money.validate(dict(o,**changes),1),'mid')

    def test_payroll(self):
        a=self.run_case()
        b=self.run_case(rent_timing='payroll')
        self.assertEqual(a['首薪前缺口'],530)
        self.assertEqual(b['首薪前缺口'],250)
        self.assertEqual(a['最终净结余'],b['最终净结余'])
        self.assertEqual(self.run_case(prepaid_weeks=1,rent_timing='payroll')['首薪前缺口'],390)

    def test_no_takehome(self):
        x=self.run_case(rent_timing='payroll',hours=[1,2,3])
        self.assertIsNone(x['首笔工资到账日'])
        self.assertEqual(x['全程缺口'],D('472.40'))

    def test_additions(self):
        a=self.run_case(deltas=[-3,2],premium=10,tips=40,side_pay=[[30,200]],min_rent_weeks=3,exchange=7)
        self.assertEqual(a['总工时'],63)
        self.assertEqual(a['税前工资'],1108)
        self.assertEqual(a['最终净结余'],D('-1972.80'))
        self.assertEqual(a['按假设折人民币'],a['最终净结余']*7)
        self.assertEqual(a['最终净结余']-a['主岗不含小费和溢价的结余'],290)

    def test_no_fictitious_income(self):
        for changes in [dict(tips=20,deltas=[-28,0]),dict(premium=3,hours=[0,10,20]),
                        dict(deltas=[-30,0]),dict(deltas=[0]),dict(prepaid_weeks=3),
                        dict(rent_timing='other'),dict(side_pay=[[0,3]]),dict(exchange=0)]:
            with self.assertRaises(ValueError):self.run_case(**changes)

    def test_rounding(self):
        self.assertEqual(money.need_hours(D('422.32'),D('15.25')*D('.90')),D('30.77'))
        self.assertEqual(self.run_case(deltas=[0,D('.05')])['每周工时'],D('32.03'))
