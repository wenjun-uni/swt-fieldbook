"""Keep venue, operator and staff evidence separate from comparable offers. No network calls."""
from pathlib import Path
import json
import re
from urllib.parse import parse_qsl, urlsplit

import investigate


CACHE = Path(__file__).resolve().parents[1] / 'references' / 'employer-evidence.json'
KINDS = {
    'operator': '运营主体', 'procurement': '采购或招标', 'menu': '对客收费',
    'official': '雇主招聘', 'adjacent': '相关岗位', 'review': '个人评价',
    'operation': '现场运营', 'handbook': '员工手册', 'enforcement': '主管部门记录',
}
# Attachment text can only select fixed categories, never supply raw search terms.
FOOD = r'\b(?:bistro|server|restaurant|bartender|banquet|barista|waiter|waitress|catering|food and beverage)\b'
MOBILE = r'\b(?:onboard|on board|railroad|ferry|train routes?|cruise|boat|vessel|shuttle driver)\b'
CONCESSION = r'\b(?:concession(?:aire)?|contractor|state park|national park|airport|stadium|visitor center)\b'
HOTEL = r'\b(?:resort|hotel|housekeep\w*|motel|lodge|bellman|front desk|front office)\b'


def _drafts(identity, years, text, tipped):
    name, role, city, state = identity
    if not all(identity):
        return []
    base = f'"{name}" {city} {state}'
    role_text = role + ' ' + text
    prompts = [
        ('operator', base + ' "operated by" owner management company partner careers'),
        ('official', f'{base} "{role}" pay schedule seasonal official careers'),
        ('handbook', base + ' employee handbook housing payroll agreement filetype:pdf'),
        ('review', f'{base} "{role}" employee review seasonal staff pay shifts'),
        ('enforcement', base + ' site:gov wage enforcement final order'),
        ('procurement', base + ' procurement contract award RFP concession filetype:pdf'),
    ]
    if re.search(MOBILE, role_text, re.I):
        prompts.append(('procurement', base + ' contractor "layover" turnover crew clock out split shift filetype:pdf'))
    if re.search(CONCESSION, role_text, re.I):
        prompts.append(('operator', base + ' site:gov vendor operating agreement concessionaire services contract'))
    if re.search(HOTEL, role_text, re.I):
        prompts.append(('operator', base + ' franchise management company seasonal staff housing lease minimum stay'))
    if tipped or re.search(FOOD, role_text, re.I):
        prompts.extend([
            ('menu', base + ' menu "service charge" automatic gratuity group banquet'),
            ('handbook', base + ' tip distribution employee tip pooling policy service charges'),
        ])
    prompts.extend(('adjacent', f'{base} {year} seasonal employment staff wages housing')
                   for year in reversed(years))
    return [dict(topic=kind, query=q, language='en') for kind, q in prompts]


def _key(url):
    """One receipt per public resource, regardless of page anchors and tracking tags."""
    u = urlsplit(url)
    query = sorted((k, v) for k, v in parse_qsl(u.query) if not k.lower().startswith('utm_'))
    return (u.netloc.lower().removeprefix('www.'), u.path.rstrip('/'), tuple(query))


def _year(v):
    return type(v) is int and 2000 <= v <= 2100


def _matches(identity, employer, city, state):
    brand, _, place, region = identity
    return (all(identity) and investigate._slug(brand) == investigate._slug(employer)
            and investigate._slug(place) == investigate._slug(city) and region == state)


def _cached(identity, content):
    for batch in json.loads(CACHE.read_text(encoding='utf-8')):
        if not any(_matches(identity, name, batch['city'], batch['state'])
                   for name in batch['employers']):
            continue
        body = ' ' + investigate._slug(content).replace('-', ' ') + ' '
        if not all(' ' + investigate._slug(a).replace('-', ' ') + ' ' in body for a in batch['anchors']):
            continue
        # Station names alone in arrival instructions do not establish employment onboard.
        if batch.get('onboard'):
            # Require an affirmative duty in the same clause as the rail context.
            clauses=re.split(r'[.!?;]', ' '.join(content.lower().split()))
            if not any(re.search(r'\b(?:train|rail(?:road)?|rail cars?|dining car)\b',line)
                       and re.search(r'\b(?:on board|onboard|aboard|moving train|train routes?|train bistro|rail cars?)\b',line)
                       and re.search(r'\b(?:bistro|dining|food|beverage|server|serving|catering|work(?:ing)?|shifts?|duties|crew)\b',line)
                       and not re.search(r'\b(?:not|never|arrival|airport|transportation to work|shuttle)\b',line)
                       for line in clauses):
                continue
        for item in batch['entries']:
            if 'role' in item and investigate._slug(item['role']) != investigate._slug(identity[1]):
                continue
            yield dict(item, origin='内置快照', date=batch['checked'])


