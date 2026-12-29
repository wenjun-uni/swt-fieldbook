"""One offline query for employer sources, matching public fares, county context and food assumptions."""
import argparse
from decimal import Decimal as D
import json
import re
from pathlib import Path
from types import SimpleNamespace
import costs
import employers
import places
import local_costs

BASE = Path(__file__).resolve().parents[1] / 'references'


def read(key):
    return json.loads((BASE / (key + '.json')).read_text(encoding='utf-8'))


def norm(s):
    return ' '.join(s.casefold().split())


def query(state, city, employer='', role='', year=None, county='', days=None, rides=None, household=None, group='20–50'):
    st = state.strip().upper()
    acs, prices, catalogue = map(read, ['costs', 'prices', 'employers'])
    employers.validate(catalogue)
    if st not in acs['states'] or not norm(city):
        raise ValueError('需要工作州缩写和英文城市全名。')
    town = norm(city)
    hits = employers.select(catalogue, SimpleNamespace(
        state=st, city=city, employer=employer, role=role, year=year, recheck=False))
    options = places.candidates(acs,prices,st,town)
    fips = county or (options[0] if len(options)==1 else None)
    rent = costs.lookup(acs, fips) if fips else None
    if rent:
        rent['依据'] = '手选居住县' if county else '工作城市对应的建议县，需确认住宿是否在此'
    if (days is None) != (rides is None) or days is not None and not (0<=days<=7 and 0<=rides<=20):
        raise ValueError('请同时输入通勤日数（0–7）和每天付费次数（0–20）。')
    fares = []
    for route in prices['routes']:
        if st not in route['states'] or town not in map(norm, route['cities']):
            continue
        fare = dict(route)
        if days is not None and 'expires' not in route:
            ticket_options = []
            if route.get('ride') is not None:
                 ticket_options.append(route['ride'] * rides)
            if 'day' in route:
                 ticket_options.append(route['day'] if rides else 0)
            if ticket_options:
                fare['普通票假设周费不计月票'] = days * min(ticket_options)
        fares.append(fare)
    f = prices['food']
    budget = dict(period=f['period'], url=f['url'], unit=f['unit'], columns=f['columns'],
                  note='本土48州和DC全餐自炊参考，不是当地实价。仅用本人确认的假设做预算。')
    if household is not None:
        if household<1 or group not in f['groups']:
            raise ValueError('年龄档或一起购餐的人数有误。')
        weight = D(str(f['householdFactor'][min(7,household)-1]))
        budget.update(group=group, household=household, factor=float(weight),
                      mainlandReferences=[str((D(str(v))*weight).quantize(D('0.01'))) for v in f['groups'][group]])
    if st in ('AK','HI'):
        loc = 'Anchorage' if st=='AK' else 'Hawaii'
        budget['当地限制'] = '不能将本土数字当成本州报价，亦不能把参考四人家庭总数除以四。'
        budget['附表'] = [loc, f['monthlyReferenceFamily'][loc], '美元/参考家庭/月', f['annex']]
    rc = f['regionalContext']
    for place, value in rc.get(st,{}).items():
        if norm(place)==town:
            budget['地区指数'] = [rc['year'], value, rc['source'], rc['url'], '不可与 USDA 相乘']
    def brand(value):
        return ' '+re.sub('[^a-z0-9]+',' ',norm(value or '')).strip()+' '
    nearby = [x for x in prices.get('extras',[]) if x['state']==st and norm(x['city'])==town and
              (brand(x['employer']) in brand(employer) if x.get('employer') else x['category'] not in ('员工福利','住宿'))]
    return {'工作地点':[city,st], '可能的县，多个时请手选':[[r[0],r[1]] for r in acs['states'][st] if r[0] in options],
            '地方价格例子':nearby, '居住县开销':local_costs.lookup(fips),
            '跨年招聘对照（按同城场所和岗位匹配）':employers.timelines(catalogue,hits), '公开岗位候选':hits, '住房背景':rent, '可能相关线路':fares,
            '食品参考':budget, '食品和线路核对日':prices['checked'],
            '阅读限制':'岗位仅供按门店与年份核对。上年均值为资料方填报。空表表示未匹配，不代表无岗位、无车或免费。核准当季文件后再行动。'}


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['state','city']:
        p.add_argument('--'+name,required=True)
    for name in ['employer','role','county']:
        p.add_argument('--'+name,default='')
    for name in ['year','days','rides','household']:
        p.add_argument('--'+name,type=int)
    p.add_argument('--group',choices=list(read('prices')['food']['groups']),default='20–50')
    try:
        print(json.dumps(query(**vars(p.parse_args())),ensure_ascii=False,indent=2))
    except ValueError as e:
        p.error(str(e))
