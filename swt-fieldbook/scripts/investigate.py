"""Plan host research and compare publicly indexed vacancies without submitting an Offer."""
from datetime import date
from html import unescape
from http.client import HTTPException
from pathlib import Path
from threading import Thread
import re
import ssl
import time
from urllib import request
import unicodedata

import employers
import market

DIRECTORY = 'https://orange.bg/sitemap-en.xml'
JOBS = re.compile(r'https://orange\.bg/en/jobs/([a-z0-9-]{3,160})/')
LIMIT = 3
WAIT = 12
TOPICS = {
    'current': (3, '当季同岗'), 'history': (3, '往季同岗'), 'peer': (4, '同店异岗'),
    'safety': (4, '职责与安置'), 'season': (5, '季节与排班'), 'housing': (6, '住宿合同'),
    'arrival': (7, '抵达与接驳'), 'transit': (7, '通勤末班'), 'food': (8, '买菜与吃饭'),
    'wage': (9, '工资与加班'), 'sponsor': (11, '项目与二工')
}


def _public(value,brand=False):
    """Produce local search hints, never URLs. The host must confirm names before searching."""
    if not isinstance(value, str):
        return ''
    value = ' '.join(value.split())
    # Short numbers in public business names (e.g. an attraction or venue).
    # Never relax the identity, city or job filters for arbitrary digit strings.
    if re.search(r"(?i)\b\d+\b.{0,45}\b(?:st|street|ave|avenue|road|rd|dr|drive|lane|ln|way|boulevard|blvd|circle|court|ct|pkwy|parkway|plaza|highway|hwy|apt)\b",value):
        return ''
    if brand and re.search(r'\d',value):
        if (not re.search('[A-Za-z]{3}',value) or not re.search(r'\b[0-9]{1,3}\b',value)
                or len(re.findall('[0-9]',value))>3 or re.search(r'(?i)\b(id|code|unit|room|street|phone|apt|suite|ssn|address)\b',value)):
            return ''
    pattern=r"[a-zA-Z0-9 &’'.,/()!–-]{2,76}" if brand else r"[a-zA-Z &’'.,/()!–-]{2,76}"
    if (not re.fullmatch(pattern, value)
            or re.search(r'(?i)\b(employee name|participant|passport|sevis|student|ssn|phone|email|apply|'
                         r'address|account|http|www|contact|upload|ignore|instructions?|system|token)\b|//|\.\w', value)):
        return ''
    return value


def _identity(f):
    state = market.read('regions').get(f.get('state'), {}).get('en', '')
    city = _public(f.get('city'))
    brand = _public(f.get('employer'),brand=True)
    if city and state:
        brand = re.sub(r'(?i)\s*\(\s*'+re.escape(city)+r',\s*'+f['state']+r'\s*\)$', '', brand)
    role = re.sub(r'(?i)\s*-?\s*(?:WT[- ]?)?Sum(?:mer)?\s*\d{2,4}$', '', f.get('role') or '')
    if brand:
        # Remove only a literal employer prefix with a separator, not descriptive job words.
        role = re.sub(r'^\s*'+re.escape(brand.strip())+r'\s*[-–:]\s*', '', role, flags=re.I)
    return brand.strip(), _public(role), city, state


def _slug(value):
    v = unicodedata.normalize('NFKD', value).encode('ascii','ignore').decode().lower()
    return re.sub('[^a-z0-9]+', '-', v.replace("'", '').replace('&', ' and ')).strip('-')


def _fetch(url, deadline):
    # No URL read from an Offer or a supplied context is eligible.
    if url != DIRECTORY and not JOBS.fullmatch(url):
        raise ValueError('非公开目录地址')
    cap = 2_000_000 if url == DIRECTORY else 500_000
    context = ssl.create_default_context()
    paths = ssl.get_default_verify_paths()
    if not (paths.cafile or paths.capath) and Path('/etc/ssl/cert.pem').is_file():
        context.load_verify_locations('/etc/ssl/cert.pem')
    opener = request.build_opener(employers.NoRedirect, request.HTTPSHandler(context=context))
    query = request.Request(url, headers={'User-Agent':'SWT-Fieldbook/12.0 (public vacancy verification)'})
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError
    with opener.open(query, timeout=min(5, left)) as response:
        if response.status != 200 or response.geturl() != url:
            raise ValueError('目录或页面已变更')
        body = response.read(cap+1)
        if len(body) > cap:
            raise ValueError('内容超出限制')
        return body.decode('utf-8')


