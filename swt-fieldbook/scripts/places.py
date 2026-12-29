"""County hints for recognized Census places. Do not infer a student's residence."""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re

BASE = Path(__file__).resolve().parents[1] / 'references'
SOURCE = 'https://www2.census.gov/geo/docs/reference/codes2020/national_place_by_county2020.txt'


def build(path):
    out=defaultdict(set)
    valid={r[0] for rows in json.loads((BASE/'costs.json').read_text(encoding='utf-8'))['states'].values() for r in rows}
    with path.open(encoding='latin-1',newline='') as src:
        for row in csv.DictReader(src,delimiter='|'):
            key=row['STATEFP']+row['COUNTYFP']
            name=re.sub(r' (city and borough|municipality|city|town|village|borough|CDP)$','',row['PLACENAME'])
            if name and key in valid:
                out[key].add(name)
    return {'source':SOURCE,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'counties':{k:'|'.join(sorted(vals)) for k,vals in sorted(out.items())}}


def candidates(acs,prices,state,city):
    data=json.loads((BASE/'places.json').read_text(encoding='utf-8'))['counties']
    def label(s):
        return ' '.join(re.sub('[-‐‑–]',' ',s.lower()).split())
    name=label(city)
    found=[r[0] for r in acs['states'][state] if name and any(label(x)==name for x in data.get(r[0],'').split('|'))]
    hint=next((v for k,v in prices['countyHints'].get(state,{}).items() if label(k)==name),None)
    if hint and hint not in found:
        found.append(hint)
    return found


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path,help=SOURCE)
    p.add_argument('--out',required=True,type=Path)
    args=p.parse_args()
    with args.out.open('x',encoding='utf-8') as dst:
        json.dump(build(args.source),dst,ensure_ascii=False,separators=(',',':'))
        dst.write('\n')
