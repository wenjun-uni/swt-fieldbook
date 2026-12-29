"""Page-local evidence for work windows, shift/access constraints and lodging.

Never copy arbitrary text into a report. Only normalized dates, clock times,
counts and known units/labels may leave this module. Nothing here changes pay.
"""
import calendar
from datetime import date
import re
import unicodedata

_MONTHS = {name.lower(): n for names in (calendar.month_abbr, calendar.month_name)
           for n, name in enumerate(names) if n}
_MONTHS['sept'] = 9
_MON = '(?:' + '|'.join(sorted(_MONTHS, key=len, reverse=True)) + r')\.?'
_DAY = r'\d{1,2}(?:st|nd|rd|th)?'
_DATE = (rf'(?:20\d\d-\d\d-\d\d|\d{{1,2}}/\d{{1,2}}(?:/20\d\d)?|'
         rf'(?:{_DAY}[\s-]+{_MON}|{_MON}[\s-]+{_DAY})(?:[,\s-]+20\d\d)?)')
_PAIR = re.compile(rf'({_DATE})(?:\s*(?:to|through|until|–|-|→|\|)\s*|\s+)({_DATE})\.?', re.I)
_PERIOD = re.compile(
    r'(?:dates?(?:\s+(?:hc|employer|host))?\s+is looking to fill|'
    r'(?:available|work|start and end|employment|contract|program|season|assignment|job)'
    r'\s+(?:date(?:s| ranges?)?|periods?|windows?|options?)|date pairs?|date options?|'
    r'start\s*[/&-]\s*end dates?)\s*:?\s*', re.I)
_CLOCK = r'(?:\d{1,2}(?::[0-5]\d)?\s*[ap]\.?m\.?|\d{1,2}:[0-5]\d|midnight|noon)'
_SPAN = re.compile(rf'(?<![\d:])({_CLOCK})\s*(?:-|to|until|through|and)\s*({_CLOCK})(?!\w)', re.I)


def _parse_day(token, fallback):
    """US numeric dates, ISO, and month names. No inferred rollover across years."""
    token = token.lower().replace('.', '')
    if re.fullmatch(r'20\d\d-\d\d-\d\d', token):
        return date.fromisoformat(token)
    parts = re.findall(r'[a-z]{3,}|\d+', token)
    year = int(parts[2]) if len(parts) > 2 else fallback
    if not year:
        raise ValueError('year')
    a, b = parts[:2]
    if b in _MONTHS:
        a, b = b, a
    month = _MONTHS[a] if a in _MONTHS else int(a)
    return date(year, month, int(b))


def _clock(token):
    simplified = re.sub(r'[\s.]', '', token.lower())
    if simplified in ('midnight', 'noon'):
        return 0 if simplified == 'midnight' else 720
    parts = re.fullmatch(r'(\d{1,2})(?::(\d\d))?([ap]m)?', simplified)
    hour, minute = int(parts[1]), int(parts[2] or 0)
    if parts[3]:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if parts[3] == 'pm' else 0)
    return hour * 60 + minute if hour < 24 else None


def _hm(n):
    return f'{n//60:02d}:{n%60:02d}'


def _pages(text):
    for page in (text or '').split('\f'):
        clean = unicodedata.normalize('NFKC', page).translate(str.maketrans('–—−‑', '----'))
        yield [' '.join(s.strip(' \t•*').split()) for s in clean.splitlines() if s.strip()]


def _paired_dates(pages, fields, add, warn):
    season = {int(str(fields[key])[:4]) for key in
              ('year','start','end','earliestStart','latestStart','earliestEnd','latestEnd')
              if fields.get(key) and re.match(r'^20\d\d(?:-|$)', str(fields[key]))}
    year = next(iter(season)) if len(season) == 1 else None
    results, seen = [], set()
    last_header = 0
    for page, lines in enumerate(pages, 1):
        summaries, inferred, block, continued = [], False, False, False
        for i, line in enumerate(lines):
            if i < 2 and re.fullmatch(r'(?:page )?\d{1,3}\s*(?:/|of)\s*\d{1,3}|position details', line, re.I):
                continue
            header = _PERIOD.match(line)
            if header:
                last_header = page
                block = True
                line = line[header.end():]
                if not line:
                    continue
            pair = _PAIR.fullmatch(re.sub(r'^(?:option|batch|group)\s*\w+[:.)]\s*', '', line, flags=re.I))
            if not pair:
                block = False
                continue
            if not block:
                # Require a block or a second, comparable date line within the page.
                if (not last_header or page != last_header+1 or i+1 >= len(lines)
                        or not _PAIR.fullmatch(lines[i+1]) or re.search(
                            r'\b(?:holidays?|training|closure|vacation|blackout|orientation|housing)\b',
                            lines[i-1] if i else '', re.I)):
                    continue
                continued = True
                block = True
            try:
                left, right = [_parse_day(v, year) for v in pair.groups()]
                if right < left:
                    raise ValueError('order')
            except (ValueError, TypeError):
                warn('window_unclear', '日期组合的年份、日期或先后顺序不明确，未自动跨年或拼接。', [page])
                continue
            if (left, right) in seen:
                continue
            seen.add((left, right))
            days = (right-left).days + 1
            if not all(re.search(r'20\d\d', token) for token in pair.groups()):
                inferred = True
            results.append(dict(start=left.isoformat(),end=right.isoformat(),days=days,page=page))
            weeks = f'，整 {days//7} 周' if days % 7 == 0 else ''
            summaries.append(f'{left} 至 {right}（{days} 天{weeks}）')
        if summaries:
            basis = '，缺少年份的日期按材料季别推算' if inferred else ''
            add(5, page, ('疑似续表日期组合，需对照原页' if continued else '日期组合') + basis + ' · ' + '、'.join(summaries)
                + '。仅为含首尾日的日历长度，须确认所属批次和个人日期，不能跨组拼接或保证有薪周。')
    return results