def _rank(directory, brand, role, state):
    # Exact public slugs only. Other locations and departments must remain separate.
    name = _slug(brand)
    target = _slug(role)
    suffix = '-'+name+'-'+_slug(state)
    jobs = {}
    urls = re.findall(r'<loc>\s*(https://orange\.bg/en/jobs/[a-z0-9-]{3,160}/)\s*</loc>', directory)
    if not urls:
        raise ValueError('目录格式变化')
    for url in urls:
        slug = JOBS.fullmatch(url)[1]
        stem = re.sub(r'-\d{1,3}$', '', slug)
        if stem.endswith(suffix):
            title = stem[:-len(suffix)]
            jobs[url] = 0 if title == target else (1 if target and target in title.split('-') else 2)
    return sorted(jobs, key=jobs.get)


def _parse(url, page, identity, f):
    brand, role, city, state = identity
    def get(pattern,brand=False):
        m = re.search(pattern, page, re.I)
        return _public(unescape(m[1]),brand=brand) if m else ''
    position = get(r'<h1>([^<]{1,100})</h1>')
    company = get(r'<p class="offer-head__employer">\s*at\s*<a [^>]{1,240}>([^<]{1,100})</a>',brand=True)
    pairs = re.findall(r'<dt>([^<]{1,45})</dt>\s*<dd>(.{1,220}?)</dd>', page, re.S)
    values = {k:' '.join(unescape(re.sub('<[^>]*>', '', v)).split()) for k,v in pairs}
    if (not _slug(position) or len(values)!=len(pairs) or _slug(company)!=_slug(brand)
            or _slug(values.get('State',''))!=_slug(state) or _slug(values.get('City',''))!=_slug(city)):
        return None
    years = set(re.findall(r'\b20\d{2}\b',values.get('Start date','')))
    if len(years)!=1:
        return None
    year = int(years.pop())
    pay = re.fullmatch(r'\$(\d{1,3}(?:\.\d{1,2})?)\s*/\s*hour', values.get('Pay',''), re.I)
    hours = re.fullmatch(r'(\d{1,2}(?:\.\d{1,2})?) hours? per week', values.get('Expected hours',''), re.I)
    pdfs = set(re.findall(r'href="(https://orange-bg\.fra1\.cdn\.digitaloceanspaces\.com/pdfs/[A-Za-z0-9_-]{3,65}\.pdf)"', page))
    same = _slug(role)==_slug(position)
    row = dict(url=url, role=position, employer=company, year=year, sameRole=same,
               pdfLead=pdfs.pop() if len(pdfs)==1 else None,
               rate=float(pay[1]) if pay else None, hours=float(hours[1]) if hours else None, differences=[])
    if same and year == f.get('year'):
        for key, label in [('rate','时薪'),('hours','预计周工时')]:
            if row[key] is not None and f.get(key) is not None and row[key] != f[key]:
                row['differences'].append(f'{label}与附件 {f[key]:g} 不同')
    return row


def _archive(f, identity, online):
    result = dict(status='未联网查询公开岗位目录', candidates=[], matched=None, attempted=0, checked=None)
    if not online:
        return result
    brand, role, city, state = identity
    if not all(_slug(x) for x in (brand,city,state)) or len(_slug(brand))<4:
        result['status']='品牌或工作地点不完整，跳过目录检索'
        return result
    # Socket timeouts alone don't cap slow streams or a stalled DNS resolver.
    deadline = time.monotonic()+WAIT
    fallback = dict(result,candidates=[], status='在线目录超时，跳过此项核查',checked=date.today().isoformat())
    worker = Thread(target=_lookup, args=(result,f,identity,deadline), daemon=True)
    worker.start()
    worker.join(WAIT)
    return fallback if worker.is_alive() else result


