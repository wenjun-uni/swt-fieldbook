"""Extract county-level monthly median gross rents from the Census ACS 5-year summary file.
No credentials required. Network access only for explicit build; lookup reads local JSON.
"""
import argparse
import csv
import datetime
import io
import json
from pathlib import Path
import re
import ssl
import sys
import urllib.request
import zipfile

DEFAULT = Path(__file__).resolve().parents[1] / 'references' / 'costs.json'
STATES = set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split())
NAMES = ['fips', 'county', 'median', 'moe90', 'oneBR', 'oneBRmoe90', 'twoBR', 'twoBRmoe90']


def require(ok, why):
    if not ok:
        raise ValueError(why)


def urls(year):
    base = 'https://www2.census.gov/'
    return (base + f'programs-surveys/acs/summary_file/{year}/table-based-SF/data/5YRData/acsdt5y{year}-b25031.dat',
            base + f'geo/docs/maps-data/data/gazetteer/{year}_Gazetteer/{year}_Gaz_counties_national.zip')


def read_source(src, file, limit):
    if file:
        require(file.stat().st_size <= limit, '本地文件太大')
        return file.read_bytes()
    tls = ssl.create_default_context()
    if sys.platform == "darwin" and not ssl.get_default_verify_paths().cafile and Path("/etc/ssl/cert.pem").exists():
        tls.load_verify_locations("/etc/ssl/cert.pem")
    with urllib.request.urlopen(src, timeout=100, context=tls) as resp:
        data = resp.read(limit + 1)
    require(len(data) <= limit, '官方输入超过预期大小，请核对文件格式')
    return data


def names_by_id(data, year):
    counties = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        info = z.getinfo(f'{year}_Gaz_counties_national.txt')
        require(info.file_size < 5_000_000, '地理索引过大，请核对')
        lines = z.read(info).decode('utf-8-sig').splitlines()
    sep = '\t' if '\t' in lines[0] else '|'
    for row in csv.DictReader(lines, delimiter=sep):
        st, cid, name = [row[k].strip() for k in ('USPS', 'GEOID', 'NAME')]
        if st not in STATES:
            continue
        require(re.fullmatch(r'[0-9]{5}', cid) and cid not in counties and name and '<' not in name, '县名或代码异常')
        counties[cid] = (st, name)
    require(len(counties) >= 3100 and {st for st, _ in counties.values()} == STATES, '缺州或县')
    return counties


def extract(data, counties):
    stream = io.BytesIO(data)
    header = stream.readline().decode('utf-8-sig').strip().split('|')
    keys = [f'B25031_{typ}{j:03d}' for j in [1, 3, 4] for typ in 'EM']
    require(header[0] == 'GEO_ID' and set(keys) <= set(header), '表头不符')
    indices = [header.index(k) for k in keys]
    result = {s: [] for s in sorted(STATES)}
    found = set()
    for line in stream:
        if not line.startswith(b'0500000US'):
            continue
        parts = line.decode('ascii').strip().split('|')
        cid = parts[0][9:]
        if cid.startswith('72'):  # Puerto Rico outside this snapshot
            continue
        require(cid in counties and cid not in found and len(parts) == len(header), '县级行缺失、重复或版本不一致')
        found.add(cid)
        st, name = counties[cid]
        raw = [int(parts[i]) for i in indices]
        obs = []
        for estimate, error in zip(raw[::2], raw[1::2]):
            if estimate < 0 or error < 0:
                obs.extend((None, None))  # Includes open-ended median bands.
            else:
                require(0 < estimate < 100_000 and error < 100_000, '数值越界')
                obs.extend((estimate, error))
        result[st].append([cid, name, *obs])
    require(found == set(counties), '租金与县名表版本不同或有缺行')
    for cells in result.values():
        cells.sort(key=lambda x: x[1])
    return result


def build(year, rent_file=None, county_file=None):
    require(2024 <= year <= datetime.date.today().year, '请指定已公布表的结束年份')
    rent_url, geo_url = urls(year)
    counties = names_by_id(read_source(geo_url, county_file, 2_000_000), year)
    groups = extract(read_source(rent_url, rent_file, 100_000_000), counties)
    return dict(year=f'{year-4}–{year}', source='U.S. Census Bureau · ACS 5-year B25031',
                url=f'https://data.census.gov/table/ACSDT5Y{year}.B25031',
                dataUrl=rent_url, geoUrl=geo_url, checked=datetime.date.today().isoformat(),
                unit='USD / month / rental unit', fields=NAMES, states=groups)


def lookup(db, fips):
    require(re.fullmatch('[0-9]{5}', fips), '需要 5 位居住县代码，保留前导零')
    for st, rows in db['states'].items():
        for row in rows:
            if row[0] == fips:
                return dict(source=db['source'], year=db['year'], checked=db['checked'],
                            state=st, url=db['url']+'?g=050XX00US'+fips, unit=db['unit'],
                            data=dict(zip(db['fields'], row)), note='整户总租金中位数与90%误差，空值待核。不能作本人周租。')
    raise ValueError('地区未收录。请核对居住地，本工具不推断其他县。')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    cmds = ap.add_subparsers(dest='cmd', required=True)
    find = cmds.add_parser('lookup')
    find.add_argument('fips')
    find.add_argument('--data', type=Path, default=DEFAULT)
    fetch = cmds.add_parser('build')
    fetch.add_argument('--year', type=int, default=2024)
    fetch.add_argument('--rent', type=Path)
    fetch.add_argument('--gazetteer', type=Path)
    fetch.add_argument('--out', required=True, type=Path)
    args = ap.parse_args()
    try:
        if args.cmd == 'lookup':
            print(json.dumps(lookup(json.loads(args.data.read_text(encoding='utf-8')), args.fips), ensure_ascii=False, indent=2))
        else:
            require(bool(args.rent) == bool(args.gazetteer), '本地重建需要同时提供两份原始文件')
            require(not args.out.exists(), '请写入新的 JSON 文件，复核后再替换')
            db = build(args.year, args.rent, args.gazetteer)
            with args.out.open('x', encoding='utf-8') as f:
                json.dump(db, f, ensure_ascii=False, separators=(',', ':'))
                f.write('\n')
            print('Counties:', sum(map(len, db['states'].values())))
    except (KeyError, ValueError, OSError, zipfile.BadZipFile) as exc:
        ap.error(str(exc))


if __name__ == '__main__':
    main()