def _reverse_form(rows, flags):
    """Infer layout only inside one page. Ambiguous runs of yes/no are unsafe."""
    votes = set()
    numeric = set()
    for i, row in enumerate(rows):
        if not row.endswith(('?', ':')):
            continue
        key = row.lower().rstrip(':?').strip()
        if key in flags:
            pattern = r'(?:yes|no)\.?'
        elif key in ('commute cost', 'estimated weekly cost', 'pay rate'):
            pattern = r'(?:USD\s*|\$\s*)[\d.]+'
        elif key == 'estimated distance to company':
            pattern = r'[\d.]+(?:\s*(?:km|mi|miles?))?'
        elif key == 'state':
            pattern = r'[A-Z]{2}'
        else:
            continue
        before = i > 0 and re.fullmatch(pattern, rows[i-1], re.I)
        after = i+1 < len(rows) and re.fullmatch(pattern, rows[i+1], re.I)
        if bool(before) != bool(after):
            votes.add(bool(before))
            if key not in flags:
                numeric.add(bool(before))
    # A blank checkbox next to a different label must not borrow its value.
    if len(numeric)==1:
        return numeric.pop()
    return votes.pop() if len(votes) == 1 else None


def _value(rows, index, inline, reverse, pattern):
    """Read only a validated value in the known orientation, never from another page."""
    token = inline.strip()
    if not token and reverse is None:
        nearby = {rows[i].lower() for i in (index-1, index+1)
                  if 0 <= i < len(rows) and re.fullmatch(pattern, rows[i], re.I)}
        if len(nearby) != 1:
            return None
        token = nearby.pop()
    if not token:
        neighbour = index + (-1 if reverse else 1)
        if 0 <= neighbour < len(rows):
            token = rows[neighbour]
    return re.fullmatch(pattern, token, re.I)


def _schedule(flat, page, add):
    weekend = (r'(?<!no )(?<!not )\b(?:weekends?(?: \([a-z -]+\))?(?: and holidays?)? '
               r'(?:(?:is|are) )?required|must (?:be able to )?work (?:on )?weekends|including weekends)\b')
    if re.search(weekend, flat):
        msg = ('需在周末和节假日工作' if re.search(r'weekends and holidays (?:is |are )?required', flat)
               else '排班涉及周末')
        add(5, page, msg+'，确认轮休日及请假规则。')
    variable = (r'\bschedules? (?:may |can |will )?(?:vary|change) (?:daily|weekly|from week to week|depending on)|'
                r'\b(?:varying|rotating|variable) shifts?\b|'
                r'\b(?:no|cannot guarantee a|not be possible to have a) (?:set|fixed) schedule')
    if re.search(variable, flat) and not re.search(r'\b(?:no|without|not) (?:varying|rotating|variable) shifts?',flat):
        rotation = '，涉及早、午、晚班' if re.search(r'morning,? afternoon,? and evening shifts?', flat) else ''
        add(5, page, '排班可能变动'+rotation+'。确认提前多久发班表、临时改班与二工冲突如何处理。')
    if re.search(r'\b(?:friends|couples|groups|traveling together)\b[^.]{0,75}'
                 r'(?:cannot be guaranteed|may not|not guaranteed)[^.]{0,45}same (?:day off|shift|schedule)', flat):
        add(5, page, '同行者可能无法同休或同班，需分别安排返程。')


_COUNTS = {word: i for i,word in enumerate(
    'zero one two three four five six seven eight nine ten eleven twelve'.split()) if i}
_COUNT = r'(?:[1-9]|1\d|'+'|'.join(_COUNTS)+r')'


_ENDPOINT=re.compile(
    r'\b(?:(?:some|your|our|early|late|evening|morning|night|closing|opening|work|first|last) )?'
    r'shifts? (?:(?:may|can|could|will|typically|sometimes|often|usually) )?'
    r'(start|begin|end|finish|conclude)s? (?:at |by |as (?:early|late) as |around |up to )?'
    rf'({_CLOCK})(?!\w)')
_DURATION=re.compile(r'(?<![-\d])\b(\d{1,3}|'+ '|'.join(_COUNTS)+r'|fifteen|twenty|thirty)'
                     r'[ -]*(?:mins?\.?|minutes?)[ -]+(bike(?: ride)?|bicycle(?: ride)?|walk(?:ing)?)\b')


def _endpoints(flat,page,add):
    """Standalone shift limits may describe different days or assignments."""
    ends=set()
    for m in _ENDPOINT.finditer(flat):
        prefix=re.split(r'[.!?;]',flat[max(0,m.start()-75):m.start()])[-1]
        if re.search(r"\b(?:no|not|never|cannot|won't|without|airport|train|shuttle|bus|office|check.in|pickup|visitor|guest|manager|supervisor|security)\b",prefix):
            continue
        clock=_clock(m[2])
        if clock is None:
            continue
        start=m[1] in ('start','begin')
        event='开始' if start else '结束'
        night=clock<5*60 or clock>=21*60
        if night and not start:
            ends.add(clock)
        suffix='。确认是否还需收尾、交接和等车。' if not start else '。不同班次的起止时间不能拼成一班或据此计算工时。'
        qualifier='可早至' if 'as early as' in m[0] else '可晚至' if 'as late as' in m[0] else '可能在'
        add(5,page,'部分班次'+qualifier+' '+_hm(clock)+' '+event+suffix)
    return ends