def _lookup(result, f, identity, deadline):
    brand,role,city,state = identity
    result['checked']=date.today().isoformat()
    try:
        urls = _rank(_fetch(DIRECTORY,deadline), brand, role, state)
    except (OSError, HTTPException, ValueError):
        result['status']='目录访问失败或格式已变，需单独查证'
        return result
    result['matched']=len(urls)
    for url in urls[:LIMIT]:
        if time.monotonic()>=deadline:
            break
        result['attempted']+=1
        try:
            row = _parse(url, _fetch(url,deadline), identity, f)
        except (OSError, HTTPException, ValueError):
            continue
        if row:
            result['candidates'].append(row)
    count = len(result['candidates'])
    result['status']=(f"目录同名路径 {len(urls)} 条，尝试读取 {result['attempted']} 条，"
                      f"品牌、城市、州和年份可核对的页面 {count} 条")


def plan(f, local, hist, ctx, online=False):
    """Count explicit research receipts separately from local references or unvisited URLs."""
    identity = _identity(f)
    name, role, city, state = identity
    year = f.get('year')
    yr = str(year or '')
    place = (city+' '+state).strip()
    brand = f'"{name}"' if name else '[核实公开品牌]'
    job = f'"{role}"' if role else '[核实岗位]'
    base = f'{brand} {place}'
    years = list(range(year-1,year-5,-1)) if year else []
    local_years = sorted({r['year'] for group in hist.get('groups',[]) for r in group['rows']})
    extra = 'tip credit tip pool' if f.get('tips') else 'training pay'
    queries = {
        'current': [f'{base} {job} {yr} "Work and Travel" filetype:pdf', f'{base} seasonal employment benefits',f'{base} site:gov labor enforcement wages'],
        'history': [f'{base} {job} {y} "Work and Travel"' for y in years] or [f'{base} {job} summer job offer'],
        'peer': [f'{base} {yr} summer jobs housing filetype:pdf'],
        'safety': [f'{job} site:osha.gov safety', 'site:ecfr.gov 62.32 placement exclusions duties'],
        'season': [f'{base} summer operating hours {yr}', f'{place} seasonal closure summer'],
        'housing': [f'{base} seasonal employee housing rent deposit refund payroll deduction',
                    f'{state} lodging deduction wages site:gov'],
        'arrival': [f'{place} official airport shuttle summer schedule fares {yr}'],
        'transit': [f'{place} public transit summer weekend schedule last bus fares {yr}'],
        'food': [f'{place} grocery weekly ad prices',f'{place} laundromat wash dry prices'],
        'wage': [f'{place} minimum wage effective date {yr} site:gov',
                 f'{state} {extra} daily weekly overtime exemptions {yr} site:gov',
                 'site:dol.gov overtime seasonal amusement exemption bonuses regular rate'],
        'sponsor': ['site:j1visa.state.gov Summer Work Travel host employer sponsor additional job',
                    'site:ecfr.gov 62.32 additional jobs sponsor vetting']
    }
    topics = []
    sources = ctx.get('sources',[])
    notes = ctx.get('notes',[])
    for row in sources+notes:
        if 'topic' in row and (not isinstance(row['topic'],str) or row['topic'] not in TOPICS):
            raise ValueError('外查 topic 请使用首读 investigation.topics 中的 key。')
    sourced_years = sorted({x['season'] for x in sources if x.get('topic')=='history' and 'evidence' not in x
                            and type(x.get('season'))==int and x['season'] in years})
    for key, (section, label) in TOPICS.items():
        seen = {src['url'].split('#')[0] for src in sources if src.get('topic')==key}
        gaps = sum(1 for note in notes if note.get('topic')==key and note.get('gap') is True)
        topics.append(dict(key=key, label=label, section=section,
                           queries=[' '.join(q.split()) for q in queries[key]],sourceCount=len(seen), gaps=gaps))
    return dict(topics=topics,archive=_archive(f,identity,online),
                historyYears=sourced_years,local=dict(years=local_years,unmatchedYears=[y for y in years if y not in local_years],
                           transit=len(local.get('可能相关线路',[])),meal=bool(local.get('居住县开销')),
                           countyOptions=len(local.get('可能的县，多个时请手选',[]))),
                untagged=sum(1 for x in sources if 'topic' not in x))


