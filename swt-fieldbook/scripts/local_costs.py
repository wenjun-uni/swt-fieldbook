"""Build the county comparison dataset from the cited, unmodified public CSVs."""
import argparse
import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / 'references'
MEALS = 'https://apps.urban.org/features/does-snap-cover-cost-meal-your-county-2022/snap-2-data-102726.csv'
RENT = 'https://live.laborstats.alaska.gov/housing/csv/Alaska_rentals.csv'
AREAS = {
    'Municipality of Anchorage':'02020', 'Bethel Census Area':'02050',
    'Fairbanks North Star Borough':'02090', 'City and Borough of Juneau':'02110',
    'Kenai Peninsula Borough':'02122', 'Ketchikan Gateway Borough':'02130',
    'Kodiak Island Borough':'02150', 'Matanuska-Susitna Borough':'02170',
    'City and Borough of Sitka':'02220'
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(meals, rentals):
    acs = json.loads((BASE/'costs.json').read_text(encoding='utf-8'))
    states = {row[0]: st for st, rows in acs['states'].items() for row in rows}
    meal = {f: [None]*3 for f in sorted(states)}
    with meals.open(encoding='utf-8-sig',newline='') as src:
        for row in csv.DictReader(src):
            code = row['fips']
            if code not in states:
                continue  # Retired geographies without a 2024 ACS match
            if states[code] != row['state']:
                raise ValueError('Wrong state for '+code)
            for idx, year in enumerate((2023,2024,2025)):
                raw = row['costpermeal_'+str(year)]
                if raw in ('NA',''):
                    continue
                n = Decimal(raw)*100
                if not 0 < n < 5000 or int(n)!=n or meal[code][idx] is not None:
                    raise ValueError('Invalid or duplicate county-year '+code)
                meal[code][idx] = int(n)
    if any(None in row for row in meal.values()):
        raise ValueError('Incomplete meal data')
    ak = {}
    with rentals.open(encoding='utf-8-sig',newline='') as src:
        for row in csv.DictReader(src):
            code,year = AREAS.get(row['survey_area']), int(row['year'])
            if not code or year not in (2024,2025,2026):
                continue
            by_year = ak.setdefault(code,{})
            if year in by_year:
                raise ValueError('Duplicate rental year')
            by_year[year] = [float(row[key]) for key in ('median_contract_rent','median_adjusted_rent','units_surveyed','vacancy_rate')]
    if sum(map(len,ak.values())) != 3*len(AREAS):
        raise ValueError('Incomplete rental data')
    return dict(checked='2026-12-29', years=[2023,2024,2025], cents=meal, alaska=ak,
                credit='Urban Institute. 2026. SNAP Meal Gap (2025). Urban Institute, CPS, Feeding America / NielsenIQ. Adapted under ODC-BY 1.0.',
                license='https://opendatacommons.org/licenses/by/1-0/',
                source='https://datacatalog.urban.org/dataset/snap-meal-gap-2025',
                method='https://www.urban.org/data-tools/does-snap-cover-cost-meal-your-county',
                alaskaSource='https://live.laborstats.alaska.gov/housing/rentall.html',
                raw={MEALS:digest(meals),RENT:digest(rentals)})


def lookup(fips):
    if not fips:
        return None
    data = json.loads((BASE/'local.json').read_text(encoding='utf-8'))
    if fips not in data['cents']:
        return None
    row = data['cents'][fips]
    result = {'居住县代码':fips, '每餐模型美元':dict(zip(data['years'],[n/100 for n in row])),
              '2025年假设每周自付21餐':row[-1]*21/100,
              '限制':'参照家庭开支与县物价模型。不能推断餐馆价格、个人实际费用或福利资格。与 USDA 分开，不叠加。',
              '来源':data['source'], '署名':data['credit'], '许可':data['license'], '查询日':data['checked']}
    if fips in data['alaska']:
        result['阿拉斯加整租调查']={'列':['整户合同月租中位数','调整月租中位数','调查户数','空置率%'],
                              '年度':data['alaska'][fips], '来源':data['alaskaSource']}
    return result


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('meals',type=Path,help=MEALS)
    parser.add_argument('rentals',type=Path,help=RENT)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    snapshot=build(args.meals,args.rentals)
    with args.out.open('x',encoding='utf-8') as dest:
        json.dump(snapshot,dest,ensure_ascii=False,separators=(',',':'))
        dest.write('\n')