def _route(flat,page,add):
    """Pair only modes in the same commute sentence. Exclude local attractions."""
    times={}
    summaries=[]
    if re.search(r'\b(?:no public (?:transportation|transit)|public (?:transportation|transit) is not available)\b',flat):
        add(7,page,'材料称当地缺少公共交通。核实当季线路、夜间返程和采购安排，到岗接送与下班交通分开确认。')
    for sentence in re.split(r'[!?;]|\.(?!\d)',flat):
        if not (re.search(r'\b(?:housing|dorm(?:itory)?|home|apartment|lodging|commute)\b',sentence)
                and re.search(r'\b(?:work(?:site|place| location)?|job site|employer|host company|company)\b',sentence)):
            continue
        if re.search(r'\b(?:not|never|cannot|no|unsafe|unavailable|airports?|airfields?|airlines?|terminals?|less (?:than|then)|beach|grocery|store|bus stop|shopping|tour|downtown|at least|more than|up to|within)\b',sentence):
            continue
        dist=re.search(r'(?<![-.\d])\b(\d{1,2}(?:\.\d+)?) *(miles?|km)\b',sentence)
        summary=[]
        if dist and not re.search(r'\d+ *(?:-|to) *$',sentence[:dist.start()]):
            n=float(dist[1])
            summary.append(f'{n:g} 公里' if dist[2]=='km' else f'{n:g} 英里（约 {n*1.609344:.2f} 公里）')
        for m in _DURATION.finditer(sentence):
            if re.search(r'\d+ *(?:-|to) *$',sentence[:m.start()]):
                continue
            mode='步行' if m[2].startswith('walk') else '骑车'
            value=int(m[1]) if m[1].isdigit() else {**_COUNTS,'fifteen':15,'twenty':20,'thirty':30}[m[1]]
            if not 0<value<=180:
                continue
            times.setdefault(mode,set()).add(value)
            summary.append(f'{mode}约 {value} 分钟')
        if summary:
            summaries.append(tuple(summary))
    for summary in dict.fromkeys(summaries):
        if not any(set(summary)<set(other) for other in summaries):
            add(7,page,'住处与工作点的通勤说明 · '+'、'.join(summary)+'。核对实际起终点、出入口及单程用时。')
    distinct_routes={item for summary in summaries for item in summary if '英里' in item or '公里' in item}
    if len(distinct_routes)>1 or any(len(options)>1 for options in times.values()):
        add(7,page,'有多条路线或不同用时，未指定住处前暂停推算抵达时间。')
        return {}
    return times



_LAST_RIDE = re.compile(
    r'\b(?:last|final) (?:(?:free|staff|employee|return|evening|housing|company) )*'
    r'(?:shuttle|bus)(?: (?:to|for) (?:staff |employee )?(?:housing|dorms?|lodging))? '
    r'(?:leaves|departs|runs)(?P<route>[^.;!?\d]{0,76}?) (?:at )?(?P<time>'+_CLOCK+r')(?!\w)')


def _last_ride(ends, pages, add, warn):
    """Compare unambiguous late shifts and staff return service only. No airport pickup inference."""
    clocks = set().union(*ends.values())
    if len(clocks) != 1:
        return
    rides = {}
    for page, rows in enumerate(pages,1):
        flat = ' '.join(rows).lower()
        for m in _LAST_RIDE.finditer(flat):
            ctx = re.split(r'[.!?;]',flat[max(0,m.start()-55):m.start()])[-1]+m[0]
            if (re.search(r"\b(?:not|no|never|airport|arrivals?|pickup|tour|store|from (?:staff |employee )?(?:housing|dorms?)|to work)\b",ctx)
                    or not re.search(r'\b(?:to|for) (?:staff |employee )?(?:housing|dorms?|lodging)\b',m[0])):
                continue
            t = _clock(m['time'])
            if t is not None:
                rides.setdefault(t,[]).append(page)
    if len(rides) != 1:
        return
    end, departure = next(iter(clocks)), next(iter(rides))
    delta = departure-end
    if abs(delta) > 6*60:
        return
    refs = sorted(set(ends)|set(rides[departure]))
    desc = (f'早走 {abs(delta)} 分钟，需另核调班或返程费用' if delta < 0 else
            f'还剩 {delta} 分钟，未扣收尾和步行，不能保证赶上')
    msg = f'若为同日同路线，{_hm(end)} 下班，回宿舍末班车 {_hm(departure)} 发车，{desc}。'
    add(7,'、'.join(map(str,refs)),msg)
    if delta < 0:
        warn('missed_shuttle',msg,refs)
    return dict(end=_hm(end),last=_hm(departure),minutes=delta,pages=refs)

def _return_home(ends,routes,add):
    if not ends:
        return
    refs=set(ends)|set(routes)
    pages='、'.join(map(str,sorted(refs)))
    clocks=set().union(*ends.values())
    if len(clocks)!=1 or len(routes)>1:
        add(7,pages,'有多组晚班或住处线索，先按本人班次和床位配对，再单独核算返程。')
        return
    clock=next(iter(clocks))
    times=next(iter(routes.values()),{})
    options=[]
    for mode,mins in times.items():
        if len(mins)==1:
            when=clock+next(iter(mins))
            options.append(mode+'约 '+('次日 ' if when>=1440 else '')+_hm(when%1440))
    if options:
        add(7,pages,'若 '+_hm(clock)+' 结束后立即离场、返程与去程用时相同，预计到住处时间为'+'、'.join(options)+
            '。未计收尾、等候或绕行，不能据此判断夜间路线安全。核实照明、人行道、过街点和备用接送。')


