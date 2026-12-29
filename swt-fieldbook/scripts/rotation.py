"""Evaluate repeating paid workdays without restarting the rotation each Monday."""
from datetime import date, timedelta
import re

from brief import usd
import pay_calendar
import logistics
from season_path import cents, net

DAY = timedelta(days=1)
OFF = r'\b(\d{1,2})[ -]*(?:(?:days?|shifts?)\s*)?on\b[\s,/-]*(?:and\s+|then\s+)?(\d{1,2})[ -]*(?:(?:days?|shifts?)\s*)?off\b'
WORDS = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen'.split()
WRITTEN = re.compile(r'\b('+'|'.join(WORDS)+r')(?=[ -]+(?:paid |paid-)?(?:days?|shifts?|hours?|on|off)\b)')
SPLIT = r'\bsplit[ -]?(?:shifts?|days?)\b|\blayovers?\b|分段班|两头班'
SIGNAL = r'\b(?:rotating shifts?|overnight shifts?|unpaid breaks?|rotation schedule|alternating shifts?)\b|轮班|跨夜班'
HOURS = r'(?<![\d.$:-])(\d{1,2}(?:\.\d{1,2})?)[ -]?(?:hrs?|hours?|h)\b'
CLOCK = r'(?:[01]?\d|2[0-3]):[0-5]\d'
AMPM = r'(?<![\d:])(?:1[0-2]|0?[1-9])(?::[0-5]\d)?\s*[ap]\.?m\b\.?'
INTERVAL = r'(?<![\d:])('+CLOCK+r')\s*(?:-|to|until)\s*('+CLOCK+r')(?![\d:]|\s*[ap]\.?m\b)'
BREAK = r'(?:unpaid\s+(\d{1,3})[ -]*min(?:utes?)?\s+break|(\d{1,3})[ -]*min(?:utes?)?\s+unpaid (?:meal |lunch )?break)'


# Paid duration is distinct from elapsed time. Never convert public opening or
# travel windows into staff shifts or subtract an already excluded break.
PUBLIC = (r'\b(?:(?:train|rail|bus|ferry|shuttle|flight|boat|transfer|transportation|'
          r'store|restaurant|front desk|park|pool|office|kitchen|visiting|guest|dining|service|business|'
          r'breakfast|lunch|dinner|meal)\s+(?:schedule|timetable|hours?|open|runs?|service|departs?)|'
          r'(?:opening|operating|business|hours of operation|hours of service)|'
          r'open(?:s| daily)?\s+(?:from|at|(?=\d))|public hours)\b')
PAID = (r'(?<![\d.$:-])(\d{1,2}(?:\.\d{1,2})?)[ -]+paid[ -]+(?:hours?|hrs?)\b'
        r'|'+HOURS+r'\s+paid\b(?!\s+(?:break|lunch|meal|training))'
        r'|\bpaid\s+(?:for\s+)?'+HOURS+
        r'|\bpaid (?:hours?|hrs?)\s*[:=]\s*(\d{1,2}(?:\.\d{1,2})?)\b')


def _choice(span):
    """A range for testing sensitivity only, not a prediction of paid hours."""
    return {'span':span, 'paid':sorted(set((min(span,8),min(span,10),span)))}


