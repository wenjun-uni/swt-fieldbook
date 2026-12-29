"""Compare public receipts independently of personal budgets. Never fetch from user input."""
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import re

import investigate


CACHE = Path(__file__).resolve().parents[1] / 'references' / 'public-terms.json'
MONEY = {'rate': '时薪', 'rent': '周租', 'deposit': '押金', 'installment': '每次扣押金', 'laundry': '洗烘一轮'}
FLAGS = {'meals': '免费班餐', 'shuttle': '通勤车', 'secondJob': '雇主允许二工', 'tips': '小费岗'}
LABELS = {**MONEY, **FLAGS, 'beds': '每间床位或人数', 'hours': '预计周工时'}
SITE = {'kind', 'employer', 'city', 'state', 'sameSite', 'role'}
CENT = Decimal('0.01')


def _money(x):
    return '$'+format(Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP), ',.2f')


def _value(k, v):
    if k in MONEY:
        return _money(v)
    if k in FLAGS:
        return '是' if v else '否'
    return f'{v:g}'


def _terms(obj, offer=False):
    allowed = set(LABELS) - {'rate', 'hours'} if offer else set(LABELS) | SITE
    if not isinstance(obj, dict) or set(obj) - allowed:
        raise ValueError('请按 references/source-compare.md 核对 offerTerms 或 compare 字段。')
    for k, v in obj.items():
        if k in FLAGS:
            ok = type(v) is bool
        elif k == 'beds':
            ok = type(v) is int and 1 <= v <= 100
        elif k in MONEY or k == 'hours':
            ok = (type(v) in (int, float) and 0 <= v <= (168 if k == 'hours' else 1000000)
                  and round(v, 2) == v and (k != 'rate' or v > 0))
        else:
            continue
        if not ok:
            raise ValueError(f'请核对公开条件 {k} 的类型、单位和范围。')
    return {k: obj[k] for k in LABELS if k in obj}


def _drafts(identity, year):
    name, role, city, state = identity
    if not all(identity):
        return []
    base = f'"{name}" {city} {state}'
    items = [
        ('en', 'housing', f'{base} careers "employee housing" cost deposit payroll deductions'),
        ('en', 'current', f'{base} official seasonal team member benefits handbook "{role}"'),
        ('en', 'peer', f'{base} {year or ""} summer staff jobs wages housing'),
        ('en', 'history', f'{base} "{role}" summer work travel job offer filetype:pdf')
    ]
    # A chain and a property may have different public listings. Offer both as
    # local search hints, never merge identities or fetch an untrusted address.
    group=re.fullmatch(r'(.{3,}?) +[(]([^()]{3,})[)]',name)
    if group:
        for alias in group.groups():
            items.append(('en','history', f'"{alias}" {city} "{role}" work travel'))
            items.append(('es','history', f'"{alias}" {city} work travel alojamiento salario'))
    # Don't require a year. A current landing page can contain an older notice.
    for code, words in [('es', 'trabajo verano sueldo alojamiento depósito'),
                        ('pt', 'trabalho verão salário moradia depósito'),
                        ('pl', 'oferta pracy zakwaterowanie wynagrodzenie'),
                        ('tr', 'iş teklifi konaklama saatlik ücret'),
                        ('ru', 'вакансия жильё зарплата'),
                        ('zh', '暑期带薪实习 时薪 住宿 押金')]:
        items.append((code, 'history', f'"{name}" "{role}" work travel {words}'))
        items.append((code, 'history', f'{base} work travel {words}'))
    return [dict(language=lang, topic=topic, query=' '.join(query.split())) for lang, topic, query in items]