def _house(flat,page,add):
    if not re.search(r'\b(?:housing|dormitory|house|bedrooms?|apartment|accom+odation)\b',flat):
        return
    total=re.search(rf'\b(?:a total of )?({_COUNT}) (?:participants|students|residents|people|employees) (?:will )?share (?:the |a |this )?(?:housing|house|apartment|home)\b',flat)
    split=re.search(rf'\b({_COUNT}) (?:people|students|residents|participants) sharing a (?:bed)?room in ({_COUNT}) of the (?:bed)?rooms?,? and '
                    rf'({_COUNT}) (?:people|students|residents|participants) sharing the (?:master |main |other |last )?(?:bed)?room\b',flat)
    def count(x):
        return int(x) if x.isdigit() else _COUNTS[x]
    if total and not re.search(r'\b(?:not|no|up to) $',flat[:total.start()]):
        number=count(total[1])
        layout=''
        if split:
            per,rooms,other=map(count,split.groups())
            bedrooms=re.search(rf'\b({_COUNT}) bedrooms? in (?:the |a |this )?(?:house|home|apartment)', flat)
            if per*rooms+other==number and (not bedrooms or count(bedrooms[1])==rooms+1):
                layout='，'+str(rooms+1)+' 间卧室分配为 '+' + '.join(map(str,[per]*rooms+[other]))+' 人'
            else:
                layout='，卧室分配与总数待核'
        add(6,page,f'整套住宿由 {number} 人合住'+layout+'。确认分配到哪间房、卫浴共用人数和储物空间。')
    if re.search(r'\bfull kitchen\b',flat) and not re.search(r'\b(?:no|without|not|lack of) (?:a )?full kitchen|full kitchen (?:is )?(?:closed|unavailable|not available)',flat):
        add(6,page,'住宿列有完整厨房，核实炊具、冰箱空间和多人共用时段。')
    if re.search(r'\b(?:washers?|washing machines?) (?:and|&|/) (?:a )?dryers?\b',flat) and not re.search(r'\b(?:no|not|without|lack of) (?:a )?(?:washer|washing machine)|dryers? (?:are |is )?(?:not available|closed|unavailable)',flat):
        add(6,page,'住宿提及洗衣机和烘干机，另核使用费、开放时间和洗涤用品。')


def _occupants(flat, page, add):
    occ = re.search(r'\b([1-9]|1\d)\s*(?:-|to)\s*([1-9]|1\d)\s*(?:people|persons|students|residents)\s*(?:per|in a|to a)\s*room',flat)
    if occ and int(occ[1]) <= int(occ[2]):
        add(6,page,f'每间约 {occ[1]}–{occ[2]} 人，核对本人分房与床位。')
    else:
        occ = re.search(rf'(?<!-)\b({_COUNT}) (?:people|persons|students|residents|employees|beds) '
                        r'(?:per|in each|to a|in a) (bedroom|room)\b', flat)
        if occ and not re.search(r'(?:to|[-/]|not|no) $',flat[:occ.start()]):
            amount = _COUNTS.get(occ[1], occ[1])
            unit = '张床' if ' beds ' in occ[0] else '人'
            room = '间卧室' if occ[2] == 'bedroom' else '间房'
            add(6, page, f'材料提及每{room} {amount} {unit}，核实实际分房、卫浴共用人数及储物空间。')
    common = re.search(r'\b(?:sharing a common|shared|communal|common) (?:space|area|kitchen|room)\b'
                       r'[^.;]{0,160}', flat)
    if common and not re.search(r'\b(?:no|not|without|unavailable|closed)\b', common[0]):
        equipment = [name for term,name in ((r'microwaves?', '微波炉'), (r'refrigerators?|fridges?', '冰箱'),
                      (r'sinks?', '水槽'), (r'bathrooms?', '卫浴'), (r'stoves?|cooktops?', '灶具'))
                     if re.search(r'\b(?:'+term+r')\b', common[0])]
        if equipment:
            add(6, page, '共用空间提到'+'、'.join(equipment)+'。确认能否做饭及设备使用限制。')
    utilities = re.search(r'\b(?:utilities (?:are )?(?:included|provided)|includes (?:all )?utilities)\b'
                          r'[^.;]{0,70}',flat)
    if utilities and not re.search(r'\b(?:no utilities|not includ(?:e|ing) utilities|not all utilities|utilities (?:included|provided)[:?] *(?:no|none)|without utilities)\b',flat):
        examples = [name for term,name in ((r'water', '水'),(r'electric(?:ity)?', '电'),(r'wi-?fi|internet', '网络'),
                    (r'heat(?:ing)?', '供暖'),(r'cooling', '制冷')) if re.search(r'\b(?:'+term+r')\b', utilities[0])]
        detail = '（列举'+'、'.join(examples)+'）' if examples and not re.search(r'\b(?:except|excluding|not|no)\b',utilities[0]) else ''
        label = '材料写明提供水电等公用设施，是否另付公用费需确认' if 'provided' in utilities[0] else '材料写明包含公用费'
        add(6,page,label+detail+'，另查上限和除外项。')