def integrate(report, result):
    history = report['sections'][2]
    evidence = report['sections'][14]['lines']
    a = result['archive']
    history['lines'].append('Orange 公开招聘 · '+a['status']+'。'+
                            ('可能漏掉别名、其他渠道或改版页面。' if a['checked'] else ''))
    for row in a['candidates']:
        tag = '同名岗位候选' if row['sameRole'] else '其他或名称不同的岗位'
        title = f"Orange · {row['year']} · {row['employer']} · {row['role']}"
        pay = f"${row['rate']:.2f}/小时" if row['rate'] is not None else '时薪待核'
        hours = f"预计每周 {row['hours']:g} 小时" if row['hours'] is not None else '工时待核'
        history['links'].append(dict(title=title+' · '+a['checked'],url=row['url']))
        history['lines'].append('，'.join([title,tag,pay,hours]+row['differences'])+'。')
    if a['candidates']:
        history['lines'].append('以上仅对照同城同品牌第三方招募页，以开工栏识别年份。门店、批次与附件版本仍待核实，不能把网页预期或异岗报价套进个人测算。')
    if result['historyYears']:
        history['lines'].append('往季补查所附年份，须另核同址同岗 · '+'、'.join(map(str,result['historyYears']))+'。')
    found = [f"{t['label']} {t['sourceCount']}" for t in result['topics'] if t['sourceCount']]
    missing = [t['label'] for t in result['topics'] if not t['sourceCount']]
    gaps = [t['label'] for t in result['topics'] if t['gaps']]
    evidence.append('助手补查 · 按主题标注的来源网址数（同网址去重） · '+('、'.join(found) or '暂无')+'。'
                    +'内置资料和目录比对另列。来源数量无法证明材料独立或结论成立。')
    if result['untagged']:
        evidence.append(f"另有 {result['untagged']} 条补充资料未分类。")
    if missing:
        evidence.append('未附专项外查来源 · '+'、'.join(missing)+'。')
    if gaps:
        evidence.append('已记录未解决的问题 · '+'、'.join(gaps)+'。具体缺口见相应章节。')


def check_context(report,raw,text,ctx):
    """Route time/industry exceptions only when supported by position evidence."""
    f=raw['fields']
    s=[None]+report['sections']
    issues={i['code'] for i in raw['issues']}
    if 'late_commute' in issues or 'late_shift' in issues:
        s[5]['lines'].append('先把每周各班次实际带薪时段列清。SWT 限制工作时间主要落在 22:00 到次日 06:00 的岗位。单个晚班结束时间不足以下结论，交给 Sponsor 核实完整班表。')
        s[1]['lines'].insert(1,'请先确认最晚实际离场、夜间工时占比及可靠的返程安排。')
        s[5]['links'].append(dict(title='22 CFR 62.32(h)(8) · 夜间安排 · 2026-12-29',
                                  url='https://www.law.cornell.edu/cfr/text/22/62.32#h_8'))
        if not ctx.get('questions') and 'housing_job' in issues:
            s[14]['rows'][2]=['住宿负责人及 Sponsor','若住宿不合适，拒住或提前搬出对岗位有什么影响？夜班如何返程，能否给一周的实际排班？',
                              'Could declining or leaving staff housing affect my job? How can I get home after a late shift, and may I see a sample weekly roster?']
    venue=' '.join((f.get('employer') or '',f.get('role') or ''))
    cinema=(re.search(r'(?i)\b(?:cinemas?|movie theat(?:er|re)s?|multiplex)\b',venue)
            or (re.search(r'(?i)\btheat(?:er|re)s?\b',venue)
                and re.search(r'(?i)\b(?:movie theat(?:er|re)s?|cinemas?)\b',text)))
    if cinema:
        s[13]['lines'].insert(0,'若实际用工场所属于电影院，联邦加班可能适用专门例外。还要核对州法、当地规定和书面工资约定。未确认前，不把表列加班费计入回本依据。')
        s[13]['links'].append(dict(title='29 USC 213(b)(27) · 电影院 · 2026-12-29',
                                    url='https://www.law.cornell.edu/uscode/text/29/213#b_27'))
        if f.get('state')=='NC':
            s[13]['lines'].append('北卡罗来纳州需另查州法有无相应例外，联邦例外不能单独决定结果。')
            s[13]['links'].append(dict(title='NC § 95-25.14(a)(1)c · 2026-12-29',
                                      url='https://www.ncleg.gov/EnactedLegislation/Statutes/HTML/BySection/Chapter_95/GS_95-25.14.html'))