def _reviewed(source, identity):
    """An operator's receipt identifies the linked employer, not the site's owner."""
    e = source['evidence']
    if (not isinstance(e, dict) or not isinstance(e.get('kind'), str) or e['kind'] not in KINDS
            or set(e) - {'kind', 'employer', 'city', 'state', 'sameSite', 'year', 'chargePct', 'edition'}
            or not all(isinstance(e.get(k), str) for k in ('employer', 'city', 'state'))
            or type(e.get('sameSite')) is not bool or ('year' in e and not _year(e['year']))):
        raise ValueError('请按 employer-evidence.md 核对 evidence 类型、公开主体、州、市、同址确认和资料年份。')
    if 'compare' in source or 'season' in source:
        raise ValueError('背景资料用 evidence.year 标注文档年。可比招募记录单用 compare，避免重复。')
    if 'edition' in e and (not isinstance(e['edition'], str)
                           or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}', e['edition'])):
        raise ValueError('edition 仅用公开转载分组的短标签。')
    if 'chargePct' in e and (e['kind'] != 'menu' or type(e['chargePct']) not in (int, float)
                             or not 0 < e['chargePct'] <= 100):
        raise ValueError('明确对客服务费才填 menu 的 chargePct，百分数须在 0 到 100 之间且大于 0。')
    if not e['sameSite'] or not _matches(identity, e['employer'], e['city'], e['state']):
        return None
    row = {k: source[k] for k in ('url', 'date', 'title', 'fact')}
    row.update({k: e[k] for k in ('kind', 'year', 'chargePct', 'edition') if k in e})
    row.update(origin='对话复核')
    return row


def analyze(texts, fields, context, report):
    """Keep background material out of the direct comparison and earnings models."""
    text = texts if isinstance(texts, str) else '\n'.join(texts or [])
    public = investigate._identity(fields)
    identity = (*public[:3], fields.get('state') if public[3] else '')
    year = fields.get('year')
    years = list(range(year - 4, year)) if _year(year) else []
    by_year = {y: {'year': y, 'direct': False, 'candidate': False, 'unclassified': False, 'background': []} for y in years}
    for y in report.get('investigation', {}).get('local', {}).get('years', []):
        if y in by_year:
            by_year[y]['candidate'] = True
    # Only source_compare has checked employer, location, role, season and comparable terms.
    for row in report.get('sourceCompare', {}).get('rows', []):
        if row['kind'] == 'history' and row.get('season') in by_year:
            by_year[row['season']]['direct'] = True

    seen, editions, facts = set(), set(), set()
    records, lines, alerts, links, menus = [], [], [], [], []
    skipped = duplicates = 0
    reviewed = []
    for source in context.get('sources', []):
        if 'evidence' in source:
            record = _reviewed(source, identity)
            if not record:
                skipped += 1
                continue
            reviewed.append(record)
        else:
            # The full report already cites ordinary receipts. Avoid a second
            # snapshot with a different retrieval date for the same page.
            seen.add(_key(source['url']))
            season = source.get('season')
            if (source.get('topic') == 'history' and 'compare' not in source
                    and _year(season) and season in by_year):
                by_year[season]['unclassified'] = True
    for item in reviewed + list(_cached(identity, text)):
        y = item.get('year')
        kind = item['kind']
        if years and y and not years[0] <= y <= year:
            skipped += 1
            continue
        key = _key(item['url'])
        edition = item.get('edition')
        fact = (kind, y, ''.join(item['fact'].casefold().split()))
        if key in seen or (edition and edition in editions) or fact in facts:
            duplicates += 1
            continue
        seen.add(key)
        facts.add(fact)
        if edition:
            editions.add(edition)
        records.append(item)
        if y in by_year and kind not in by_year[y]['background']:
            by_year[y]['background'].append(kind)
        if item['origin'] == '内置快照':
            stamp = str(y) + ' 年资料' if y else '年份未标'
            lines.append(f"{stamp} · {KINDS[kind]} · {item['title']}（内置快照）· {item['fact']}")
            links.append(dict(url=item['url'], title=item['title'] + ' · ' + item['date']))
        if kind == 'menu':
            menus.append(dict(title=item['title'], url=item['url'], season=y,
                              chargePct=item.get('chargePct')))
        if (kind == 'official' and item.get('rate') and fields.get('rate')
                and item['rate'] != fields['rate']):
            alerts.append('同名招聘快照 $%g/小时与附件 $%g/小时不同。' % (item['rate'], fields['rate'])
                          + '先让雇主和 Sponsor 核实工作地点、批次和同等员工待遇。')
    if any(i['kind'] == 'procurement' for i in records) and re.search(r'\bsplit shift\b', text, re.I):
        alerts.append('分段班须核对实际离岗、召回和打卡。采购要求不能证明空档一定付薪或不付薪。')

    direct = [y for y, item in by_year.items() if item['direct']]
    if years and all(identity):
        def describe(item):
            labels = (['同岗可比'] if item['direct'] else
                      ['目录候选'] if item['candidate'] else [])
            if item['unclassified']:
                labels.append('补充来源待核同岗')
            labels += [KINDS[k] for k in item['background']]
            return str(item['year']) + ' ' + ('、'.join(labels) or '缺资料')
        summary = f'前四季可逐项对照的同址同岗资料覆盖 {len(direct)} 季。'
        lines.insert(0, summary + ' '.join(describe(v) for v in by_year.values()) + '。')
    else:
        summary = '需先核实雇主、地点、岗位和招募年，暂不统计跨季覆盖。'
        lines.insert(0, summary)
    if records:
        lines.append('背景项按资料年份标注，采购条款、对客价格、近岗招聘和评价不算本岗工资实绩。'
                     '同址同岗须另核批次。内置快照按所列日期保存，须另查当季变化。')
    if skipped:
        lines.append(f'另有 {skipped} 条背景资料未通过地点、主体或年份核对，未纳入时间线。')
    return dict(lines=lines, links=links, alerts=alerts, summary=summary,
                queries=_drafts(public, years, text, fields.get('tips')),
                rows=records, timeline=list(by_year.values()), directYears=direct,
                menuSignals=menus, skipped=skipped, duplicates=duplicates)