def _beds(pages):
    """Count explicit per-room statements, excluding ranges and property totals."""
    if isinstance(pages, str):
        pages = pages.split('\f')
    found = {}
    pattern = (r'\b([1-9]|1\d|one|two|three|four|five|six|seven|eight)\s+'
               r'(?:(?:students?|people|occupants?|beds?|employees?|persons?)\s+)?per\s+room\b')
    words = 'zero one two three four five six seven eight'.split()
    for page, content in enumerate(pages or [], 1):
        txt = ' '.join(content.lower().split())
        for m in re.finditer(pattern, txt):
            prefix = txt[max(0, m.start()-30):m.start()]
            if (not re.search(r'\b(?:students?|housing|dormitory|roommates?|beds?|bedrooms?)\b', txt)
                    or re.search(r'(?:\$|usd|up to|maximum|minimum|[-–/]|\d (?:to|or))\s*$', prefix)):
                continue
            n = int(m[1]) if m[1].isdigit() else words.index(m[1])
            found[n] = page
    return next(iter(found.items())) if len(found) == 1 else (None, None)


def _offered(fields, context, pages):
    terms = {k: fields[k] for k in LABELS if fields.get(k) is not None and fields.get(k) != 'included'}
    terms.update(_terms(context.get('offerTerms', {}), offer=True))
    refs = {}
    if 'beds' not in terms:
        beds, page = _beds(pages)
        if beds:
            terms['beds'] = beds
            refs['beds'] = page
    return terms, refs


def _matches(entry, identity, state, year):
    """Name and location are independent gates. A different role is never history."""
    name, role, city, _ = identity
    obs = entry['compare']
    terms = _terms(obs)
    kind = obs.get('kind')
    season = entry.get('season')
    if (kind not in ('history', 'peer', 'official') or type(obs.get('sameSite')) is not bool
            or not terms or (season is not None and (type(season) is not int or not 2000 <= season <= 2100))
            or not all(isinstance(obs.get(k), str) for k in ('employer', 'city', 'state'))
            or (kind != 'official' and not (season and obs.get('role')))):
        raise ValueError('compare 需注明来源类型、雇主、城市、州、同址核对结果和有效报价。往季或异岗另需岗位及来源外层 season。')
    source_role = investigate._public(obs.get('role'))
    if 'role' in obs and not source_role:
        raise ValueError('compare.role 仅限公开岗位简称。')
    if (not all(identity) or not obs['sameSite'] or obs['state'] != state
            or investigate._slug(name) != investigate._slug(obs['employer'])
            or investigate._slug(city) != investigate._slug(obs['city'])):
        return False
    same = investigate._slug(source_role) == investigate._slug(role)
    if kind == 'official':
        return (season is None or season == year) and (not source_role or same)
    if not year:
        return False
    return (same and year-4 <= season < year) if kind == 'history' else (not same and year == season)


def _records(fields, identity, context, investigation):
    year = fields.get('year')
    records = []
    skipped = 0
    for source in context.get('sources', []):
        if 'compare' not in source:
            continue
        if _matches(source, identity, fields.get('state'), year):
            records.append(('对话复核', source))
        else:
            skipped += 1
    # investigate._parse already checked city, state and brand, but no street address.
    archive = investigation.get('archive', {})
    attached={x['url'].split('#')[0]:x for origin,x in records if x['compare'].get('kind')=='peer'}
    for candidate in archive.get('candidates', []):
        paired=attached.get(candidate.get('pdfLead'))
        if paired and investigate._slug(paired['compare']['role'])==investigate._slug(candidate.get('role','')):
            # Never promote a web listing and the very PDF it links to into two
            # independent peers. Keep the web observations in investigation.
            continue
        role = investigate._public(candidate.get('role'))
        url = candidate.get('url', '')
        if (not all(identity) or not year or year != candidate.get('year') or not role
                or candidate.get('sameRole') is not False or not investigate.JOBS.fullmatch(url)
                or investigate._slug(role) == investigate._slug(identity[1])
                or investigate._slug(candidate.get('employer', '')) != investigate._slug(identity[0])):
            continue
        values = {k: candidate[k] for k in ('rate', 'hours') if candidate.get(k) is not None}
        if values:
            records.append(('同城目录，门店待核', dict(season=year, title='Orange · '+role,
                            url=url, date=archive.get('checked'), compare=dict(kind='peer', role=role, **values))))
    for entry in json.loads(CACHE.read_text(encoding='utf-8')):
        if _matches(entry, identity, fields.get('state'), year):
            records.append(('内置快照', entry))
    return records, skipped