def _read(page, match):
    on,off = map(int,match.groups())
    if not (1 <= on <= 28 and 1 <= off <= 28):
        return
    tail = page[match.end():match.end()+295]
    tail = re.split(r'(?:typical schedule|average hours|additional hours|position description|earliest start|housing):?',tail)[0]
    tail = re.sub(AMPM,lambda x:logistics._hm(logistics._clock(x[0])),tail)
    tail = re.split(PUBLIC,tail,maxsplit=1)[0]
    if re.search(r'\b(?:bus|shuttle|flight|arrival|departure|timetable|open to|guests? may|open from)\b',tail):
        return
    # A range, optional shift, or competing schedule needs the printed rota.
    if re.search(r'\d\s*(?:-|to|or)\s*\d|\b(?:may|up to|optional|sometimes|alternatively)\b',
                 re.sub(INTERVAL,'',tail)):
        return
    slots = re.findall(INTERVAL,tail)
    # Both numbers could be AM/PM readings. Do not infer a 21-hour night duty.
    if any(0<_clock(a)<=720 and _clock(b)<=_clock(a) for a,b in slots):
        return
    pause = re.search(BREAK,tail)
    split = re.search(SPLIT,tail)
    if len(re.findall(BREAK,tail))>1 or re.search(r'\b(?:unpaid|meal break|lunch break)\b',re.sub(BREAK,'',tail)):
        return
    explicit=list(re.finditer(PAID,tail))
    if not explicit and re.search(r'\bpaid hours?\b|\d+\s*h(?:ours?)?\s+of pay\b',tail):
        return
    if len(explicit)>1 or re.search(r'\b(?:not paid|weekly|per week|paid break|paid lunch)\b',tail):
        return
    paid=float(next(v for v in explicit[0].groups() if v)) if explicit else None
    remainder=re.sub(PAID,'',tail)
    lengths=[float(n) for n in re.findall(HOURS,remainder)]
    if re.search(r'\b(?:lunch|dinner|breakfast|meal|break)\b',re.sub(BREAK,'',remainder)) and paid is None:
        return
    if slots:
        if paid is not None:
            if len(slots)!=1 or not paid:
                return
            a,b=map(_clock,slots[0])
            span=(b-a)%1440
            if (paid*60>span or (pause and abs(paid*60+int(pause[1] or pause[2])-span)>.001)
                    or any(n!=paid and abs(n*60-span)>.001 for n in lengths)):
                return
            plan=dict(start=slots[0][0],end=slots[0][1],unpaid=span/60-paid)
            return [plan]*on+[0]*off
        if lengths:
            return
        if len(slots) == 1 and not split:
            plan = dict(start=slots[0][0],end=slots[0][1])
            if pause:
                plan['unpaid'] = round(int(pause[1] or pause[2])/60,6)
            elif 'break' in tail:
                return
        elif split and len(slots)==2 and 'break' not in tail:
            plan = dict(segments=[list(t) for t in slots])
        else:
            return
        return [plan]*on+[0]*off
    if paid is not None:
        if len(lengths)>1 or (lengths and lengths[0]<paid):
            return
        span=lengths[0] if lengths else paid
        if pause and lengths and abs((span-paid)*60-int(pause[1] or pause[2]))>.001:
            return
        return [dict(span=span,paid=[paid])]*on+[0]*off
    if pause:
        lengths=re.findall(HOURS,tail)
        if len(lengths)!=1 or split or not re.search(r'includ(?:es?|ing)\b',tail[:pause.start()]):
            return
        span=float(lengths[0])
        paid=span-int(pause[1] or pause[2])/60
        if paid<=0 or round(paid,6)!=round(paid,2):
            return
        return [dict(span=span,paid=[round(paid,2)])]*on+[0]*off
    if re.search(r'\b(?:am|pm)\b|per (?:week|pay)|\bunpaid\b|\bbreak\b|/week|\bno split\b',tail):
        return
    hours=list(re.finditer(HOURS,tail))
    if not hours:
        head=re.search(HOURS+r'\s+shifts?[ :,().-]*$',page[max(0,match.start()-48):match.start()])
        if not head or split or re.search(r'\d\s*(?:-|to|or)\s*\d|up to',page[max(0,match.start()-48):match.start()]):
            return
        if re.search(PUBLIC,page[max(0,match.start()-48):match.start()]):
            return
        hours=[head]
    if len(hours)!=on and len(hours)!=1:
        return
    days=[float(h[1]) for h in hours]
    if split:
        if len(days)==1:
            days=[_choice(days[0])]
        else:
            if len(re.findall(SPLIT,tail))!=1:
                return
            # Distinguish "day 3: split shift of 16 hours" from "16 hour day, split shift".
            before=[i for i,h in enumerate(hours) if h.end()<=split.start()]
            after=[i for i,h in enumerate(hours) if h.start()>=split.end()]
            if after and re.fullmatch(r'[\s,:()-]*(?:(?:of|for|lasting|is|about|totaling)\s+)?',
                                      tail[split.end():hours[after[0]].start()]):
                i=after[0]
            elif before and re.fullmatch(r'\s*(?:day|shift|long)?[\s,():-]*',
                                         tail[hours[before[-1]].end():split.start()]):
                i=before[-1]
            else:
                return
            days[i]=_choice(days[i])
    return (days*on if len(days)==1 else days)+[0]*off