def _remote(flat, rows, page, add):
    onsite = any(re.fullmatch(r'(?:housing(?: is)? |(?:estimated )?distance to company: )?on[ -](?:property|site)\.?', row, re.I)
                 for row in rows)
    if onsite and re.search(r'\b(?:housing|bedrooms?|dormitory|commute|distance to company|accommodation)\b',flat):
        add(7,page,'材料标注场内住宿，确认分配楼栋与上下班步行距离，采购或就医另核交通。')
    weak = (r'\b(?:limited|poor|no|unreliable) (?:cell(?:ular)?|mobile)(?: phone)? (?:service|reception|coverage)|'
            r'\b(?:cell(?:ular)?|mobile)(?: phone)? (?:service|reception|coverage) (?:is |can be )?(?:limited|poor|unreliable|unavailable)')
    if re.search(weak,flat) and not re.search(r'\b(?:not|no) limited (?:cell|mobile)',flat):
        wifi = '有无线网络线索，' if re.search(r'(?<!no )(?<!without )\bwi-?fi\b(?! (?:is )?(?:not|unavailable))',flat) else ''
        add(6,page,wifi+'手机信号可能受限，提前保存离线地图和接送联系人，确认备用联络方式。')
    if re.search(r'(?<!not )(?<!no )(?<!not a )\bremote (?:area|location|community)\b', flat):
        add(7,page,'材料提到地处偏远，核实定期采购、就医及离岗返程安排。')
    bath = re.search(r'\b([1-9]) shared bathrooms? for (\d{1,2})\s*(?:-|to)\s*(\d{1,2}) people\b',flat)
    if bath and 0 < int(bath[2]) <= int(bath[3]):
        add(6,page,f'另有 {bath[2]}–{bath[3]} 人共用 {bath[1]} 间卫浴的描述，人数口径与每间卧室分开。')


def _arrival(flat, page, add, warn):
    """Do not interpret a one-time pickup or public office hours as a daily shuttle."""
    pickup = re.search(r'\b(?:will (?:be picked up by (?:your |the )?(?:employer|host)|provide transportation '
                       r'to (?:the )?worksite upon arrival)|(?:airport|arrival) pick[ -]?up (?:is )?(?:available|provided)|'
                       r'(?:employer|host company) will pick you up)\b',flat)
    if not pickup or re.search(r'\b(?:no|not|without) $',flat[:pickup.start()]):
        return False
    add(7,page,'抵达说明提及到岗接送，需提前确认预约、集合点与费用，不能据此推断有日常班车。')
    office = re.search(r'\b(?:social security|ss|ssa) office\b',flat)
    before = re.search(r'\b(?:appointment|schedule a visit)[^.]{0,100}(?:before|prior to) (?:your )?arrival\b',flat)
    after = re.search(r'\bafter [^.]{0,80}(?:application|appointment|visit)[^.]{0,90}(?:picked up|pick you up)\b',flat)
    if office and (before or after):
        msg = '文件提示先确认抵达前预约社保办事处的要求。' if before else ''
        if after:
            msg += '接送与完成申请或到访有关，核对若未办成能否改约接送。'
        add(7,page,msg+'实际办理日期与流程向 Sponsor 和办事机构复核。')
        warn('arrival_sequence','办事与接送可能有先后条件，须确认预约、晚到及临时住宿安排。',[page])
    for span in _SPAN.finditer(flat):
        prefix = re.split(r'[.;!?]\s+',flat[max(0,span.start()-100):span.start()])[-1]
        start, end = map(_clock,span.groups())
        if start is None or end is None or re.search(r'\b(?:no|not|never|cannot)\b',prefix):
            continue
        interval = _hm(start)+'–'+_hm(end)
        if office and re.search(r'office hours?\b',prefix):
            weekdays = '周一至周五 ' if re.search(r'mon(?:day)?\s*(?:-|to)\s*fri(?:day)?',prefix) else ''
            closed = '，并写周末关闭' if re.search(r'(?:sat(?:urday)?-sun(?:day)?|weekends?):? closed',flat) else ''
            add(7,page,'原件所列办事时间 '+weekdays+interval+closed+'，出发前复核当日开放及预约状态。')
        elif re.search(r'\b(?:pick(?:ed)?[ -]?up|pick you up|shuttle)\b',prefix):
            add(7,page,'原件到岗接送时段 '+interval+'，须确认当天是否安排及延误后的替代方案。')
    drive = re.search(r'\b(\d{1,2}(?:\.\d)?)\s*(?:to|-)\s*(\d{1,2}(?:\.\d)?)\s*[- ]hours? drive\b',flat)
    if drive and 0 < float(drive[1]) < float(drive[2]):
        add(7,page,f'另列车程约 {drive[1]}–{drive[2]} 小时，核实接送后到宿舍的时间。')
    if re.search(r'(?<!not )\b(?:check into|stay (?:at|in)|book) (?:an? |the )?(?:hotel|hostel|motel)\b',flat):
        add(7,page,'文件提到临时住宿，晚到时先确认是否需自行预订、付款及次日接驳。')
    return True