def _quote(terms, offer, pages):
    details = []
    differences = {}
    for k in LABELS:
        if k not in terms:
            continue
        field = LABELS[k]+' '+_value(k, terms[k])
        if k in offer and terms[k] != offer[k]:
            differences[k] = {'offer': offer[k], 'source': terms[k]}
            ref = f"第 {pages[k]} 页" if k in pages else "附件"
            field += f"（{ref}为 {_value(k, offer[k])}）"
        details.append(field)
    return '、'.join(details), differences


def _delta(row, offer, weeks):
    """Compare stated straight-time offers, never after-tax savings."""
    public = row['terms']
    kind = row['kind']
    hours = offer.get('hours')
    other = public.get('hours') if kind == 'peer' else hours
    if (kind=='peer' and hours is None and offer.get('rate') and public.get('rate')
            and other and 0<other<=40):
        # Compare the two prices on a shared scale, never as observed schedules.
        change=(Decimal(str(public['rate']))-Decimal(str(offer['rate'])))*Decimal(str(other))
        row['equalHoursExample']={'hours':other,'weekly':float(change.quantize(CENT,rounding=ROUND_HALF_UP))}
        label='多' if change>0 else '少' if change<0 else '相差'
        msg=f'本岗未给精确平均工时。仅为比较单价，假设两岗同为异岗所列的 {other:g} 小时，异岗每周基础工资{label} {_money(abs(change))}'
        if weeks:
            row['equalHoursExample']['season']=float((change*weeks).quantize(CENT,rounding=ROUND_HALF_UP))
            msg+=f'，{weeks} 周{label} {_money(abs(change*weeks))}'
        return msg+'。不填入本岗排班，不含小费或跨期调薪。'
    if (kind == 'official' or not all((offer.get('rate'), public.get('rate'), hours, other))
            or max(hours, other) > 40):
        return ''
    base = Decimal(str(offer['rate'])) * Decimal(str(hours))
    alternate = Decimal(str(public['rate'])) * Decimal(str(other))
    if kind == 'peer':
        title = f"各按预计工时，异岗周基础工资 {_money(alternate)}，本岗 {_money(base)}"
    else:
        title = f"两期同按 {hours:g} 小时，旧报价每周基础工资"
        if 'rent' in offer and 'rent' in public:
            base -= Decimal(str(offer['rent']))
            alternate -= Decimal(str(public['rent']))
            title += '扣周租后'
    delta = alternate-base
    phrase = '多' if delta > 0 else '少'
    row['weeklyDelta'] = float(delta.quantize(CENT, rounding=ROUND_HALF_UP))
    if not delta:
        return title+'，两者相同。'
    sentence = title+f"，相对本期本岗每周{phrase} {_money(abs(delta))}"
    if type(weeks) is int and 1 <= weeks <= 52:
        row['seasonDelta'] = float((delta*weeks).quantize(CENT, rounding=ROUND_HALF_UP))
        sentence += f"，按 {weeks} 周{phrase} {_money(abs(delta)*weeks)}"
    return sentence+'。'