def _hour(n):
    if type(n) not in (float,int) or not 0<=n<=24 or round(n,2)!=n:
        raise ValueError('每个工作日需给出 0 至 24 小时，最多两位小数。')
    return n


def _clock(t):
    if not isinstance(t,str) or not re.fullmatch(CLOCK,t):
        raise ValueError('请用 24 小时制 HH:MM 记录时段。')
    h,m=map(int,t.split(':'))
    return 60*h+m


def _shift(item):
    """Return paired scenario values, plus the shift span and optional clock bounds."""
    if not isinstance(item,dict):
        h=_hour(item)
        return [h],h,None
    if set(item)=={'span','paid'}:
        span=_hour(item['span'])
        paid=item['paid']
        if (not isinstance(paid,list) or not 1<=len(paid)<=5 or not span
                or any(_hour(v)>span for v in paid) or paid!=sorted(set(paid))):
            raise ValueError('分段班需给 1 至 5 个递增的带薪时长，均不可超过跨度。')
        return paid,span,None
    if set(item)=={'segments'}:
        intervals=item['segments']
        unpaid=0
    elif set(item) in ({'start','end'},{'start','end','unpaid'}):
        intervals=[[item['start'],item['end']]]
        unpaid=item.get('unpaid',0)
        if type(unpaid) not in (float,int) or not 0<=unpaid<=24:
            raise ValueError('非带薪时间须为 0 至 24 小时。')
    else:
        raise ValueError('请核对轮班每天的字段。')
    if not isinstance(intervals,list) or not 1<=len(intervals)<=8:
        raise ValueError('一个工作日仅接受 1 至 8 个时段。')
    first=last=None
    total=0
    for pair in intervals:
        if not isinstance(pair,list) or len(pair)!=2:
            raise ValueError('时段要成对填写。')
        a,b=map(_clock,pair)
        if first is None:
            first=a
        if a<first:
            a+=1440
        if b<=a%1440:
            b+=1440
        if a>=1440:
            b+=1440
        if (last is not None and a<last) or b-first>1440 or b-a>=1440:
            raise ValueError('时段重叠、起止相同或超出一天，未累计。')
        total+=b-a
        last=b
    if unpaid*60>=total:
        raise ValueError('非带薪休息过长。')
    return [round(total/60-unpaid,6)],round((last-first)/60,6),(first,last)


def _schedule(plan):
    if not isinstance(plan,dict) or set(plan)-{'days','offset','weekStart'}:
        raise ValueError('请核对 rotation 字段。')
    days=plan.get('days')
    if not isinstance(days,list) or not 1<=len(days)<=56:
        raise ValueError('请给出 1 至 56 个连续日，休息填 0。')
    offset=plan.get('offset',0)
    weekday=plan.get('weekStart')
    if type(offset)!=int or not 0<=offset<len(days) or ('weekStart' in plan and
            (type(weekday)!=int or not 0<=weekday<=6)):
        raise ValueError('请核对轮班首日和工作周起点。')
    parts=[_shift(d) for d in days]
    for (_,_,prev),(_,_,curr) in zip(parts,parts[1:]+parts[:1]):
        if prev and curr and prev[1]>curr[0]+1440:
            raise ValueError('相邻班次跨午夜重叠，需核对次日打卡。')
    count=max(len(a) for a,_,_ in parts)
    if any(len(a) not in (1,count) for a,_,_ in parts) or not any(x[0][-1] for x in parts):
        raise ValueError('各分段班请提供相同档数或单一值，至少一个工作日。')
    cycles=[[a[0] if len(a)==1 else a[i] for a,_,_ in parts] for i in range(count)]
    return cycles,offset,weekday,parts


