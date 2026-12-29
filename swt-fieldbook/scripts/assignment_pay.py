"""Compare separately quoted stations. Never infer tips, shift shares or a contractual assignment."""
from decimal import Decimal as D, ROUND_HALF_UP
import re

# Display only dictionary labels, never a name captured from an attachment.
STATIONS = {
    '宴会布场': r'banquet set[ -]?up(?: crew| attendant)?',
    '宴会服务': r'banquet server',
    '客房清洁': r'housekeeper|housekeeping|room attendant',
    '泳池或露台': r'(?:pool(?: deck)?|deck|towel|poolside) attendant',
    '餐厅服务': r'server|waiter|waitress|wait staff',
    '收台': r'busser|bus person',
    '传菜': r'food runner',
    '咖啡': r'barista',
    '酒吧': r'bartender|barback',
    '收银': r'cashier',
    '零售': r'retail(?: associate| clerk)?|sales associate',
    '前台': r'front desk(?: agent)?|receptionist',
    '厨房': r'(?:line |prep |lead )?cook|kitchen (?:attendant|staff)|dishwasher',
    '接待': r'host(?:ess)?',
    '行李': r'porter|bellman|bellstaff|bellhop',
    '游乐设施': r'ride (?:attendant|operator)',
    '救生': r'life ?guard',
    '票务': r'ticket (?:agent|seller|taker)|admissions',
    '导览': r'(?:tour |adventure )?guide',
    '租赁': r'rental (?:attendant|agent|clerk)',
    '洗衣': r'laundry attendant',
}
LABEL = r'(?P<job>\b(?:'+'|'.join(STATIONS.values())+r')s?\b)'
FEE = r'(?:\$|usd\s*)\s*(?P<amount>\d{1,3}(?:\.\d{1,2})?)(?![\d.](?:\d)|\d)(?!\s*(?:/\s*|per |a |each )(?:week|day|room|month|shift|wk|event|night|piece|trip|game|tour|year))'
TIPS = r'(?P<tip>\s*(?:(?:\+|plus|with|and)\s*)?(?:no |without |non[ -]?)?(?:tips?|tipped|gratuities)\b)?'
HOUR = r'(?:\s*(?:an? |per |/\s*)(?:hr|hour)\b)?'
BEFORE = re.compile(LABEL+r"(?: pay| position|s')?(?: hourly)?(?: rate| wage| pay| earns?| makes?)?(?: is| of| at)?\s*[-:=–]?\s*"+FEE+HOUR+TIPS)
AFTER = re.compile(FEE+HOUR+TIPS+r'\s+(?:for|as) (?:an? |the )?'+LABEL)
CENT=D('.01')


