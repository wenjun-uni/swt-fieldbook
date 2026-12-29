"""One data model for the summary, report body and independent audit."""
from decimal import Decimal as D, ROUND_HALF_UP
import brief
import rotation
import pay_components
import employer_evidence
import assignment_pay

def amount(x):
    return int((D(str(x))*100).quantize(D(1),rounding=ROUND_HALF_UP))


def summarize(rows):
    changed=[row for row in rows if row.get('differences')]
    peers=sum(r.get('kind')=='peer' for r in rows)
    return dict(total=len(rows),different=len(changed),peer=peers,
                fields=sorted({k for row in changed for k in row['differences']}))


def audit(report):
    cross=summarize(report['sourceCompare']['rows'])
    if cross!=report['quality']['comparison']:
        raise ValueError('首页和正文对照不一致。')
    for item in report['quality']['highlights']:
        if item['text'] not in report['sections'][item['section']-1]['lines']:
            raise ValueError('摘要缺少对应正文。')
    path=report['seasonPath']
    cases=report['rotation']['cases']
    if report['countryWindow']['block'] and (cases or path.get('cases')):
        raise ValueError('日期受限时不能合计轮班收入。')
    for c in cases:
        if any(amount(c[k])!=sum(amount(w[k]) for w in c['weekly']) for k in ('gross','after','premium','topUp')):
            raise ValueError('轮班周表与合计不一致。')
        if abs(sum(sum(w['paid']) for w in c['weekly'])-c['hours'])>.001:
            raise ValueError('轮班时数未对平。')
        if c['remaining'] is not None:
            fixed=path['cases'][0]
            if amount(c['after'])-amount(c['remaining'])!=amount(fixed['after'])-amount(fixed['remaining']):
                raise ValueError('两种班表的已列费用口径不一致。')
    for c in path.get('cases',[]):
        if 'topUp' in c and amount(c['topUp'])!=sum(amount(w['topUp']) for w in c['weekly']):
            raise ValueError('逐周补差未对平。')
        cap=c.get('atRefundCap')
        pending=c.get('pendingRefund')
        if cap is not None and pending is not None and amount(cap)<amount(pending):
            raise ValueError('退款情景余额未对平。')
    return f"首页复核 · {cross['total']} 条结构化记录，{cross['different']} 条同岗或官网条件有差异，{cross['peer']} 条异岗另比。轮班表 {len(cases)} 档，核对逐周工资与成本。"


def integrate(report,raw,ctx,text):
    pages=text.split('\f')
    f=raw['fields']
    sections=[None]+report['sections']
    comp=summarize(report['sourceCompare']['rows'])
    report['quality']=dict(comparison=comp,highlights=[],warnings=[])
    history=report['employerEvidence']=employer_evidence.analyze(pages,f,ctx,report)
    shifts=report['rotation']=rotation.analyze(pages,f,ctx,report)
    pay=report['payComponents']=pay_components.analyze(pages,f,ctx,report)
    stations=report['assignments']=assignment_pay.analyze(pages,f,report['payCalendar'])
    def highlight(n,message):
        if not message:
            return
        if message not in sections[n]['lines']:
            sections[n]['lines'].insert(0,message)
        row=dict(text=message,section=n)
        if row not in report['quality']['highlights']:
            report['quality']['highlights'].append(row)
    for n,part in [(3,history),(9,pay),(9,shifts),(4,stations)]:
        sections[n]['lines'][:0]=part['lines']
        for link in part.get('links',[]):
            if not any(v['url']==link['url'] for v in sections[n]['links']):
                brief.link(sections[n],link['title'],link['url'])
    highlight(5,report['countryWindow'].get('dateGap'))
    for c in report['seasonPath'].get('cases',[]):
        if c.get('topUp') and c['label']=='参考排班':
            highlight(9, f"参考排班按每周 {c['hours']:g} 小时计算。税前 {brief.usd(c['gross'])} 已含按工资标准模拟的补差 {brief.usd(c['topUp'])}，不另加。适用标准及支付安排待书面确认。")
    if raw.get('assignmentBasis'):
        stations['basis']=raw['assignmentBasis']
        stations['summary']=stations['basis']['reason']+next(iter(stations.get('alerts',[])),'')
        sections[2]['lines'].insert(0,stations['basis']['reason'])
    highlight(4,stations['summary'])
    if stations['rows']:
        sections[9]['lines'].insert(0,'另有不同工位的工资报价，详见第 4 项。分配前不能用单价表预测实际收入。')
    highlight(9,shifts['summary'])
    if shifts['cases']:
        sections[1]['lines'].insert(1,'第 9 项另按轮班逐日演算。下文固定周工时只用来比较，不能与轮班表相加。')
    if pay.get('comparisons'):
        for x in pay['alerts']:
            if '官网' in x:
                highlight(9,x)
    elif history.get('alerts'):
        highlight(3,history['alerts'][0])
    if not pay.get('comparisons') and pay['summary']:
        highlight(9,pay['summary'])
    # Same amount printed twice or repeated in terms does not create another expense.
    costs=[(x['key'],amount(x['value'])) for x in report['review']['terms']
           if x['key'] in ('gear','deposit','rent','uniform') and x.get('value') is not None]
    repeated=sorted({k for k,v in costs if costs.count((k,v))>1})
    badges={'gear':'装备','deposit':'押金','rent':'租金','uniform':'制服'}
    if repeated:
        msg='多处列有相同金额的'+'、'.join(badges[k] for k in repeated)+'。核对是否同一笔、不同房源或另一期，未按出现次数累加。'
        report['quality']['warnings'].append(msg)
        sections[15]['lines'].append(msg)
    if any(i['code']=='review_rate' for i in raw['issues']):
        sections[2]['lines'].insert(0,'人工复核更正了单价。下方试算只使用更正值，请核原件页码和适用工位。')
    for item in reversed(report['quality']['highlights']):
        if item['text'] not in sections[1]['lines']:
            sections[1]['lines'].insert(1,item['text'])
    for n in range(1,16):
        sections[n]['lines']=list(dict.fromkeys(sections[n]['lines']))