def _connections(flat, page, add, warn):
    """Keep arrival transfers separate from everyday commuting and local attractions."""
    if re.search(r'\b(?:must|should|need to) (?:contact|notify|inform) (?:the |your )?(?:employer|host company)'
                 r'[^.]{0,100}(?:before|prior to) (?:your )?arrival', flat):
        add(7, page, '材料要求抵达前通知雇主行程，联络时一并确认入住与领钥匙时间。')
    if re.search(r'\bmust check in (?:on|via|through|with) [^.]{1,55}(?:the day you arrive|on arrival)', flat):
        add(7, page, '材料要求抵达当天另行签到，请向 Sponsor 确认入口与截止时间。')
    if re.search(r'\b(?:responsible for (?:providing |arranging )?|must (?:provide|arrange) )'
                 r'(?:your|their|his or her) own transportation to (?:and from )?(?:the )?work\b', flat):
        add(7, page, '日常上下班交通由本人安排，抵达接驳和每天通勤需分别核算。')
    walk = re.search(r'(?<![-\d])\b(\d{1,2})[ -]*(?:minutes?|mins?\.?)[ -]+walk(?:ing)?'
                     r'(?: distance)? (?:of|to|from) (?:your |the )?(?:work(?:site|place| location)?|job site|office)\b', flat)
    if walk and not re.search(r'\b(?:not|over|more than|at least|no|\d+ (?:to|-)) (?:a )?$',flat[:walk.start()]):
        qualifier = '在' if re.search(r'\bwithin (?:a |an )?$',flat[:walk.start()]) else '约'
        suffix = '内' if qualifier == '在' else ''
        add(7, page, f'材料提到步行到岗{qualifier} {walk[1]} 分钟{suffix}，需核宿舍分配、实际路线及夜间条件。')
    ferry = re.search(r'(?<!not )(?<!never )\b(?:take|board|get|catch|by|ride|use) (?:the |a )?(?:passenger |car )?ferry\b|'
                      r'\bferry (?:terminal|dock|schedule|connection)\b', flat)
    if not ferry or not re.search(r'\b(?:travel instructions|arrival instructions|fly into|upon arriv|'
                                  r'from (?:the )?airport|airport transfer|arrival information|to (?:the )?worksite)', flat):
        return False
    parts = [name for term, name in ((r'fly into|from (?:the )?airport', '机场'),
             (r'(?:take|catch|board) (?:the |a )?(?:\w+ )?bus', '巴士'),
             (r'(?:take|catch|board) (?:the |a )?(?:\w+ )?train', '火车'),
             (r'taxi|uber|lyft|rideshare', '出租车或网约车'),(r'ferry', '渡轮'))
             if re.search(r'\b(?:'+term+r')\b', flat)]
    add(7, page, '抵达说明涉及'+'、'.join(parts)+'。按抵达日逐段核对换乘点、行李、票价与末班，另留误船过夜费。')
    if re.search(r'\b(?:not (?:run|operate|sail)[^.]{0,68}(?:every day|daily)|not daily|'
                 r'limited (?:ferry )?service|weekends? only|seasonal (?:ferry|service))\b',
                 flat[max(0,ferry.start()-320):ferry.end()+180]):
        warn('seasonal_connection', '抵达路线附近有季节性或非每日运营提示，须按日期核实具体出发点及错过末班的替代路线。', [page])
        add(7, page, '材料提示部分线路并非每天运行或存在季节限制，请先核实班次再订不可退的机票。')
    return True