def analyze(texts,fields,calendar=None):
    rows=[]
    for page,raw in enumerate(texts,1):
        body=' '.join(raw.lower().split())
        for rx in (BEFORE,AFTER):
            for match in rx.finditer(body):
                rate=D(match['amount'])
                if not D('1') <= rate <= D('150'):
                    continue
                prefix=body[max(0,match.start()-35):match.start()]
                suffix=body[match.end():match.end()+32]
                if re.search(r'(?:overtime|training|bonus|deposit|rent|per shift|up to|includes?)\s*[:=]?\s*$',prefix) or re.match(r'\s*(?:including|includes|inclusive|per (?:week|day|room)|/day|/wk|/shift|/room|/week)',suffix):
                    continue
                if (re.match(r'\s*(?:[-–—]|to)\s*\$?\d|\s*(?:are |is )?incl(?:uded|usive)\b',suffix)
                        or re.search(r'\$?\d+(?:\.\d+)?\s*(?:[-–—]|to)\s*$',prefix)
                        or re.match(r'\s*with\b',match['tip'] or '')):
                    continue
                job=next(k for k,v in STATIONS.items() if re.fullmatch('(?:'+v+')s?',match['job']))
                tip=match['tip'] or ''
                tipped=not bool(re.search(r'no |without |non',tip)) if tip else None
                row=dict(job=job,rate=float(rate),tipped=tipped,page=page)
                if not any(x['job']==job and x['rate']==row['rate'] and x['tipped']==tipped for x in rows):
                    rows.append(row)
    result=dict(rows=[],lines=[],summary='',hours=None,delta=None)
    if len(set(x['job'] for x in rows))<2:
        return result
    ordered=sorted(rows,key=lambda x:x['rate'])
    for x in ordered:
        tip={None:'小费待核',True:'另有小费',False:'无小费'}[x['tipped']]
        if x['tipped'] is None and fields.get('tips') is False:
            tip='表列无小费，另核工位例外'
        result['lines'].append(f"第 {x['page']} 页 · {x['job']} 每小时 ${x['rate']:.2f}，{tip}。")
    summary='材料列出多种岗位报价。先确认入职分配、轮换和各自的小费资格。固定时薪表只代表其中一种假设。'
    result.update(rows=ordered,summary=summary)
    # Each rate must be checked against its own tip eligibility, even when
    # the primary pay box quotes only the highest-paid station.
    comparisons=[]
    for window in (calendar or {}).get('periods',[]):
        if fields.get('year') and not int(window['start'][:4]) <= fields['year'] <= int(window['end'][:4]):
            continue
        start=fields.get('start') or fields.get('earliestStart')
        end=fields.get('end') or fields.get('latestEnd')
        if (start and window['end']<start) or (end and window['start']>end):
            continue
        for row in ordered:
            tipped=row['tipped'] if row['tipped'] is not None else fields.get('tips')
            minimum=window.get('minimum') if tipped is False or window.get('noCredit') else window.get('cashMinimum')
            if minimum and row['rate'] < minimum:
                short=(D(str(minimum))-D(str(row['rate']))).quantize(CENT)
                notice=f"{row['job']}报价低于 {window['start']} 至 {window['end']} 适用期的一般现金参考 ${minimum:.2f}，每小时差 ${short}。先核实小费资格、实际工种、适用工资及豁免。"
                if notice not in comparisons:
                    comparisons.append(notice)
    result['lines'].extend(comparisons)
    result['alerts']=comparisons
    if comparisons:
        result['summary']=summary+comparisons[0]
    ot=fields.get('overtimeRate')
    if ot:
        ratios=[(D(str(row['rate']))*D('1.5')).quantize(CENT,rounding=ROUND_HALF_UP) for row in ordered]
        if len(set(ratios))>1:
            result['lines'].append(f"加班栏 ${ot:.2f}。各工位单价单独乘 1.5 为 "+'、'.join(f"${v}" for v in ratios)+'，仅核对表内算式。不能用单个工位的倍数代替混岗正常工资率，小费抵扣、依法补差及奖金需另核。')
    h=fields.get('hours')
    if h and 0<h<=40 and ordered[0]['rate']!=ordered[-1]['rate'] and fields.get('tips')!='included':
        delta=(D(str(ordered[-1]['rate']))-D(str(ordered[0]['rate'])))*D(str(h))
        result.update(hours=h,delta=float(delta.quantize(CENT,rounding=ROUND_HALF_UP)))
        result['lines'].append(f"假设两岗都按 {h:g} 个普通有薪小时，最高和最低基础报价每周相差 ${result['delta']:.2f}。仅对照单价，不含补差、加班和小费。若同一雇主混排，须按实际工时合并核算加班。")
    return result


def basis(texts, fields):
    """Select a labelled scenario only if the pay box can be reconciled to a quoted station."""
    title=(fields.get('role') or '').lower()
    original=fields.get('rate')
    if not title or not original or fields.get('tips')=='included':
        return None
    rows=analyze(texts,fields)['rows']
    if not any(x['rate']==original for x in rows):
        return None
    stations={x['job'] for x in rows}
    hits={next(k for k,v in STATIONS.items() if re.fullmatch('(?:'+v+')s?',m['job']))
          for m in re.finditer(LABEL,title)}
    if '宴会布场' in hits and '餐厅服务' in hits and '宴会服务' in stations and '餐厅服务' not in stations:
        hits.add('宴会服务')
    choices=[x for x in rows if x['job'] in hits]
    if not choices or len(choices)!=len({x['job'] for x in choices}):
        return None
    chosen=min(choices,key=lambda x:x['rate'])
    reason='按标题匹配到的工位' if len(choices)==1 else '标题包含多个工位，按匹配工位中较低的基础报价'
    note=(f"单价栏原读数为 ${original:.2f}。{reason}试算，采用第 {chosen['page']} 页"
          f"{chosen['job']} ${chosen['rate']:.2f}/小时。工时分配和实际到手仍须书面核实。")
    return dict(chosen,original=original,reason=note)