def _run(cycle,offset,weekday,start,path,model):
    days=path['weeks']*7
    paid=[cycle[(offset+i)%len(cycle)] for i in range(days)]
    lead=(start.weekday()-weekday)%7 if weekday is not None else 0
    anchor=start-lead*DAY
    series=[0]*lead+paid
    series.extend([0]*(-len(series)%7))
    rows=[]
    for i in range(0,len(series),7):
        week=(anchor+i*DAY).isoformat()
        hours=series[i:i+7]
        p=pay_calendar.week(model,week,hours)
        amount=cents(p['gross'])
        rows.append(dict(start=week,paid=hours,after=net(amount,path['pct'])/100,
                        blended=bool(p['otHours'] and len({d['rate'] for d in p['days'] if d['hours']})>1),
                        **{key:p[key] for key in ('hours','gross','dailyOT','weeklyOT','doubleOT',
                                                'otHours','premium','topUp','covered')}))
    out=dict(cycle=cycle,weekly=rows,covered=all(r['covered'] for r in rows),
             shifts=sum(h>0 for h in paid),remaining=None)
    for k in ('gross','after','premium','topUp'):
        out[k]=sum(cents(row[k]) for row in rows)/100
    for k in ('hours','dailyOT','weeklyOT','doubleOT','otHours'):
        out[k]=round(sum(row[k] for row in rows),6)
    if path.get('cases') and path['cases'][0]['remaining'] is not None:
        # Same exact costs as season_path, including an unrecoverable share only once.
        row=path['cases'][0]
        spent=cents(row['after'])-cents(row['remaining'])
        out['remaining']=(cents(out['after'])-spent)/100
    return out