def check(fields, context, investigation, weeks, pages=None):
    identity = investigate._identity(fields)
    year = fields.get('year')
    offer, refs = _offered(fields, context, pages)
    records, skipped = _records(fields, identity, context, investigation)
    result = dict(lines=[], links=[], queries=_drafts(identity, year), rows=[], years=[],
                  housing=[], peer=[], skipped=skipped)
    seen = {}
    for origin, entry in records:
        item = entry['compare']
        kind = item['kind']
        terms = _terms(item)
        season, role = entry.get('season'), item.get('role', '')
        url = entry['url']
        # A host receipt for the same observation supersedes a cached copy.
        key = (url.split('#')[0].rstrip('/'), kind, season, investigate._slug(role))
        if key in seen:
            previous, previous_terms = seen[key]
            changed = [LABELS[k] for k in terms if k in previous_terms and terms[k] != previous_terms[k]]
            if changed:
                result['lines'].append(
                    f"{entry['title']} · 同页同季的{'、'.join(changed)}在{previous}与{origin}中有差异。"
                    f"仅展示先列的{previous}条件，核实版本前不据此选岗。")
            continue
        seen[key] = (origin, terms)
        row = dict(kind=kind, role=role, season=season, origin=origin, terms=terms, url=url,
                   date=entry.get('date'))
        marker = f"{season} 年" if season else '未标招募季'
        label = dict(history='同址同名岗位', peer='异岗', official='雇主官网')[kind]
        details, row['differences'] = _quote(terms, offer if kind != 'peer' else {}, refs)
        suffix = ' '+role if role else ''
        sentence = f"{marker}{label}{suffix}（{origin}）· {details}。"
        if origin == '内置快照' and entry.get('scope'):
            sentence += entry['scope']
        delta = _delta(row, offer, weeks)
        result['lines'].append(sentence+delta)
        if kind == 'official' and set(row['differences']) & {'beds','rent','deposit','installment','laundry'}:
            result['housing'].append(sentence+'请索取本季书面条件。通用介绍不能覆盖本人附件。')
        if kind == 'peer' and delta:
            result['peer'].append(f'{role}（{origin}）· '+delta)
        if kind == 'history' and season not in result['years']:
            result['years'].append(season)
        result['rows'].append(row)
        result['links'].append(dict(title=f"{entry['title']} · {entry.get('date') or '日期待核'}", url=url))
    if skipped:
        result['lines'].append(f'另有 {skipped} 条复核资料的地点、年份或岗位适用性未通过筛选，仅保留来源说明。')
    if result['rows']:
        result['lines'].append('以上是公开条件对照。先核实同一地点、招募渠道、计价单位和岗位职责。仅按标称时薪比较，不含小费、加班、培训差异及税费。缺精确均值时只做标注的同工时假设，周工时超过 40 时不推算差额。不能据此判断排班、调薪或转岗机会。')
    if not any(r['kind'] == 'official' for r in result['rows']):
        result['lines'].append('未取得可逐项比对的雇主官网分店条件。须另查员工住房、费用及合同适用季。')
    return result


def integrate(report, result):
    report['sourceCompare'] = result
    schedule = report.get('contractCheck', {}).get('deposit', {})
    if (schedule.get('conflict') and schedule.get('installmentsTotal')
            and schedule.get('each') and schedule.get('period') == 'paycheck'):
        for row in result['rows']:
            terms = row['terms']
            if (row['kind'] == 'history' and terms.get('deposit') == schedule['installmentsTotal']
                    and terms.get('installment') == schedule['each']):
                result['housing'].append(
                    f"{row['season']} 年同名岗位的押金 {_money(terms['deposit'])}、每次扣 {_money(terms['installment'])}"
                    " 与本次分期合计及单次扣款相符。可能沿用了旧说明，不能据此确定本季应缴额或差额性质。")
                break
    sections = report['sections']
    for index, key in ((2, 'lines'), (5, 'housing'), (9, 'peer')):
        section = sections[index]
        section['lines'].extend(result[key])
        if index == 2:
            existing = {link['url'] for link in section['links']}
            for link in result['links']:
                if link['url'] not in existing:
                    section['links'].append(link)
                    existing.add(link['url'])
    if result['peer']:
        sections[9]['lines'].append('第 3 项所列异岗差额为税前基础工资对照，不能增加本岗收入或视作已获其他岗位。')
    sections[14]['lines'].append('多语检索词只供查证。内置快照按链接所列日期保存，目录只确认同城同品牌，对话复核另记。各渠道重复转载不增加独立证据。')