def inspect(text, fields):
    pages = list(_pages(text))
    lines, issues = {}, []

    def add(section, page, msg):
        s = f'第 {page} 页 · {msg}'
        if not any(old.endswith(' · '+msg) for old in lines.setdefault(section, [])):
            lines[section].append(s)

    def warn(code, msg, refs):
        for issue in issues:
            if issue['code'] == code:
                issue['pages'] = sorted(set(issue['pages'] + refs))
                return
        issues.append(dict(code=code, message=msg, pages=sorted(set(refs))))

    windows = _paired_dates(pages, fields, add, warn)
    bool_fields = {
        'company provides transportation': (7, '日常通勤栏列公司提供交通，确认适用条件和末班。', '日常通勤栏列公司不提供交通，核实步行路线或替代方式。'),
        'second job allowed': (11, '雇主栏允许二工，仍须取得 Sponsor 确认。', '雇主栏不允许二工，避免依靠额外收入回本。'),
        'possibility of job change': (11, '列有换岗可能，需另问条件、审批及住宿影响。', '文件列无换岗选项，若工作不适应应尽早联系 Sponsor。'),
        'company provided housing': (6, '列有雇主住宿，须再确认床位及租约。', '未提供雇主住宿，需另核房源和费用。'),
    }
    shift_pages, no_ride, unknown_distance, meals, dispatch, bools = [], [], [], [], [], {}
    zero = []
    late_ends, routes = {}, {}
    ferry = False
    arrival = False
    included = []
    for page, rows in enumerate(pages, 1):
        reverse = _reverse_form(rows, bool_fields)
        flat = ' '.join(rows).lower()
        for i, row in enumerate(rows):
            m = re.fullmatch(r'([a-z /-]+?)\s*[?:]+\s*(.*)', row, re.I)
            if not m:
                continue
            key = m[1].strip().lower()
            if key in ('gender restrictions','housing gender restrictions') and re.search(r'\b(?:housing|dormitory|house|bedrooms?|apartment|accom+odation)\b',flat):
                value=_value(rows,i,m[2],reverse,r'(female|male|women|men)s?[ -]only\.?')
                if value:
                    limited='女性' if value[1].lower() in ('female','women') else '男性'
                    add(6,page,'住宿限制栏写明仅限'+limited+'入住。仅描述该房源，其他房源与适用性需确认。')
            if key in bool_fields:
                val = _value(rows, i, m[2], reverse, r'(yes|no)\.?')
                if not val:
                    if key=='second job allowed' and reverse is True and i and rows[i-1].endswith(('?',':')):
                        add(11,page,'原件二工栏空白或方向不明，须向雇主和 Sponsor 书面确认。')
                    continue
                yes = val[1].lower() == 'yes'
                if key in bools and bools[key][0] != yes:
                    warn('logistics_conflict', '交通、住宿或兼岗选项有相反表述，核对不同批次及适用范围。', [bools[key][1], page])
                bools[key] = yes, page
                section, positive, negative = bool_fields[key]
                add(section, page, positive if yes else negative)
                if key == 'company provides transportation' and not yes:
                    no_ride.append(page)
            if key == 'commute cost' and _value(rows, i, m[2], reverse, r'(?:USD\s*|\$\s*)?0+(?:\.0+)?'):
                zero.append(page)
                add(7, page, '通勤成本栏为 $0，不能据此认定提供夜班接送或备用交通免费。')
            if key == 'second job availability':
                val = _value(rows, i, m[2], reverse, r'(?:no,? )?unlikely\.?|no|yes,? (?:likely|possible)|yes')
                if val:
                    availability = '机会有限' if re.match('no|unlikely', val[0], re.I) else '可能有机会'
                    add(11, page, '二工可得性栏提示'+availability+'。另需向雇主和 Sponsor 核实许可与班表。')
            if key in ('estimated distance to company','distance to work','distance to workplace',
                       'distance from housing to work','commute distance','distance to worksite'):
                upper = _value(rows, i, m[2], reverse, r'less (?:than|then) (\d+(?:\.\d+)?) (miles?|mi|km)\.?')
                if upper:
                    add(7, page, '通勤距离栏标注少于 '+upper[1]+(' 公里' if upper[2].lower()=='km' else ' 英里')+'。仍需核实员工入口与步行路线。')
                    continue
                walk = _value(rows, i, m[2], reverse, r'(\d{1,3})[ -]*(?:mins?\.?|minutes?)[ -]+walk(?:ing)?\.?')
                if walk:
                    add(7, page, f'距离栏注明步行约 {walk[1]} 分钟。按宿舍、实际入口和分段班次数核对单日往返。')
                    continue
                val = _value(rows, i, m[2], reverse, r'(\d{1,3}(?:\.\d{1,2})?)\s*(miles?|mi|km|kilomet(?:er|re)s?|minutes?|mins?)?\.?')
                if not val:
                    if _value(rows, i, m[2], reverse, r'on[ -]?site(?: or nearby)?[,; ]+transportation provided by employer if needed'):
                        add(7, page, '住宿注明在场内或附近，接送按需提供，需问适用条件与预约方式。')
                    continue
                n, unit = float(val[1]), (val[2] or '').lower()
                if unit.startswith('min'):
                    add(7, page, f'距离栏填 {n:g} 分钟，核准单程还是往返及出行方式。')
                elif unit:
                    km = unit.startswith('k')
                    dist = f'{n:g} 公里' if km else f'{n:g} 英里，约 {n*1.609344:.2f} 公里'
                    add(7, page, '至工作地点的标注距离 '+dist+'。确认具体出入口和实际路线。')
                elif n > 0:
                    unknown_distance.append(page)
                    warn('distance_unit', f'通勤距离 {n:g} 未注明单位，先确认英里或公里和实际工作点。', [page])
                    add(7, page, f'若 {n:g} 公里，按步行每小时 5 公里估算约 {round(n*12)} 分钟。'
                        f'若 {n:g} 英里，约 {n*1.609344:.2f} 公里，步行约 {round(n*1.609344*12)} 分钟。'
                        '仅作单程量级对照，不代表路线可通行或适宜夜行。')
            if key in ('commute options','commute method','transportation to worksite'):
                val = _value(rows, i, m[2], reverse, r'[a-z ,;/&-]{2,85}')
                if val and not re.search(r'\b(?:no|not|without|cannot|unsafe)\b',val[0],re.I):
                    options = [cn for pattern, cn in ((r'walk(?:ing)?','步行'),(r'bicycl(?:e|ing)|bike|biking','骑车'),
                               (r'bus','公交或大巴'),(r'shuttle','班车'),(r'carpool','拼车'),(r'taxi','出租车'))
                               if re.search(r'\b(?:'+pattern+r')\b', val[0], re.I)]
                    if options:
                        add(7,page,'通勤选项 · '+'、'.join(options)+'。需要确认费用、路线和覆盖时段。')
        for span in _SPAN.finditer(flat):
            before = flat[max(0,span.start()-110):span.start()]
            prefix = re.split(r'[.;!?]\s+',before)[-1]
            start, end = map(_clock, span.groups())
            if start is None or end is None:
                continue
            interval = _hm(start)+'–'+_hm(end)
            if re.search(r'\b(?:report to|reporting times?|check[ -]?in hours?|arrival hours?|arrive between|arrival window|reporting hours?)\b',prefix):
                add(5,page,'报到或入住时段 '+interval+'。转车、晚点和领钥匙另留时间，错过接待要先核实当晚住宿。')
                dispatch.append(page)
            elif (re.search(r'\b(?:work(?:ing)? hours?|shifts?|hours can vary|work between|schedule|hours of work)\b',prefix)
                  and not re.search(r'\b(?:open|business hours|office|store hours|restaurant hours|not|no|cannot)\b',prefix)):
                add(5,page,'班次时段线索 '+interval+'。不等于连续带薪工时，需另核收尾和交接。')
                if end >= 21*60 or end < start:
                    shift_pages.append(page)
                    if end >= 21*60 or end < 5*60:
                        late_ends.setdefault(page,set()).add(end)
        ends=_endpoints(flat,page,add)
        if ends:
            late_ends.setdefault(page,set()).update(ends)
            shift_pages.append(page)
        route=_route(flat,page,add)
        if route:
            routes[page]=route
        _house(flat,page,add)
        # Deposit return can be delayed by other tenants and by required bank documentation.
        if 'deposit' in flat:
            if re.search(r'\bjointly (?:responsible|liable) for (?:any )?damages?\b',flat):
                more = '损失超过押金还可能追收。' if 'liable for any remaining balance' in flat else ''
                add(6,page,'损坏赔偿涉及共同责任。'+more+'入住前核对室友责任、验房照片和争议处理。')
        late = re.search(r'\bshifts? (?:may |can |typically )?start between ('+_CLOCK+r') and ('+_CLOCK+r') and end after ('+_CLOCK+r')(?!\w)',flat)
        if late and all(_clock(t) is not None for t in late.groups()):
            a,b,c=(_clock(t) for t in late.groups())
            if a<=b:
                add(5,page,f'示例开班 {_hm(a)}–{_hm(b)}，下班晚于 {_hm(c)}，未给出确切下班时间。')
                if c>=21*60 or c<5*60:
                    shift_pages.append(page)
                    add(7,page,'班次结束时间没有明确上限，需核实下班后末班车、步行路段与替代交通费。')
        if re.search(r'\bsecond job without (?:first )?obtaining (?:permission|approval)\b',flat):
            add(11,page,'原件要求第二份工作开始前先获批准，雇主允许不代表手续已办妥。')

        _schedule(flat, page, add)
        _occupants(flat, page, add)
        _remote(flat, rows, page, add)
        arrival = _arrival(flat, page, add, warn) or arrival
        ferry = _connections(flat, page, add, warn) or ferry
        if re.search(r'(?<!no )\bdouble shifts? (?:may|can|will|are required)\b(?! not)|\bmay (?:work|be scheduled for) double shifts?',flat):
            add(5,page,'可能有双班，确认中间空档、休息与交通，不能直接推算加班收入。')
        if re.search(r'(?<!no )(?<!not )\b(?:split shifts? (?:may|can|will|are required)\b(?! not)|willing to work [^.]{0,65}split shifts?)',flat):
            add(7,page,'涉及分段班，同一天可能多一次往返，按实际班表复核。')
        if re.search(r'(?:shared (?:common area )?kitchen|access to (?:a )?kitchen|kitchen facilities:\s*yes)',flat):
            if not re.search(r'\b(?:no|without|not have) (?:access to )?(?:a )?(?:shared )?(?:common area )?kitchen|kitchen (?:is )?(?:unavailable|not available|closed)',flat):
                add(6,page,'材料提及可用厨房，须核设备、开放时间和多人共用安排。')
        if re.search(r'(?<!no )(?<!without )\bcoin[ -]operated (?:washers?|laundry|dryers?)',flat):
            add(8,page,'有投币洗衣或烘干设施，自付金额另核。')
        if re.search(r'\b(?:meals (?:are )?not included|no meals (?:are )?provided|meal plan: not available)\b', flat):
            meals.append(page)
        elif re.search(r'(?<!not )(?<!no )\b(?:meals (?:are )?included (?:in rent|with housing)|'
                       r'meals and housing (?:are )?free|free meals (?:and housing|provided)|'
                       r'meals (?:are )?provided (?:at no cost|free))\b',flat):
            included.append(page)
            if re.search(r'meals (?:are )?included (?:in rent|with housing)',flat):
                add(8,page,'住宿条款写有包餐，确认入住前、退宿后及缺餐时的自付金额。')
            else:
                add(8,page,'文件提到免费餐食，核对适用条件、每天餐数及休息日安排。')

        if re.search(r'(?<!no )(?<!not )\bsecond jobs? (?:are |is )?(?:permitted|allowed)\b(?![?:])',flat):
            if re.search(r'\b(?:must not interfere|must be available for every shift|first job takes priority)',flat):
                add(11,page,'正文允许二工，但须优先满足主岗排班。班次不固定时先确认可用时段，并在开工前取得 Sponsor 批准。')
            else:
                add(11,page,'正文提到允许二工，须另核排班限制及 Sponsor 的事先批准。')
        if re.search(r'\b(?:second jobs? (?:are |is )?not (?:allowed|permitted)|no second jobs? allowed)\b(?![?:])',flat):
            add(11,page,'文件限制二工，先与雇主及 Sponsor 核实。')
    if any('涉及早、午、晚班' in row for row in lines.get(5,[])):
        lines[5] = [row for row in lines[5] if '排班可能变动。' not in row]
    if included and meals:
        warn('meal_scope','材料同时有包餐与未包餐说明，先确认适用住宿、班次及日期再调整餐费。',included+meals)
    for p in meals:
        add(8,p,'材料提示无配餐计划或未包餐，确认员工餐与自付餐数。')
    _return_home(late_ends,routes,add)
    if shift_pages and (late_ends or routes or no_ride or unknown_distance or zero or fields.get('commute') == 0):
        warn('late_commute','时段涉及晚归，通勤报价或交通栏不能证明下班后有车。请确认最后离场时间与备用返程。',
             shift_pages+no_ride+unknown_distance+zero+list(routes))
    shuttle = _last_ride(late_ends,pages,add,warn)
    question = None
    if unknown_distance:
        question = ['距离栏的单位和具体起终点是什么？最晚班或恶劣天气后能怎样回宿舍，谁承担费用？',
                    'What units and endpoints does the commute distance refer to? How can I get home after the last shift or in bad weather, and who pays?']
    elif ferry:
        question = ['抵达当天应从哪个码头乘哪一班船？错过末班后在哪里过夜，次日如何领钥匙和报到？',
                    'Which dock and sailing should I use on my arrival date? If I miss the last ferry, where can I stay and how do I check in the next day?']
    elif late_ends:
        question = ['晚班含清场和交接后最晚几点离开？夜间返程有员工车、结伴或备用接送吗，谁承担费用？',
                    'When do late shifts actually finish after cleanup and handover? Is there a shuttle, buddy system or backup ride after closing, and who pays?']
    elif arrival:
        question = ['到岗接送要提前多久预约，有什么前置条件？若赶不上，谁承担临时住宿和后续交通？',
                    'How do I book arrival pickup, and what must I complete first? If I miss it, who covers lodging and onward travel?']
    elif shift_pages:
        question = ['最晚班实际几点离场？员工车是否覆盖周末，错过后如何返程，费用多少？',
                    'When do late shifts actually finish? Does the shuttle run on weekends, and what would a backup ride cost?']
    elif dispatch:
        question = ['晚于报到时段抵达，如何领取钥匙，是否需要自费过夜？',
                    'If I arrive after check-in, how can I collect the key? Would I need to pay for an overnight stay?']
    elif no_ride:
        question = ['没有员工接送时，通常如何通勤，往返费用和用时是多少？',
                    'Without employer transport, what are the door-to-door commute options, times and round-trip costs?']
    return dict(lines=lines, issues=issues, windows=windows, question=question, shuttle=shuttle)