def analyze(texts,fields,context,report):
    """Supplement, never replace the dated fixed-week cases or personal budget."""
    if isinstance(texts,str):
        texts=texts.split('\f')
    lines,alerts=[],[]
    result=dict(lines=lines,alerts=alerts,summary='',cases=[],pages=[])
    candidates=[]
    split=False
    for no,src in enumerate(texts,1):
        page=' '.join(src.lower().replace('–','-').replace('—','-').split())
        page=WRITTEN.sub(lambda m:str(WORDS.index(m[1])),page)
        matched=list(re.finditer(OFF,page))
        divided=bool(re.search(SPLIT,page) and not re.search(r'\bno split[ -]shifts?\b',page))
        if matched or divided or re.search(SIGNAL,page):
            result['pages'].append(no)
        split=split or divided
        for match in matched:
            if len(candidates)>1:
                break
            days=_read(page,match)
            if days not in candidates:
                candidates.append(days)
    manual='rotation' in context
    if not manual and not result['pages']:
        return result
    result['source']='review' if manual else 'attachment'
    label='助手补充' if manual else '原件第 '+'、'.join(map(str,result['pages']))+' 页线索'
    result['links']=[dict(title='29 CFR 778.105 · 固定工作周的起点',
                          url='https://www.law.cornell.edu/cfr/text/29/778.105')]
    if split or manual:
        result['links'].append(dict(title='29 CFR 785.16 · 离岗休息与可自由利用的时间',
                                    url='https://www.law.cornell.edu/cfr/text/29/785.16'))
    if split:
        alerts.append('分段班先核查清场交接、能否自由离岗、何时须返岗和打卡时间。跨度不能直接当作带薪时间。')
    def stop(reason):
        alerts.append(reason)
        result['summary']='轮班待核 · '+reason
        lines.append(label+'。'+''.join(alerts))
        return result
    if not manual and (len(candidates)!=1 or not candidates[0]):
        return stop('缺少唯一可用的轮班顺序或逐班时长。请核对整轮打卡、未付休息和工资周起点。')
    try:
        spec=context['rotation'] if manual else {'days':candidates[0]}
        cycles,offset,weekday,parts=_schedule(spec)
    except ValueError as error:
        if manual:
            raise
        return stop(str(error))
    result.update(cycles=cycles,offset=offset,weekStart=weekday,
                  spans=[span for _,span,_ in parts])
    if not manual and not any(bounds for _,_,bounds in parts):
        alerts.append('列明的班长暂按带薪时长演示，分段班另测。以实际打卡与用餐扣时为准。')
    if not manual and len(cycles)>1:
        alerts.append('未给分段班实际带薪时数。只用 8、10 小时和全跨度测敏感性，超过跨度的档位取跨度并去重。')
    if any(span!=a[0] and len(a)==1 and not bounds for a,span,bounds in parts):
        alerts.append('只累计列明的带薪时间，非带薪时段未另重复扣除。')
    if any(bounds and bounds[1]>1440 for _,_,bounds in parts):
        alerts.append('跨午夜班暂归开始日。取得雇主工作日分界后按实际边界拆分，跨工资周和调薪日尤其要复核。')
    if any(bounds for _,_,bounds in parts):
        alerts.append('优先采用明确的带薪时数。仅列时段时扣除明确的非带薪休息，未计时段间隙。核实待命、准备收尾和相邻班次。')
    if fields.get('overtimeAvailable') is False:
        alerts.append('原件称无加班机会。超时只作对照，先核适用规则和实际排班。')
    if report.get('countryWindow',{}).get('block'):
        return stop('日期不兼容，已暂停轮班工资。')
    path=report.get('seasonPath') or {}
    model=report.get('payCalendar') or {}
    if not model.get('rate') or fields.get('tips')=='included' or report.get('data',{}).get('tips')=='included':
        return stop('需要单列现金时薪。')
    if path.get('trainingWeeks'):
        return stop('培训与常规岗须分开核实，暂未将常规轮班套入培训周。')
    if not path.get('start') or not path.get('weeks') or 'pct' not in path:
        return stop('先核对可用日期、周工时及单价，未组出有效的整周示例。')
    start=date.fromisoformat(path['start'])
    cases=[_run(cycle,offset,weekday,start,path,model) for cycle in cycles]
    result.update(cases=cases,start=path['start'],end=path['end'],weeks=path['weeks'])
    if any(w['blended'] for c in cases for w in c['weekly']):
        alerts.append('跨工资标准调整周按各日有效工资和当周工时加权试算加班基数。')
    if not all(c['covered'] for c in cases):
        alerts.append('部分日期缺工资依据，只按报价和周超 40 小时假设演算，日加班或补差可能低估。')
    if any(c['doubleOT'] for c in cases):
        alerts.append('日加班总时数已含双倍部分，双倍增额已计入，不再相加。')
    if fields.get('guaranteed') and any(sum(w['paid'])<fields['guaranteed']
            for c in cases for w in c['weekly']
            if w['start']>=path['start'] and (date.fromisoformat(w['start'])+6*DAY).isoformat()<=path['end']):
        alerts.append('轮班示例中有完整工作周低于文件的保障工时，先核实保障按单周还是全季平均计算。')
    if any(c['topUp'] for c in cases):
        alerts.append('零小费下含假设最低工资补差，需核实适用标准和逐班结算。')
    if report.get('contractCheck',{}).get('friSunPages'):
        alerts.append('此轮班未校正周五至周日必排限制，须另对照实际日历。')
    week='周'+'一二三四五六日'[weekday] if weekday is not None else '示例首日'
    lines.append(f"{label} · {path['start']} 至 {path['end']}，{path['weeks']} 周，"
                 f"{len(parts)} 天一轮，从第 {offset+1} 天开始，假设工作周从{week}起算，首尾周外工时按零。"
                 f"仅按同一雇主同一基础报价、一般未豁免规则，先算日超时，再看其余周超时。"
                 f"逐周模拟预扣 {path['pct']:g}%，无小费、服务费或奖金，勿与固定工时档相加。")
    lines.extend(alerts)
    for c in cases:
        text=' / '.join(f'{n:g}' for n in c['cycle'])
        msg=(f"每轮带薪 {text} 小时 · 共 {c['hours']:g} 小时，日加班 {c['dailyOT']:g}、"
             f"另计周加班 {c['weeklyOT']:g} 小时，税前 {usd(c['gross'])}，模拟预扣后 {usd(c['after'])}")
        if c['remaining'] is not None:
            msg+=f"，扣固定档同口径已列成本后可覆盖其他费用 {usd(c['remaining'])}"
        lines.append(msg+'。')
    diff=cents(cases[-1]['gross'])-cents(cases[0]['gross'])
    comparison=(f"不同带薪档税前相差 {usd(diff/100)}" if diff
                else f"带薪假设下税前 {usd(cases[0]['gross'])}")
    result['summary']=f"另按 {len(parts)} 天轮班模拟 {path['weeks']} 周，{comparison}，详见第 9 项。"
    return result
