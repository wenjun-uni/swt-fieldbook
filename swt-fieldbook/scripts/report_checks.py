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
    _verify_tables(report)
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
    _cross_check(report,raw,highlight)
    for item in reversed(report['quality']['highlights']):
        if item['text'] not in sections[1]['lines']:
            sections[1]['lines'].insert(1,item['text'])
    for n in range(1,16):
        sections[n]['lines']=list(dict.fromkeys(sections[n]['lines']))


def _rent_rows(report, facts):
    """Only schedule payments if the sum and dated ledger support that amount."""
    rows=[]
    dates=report.get('season',{}).get('flows',[])
    for i,opt in enumerate(report['lease'].get('options',[]),1):
        bills=opt['payments']
        summed=sum(amount(b['amount']) for b in bills)
        total=opt['total']
        complete=opt['complete'] and total is not None and summed==amount(total)
        expected=facts.get('paymentCount') if len(report['lease']['options'])==1 else None
        if expected and expected!=len(bills):
            complete=False
        before=None
        # The schedule may include a hypothetical payday. Only report this
        # specific reserve for a known, matching first paycheck.
        matched=[x for x in dates if x['option']==i and x['firstDate']
                 and x['firstDate']==facts.get('firstPayDate')]
        if complete and len(matched)==1:
            flow=matched[0]
            before=sum(amount(x['total']) for x in flow['payments'] if x['date']<=flow['firstDate'])/100
        rows.append(dict(option=i,count=len(bills),sum=summed/100,total=total,
                         complete=complete,beforeFirst=before))
    return rows


def _pay_rows(report):
    path=report['seasonPath']
    rent=path.get('rent')
    return [dict(hours=c['hours'],weeks=path['weeks'],gross=c['gross'],label=c['label'],
                 weekly=c['weekly'][0]['gross'] if len({amount(w['gross']) for w in c['weekly']})==1 else None,
                 premium=sum(amount(w['premium']) for w in c['weekly'])/100,
                 afterRent=None if rent is None else (amount(c['gross'])-amount(rent))/100)
            for c in path['cases']]


def _rent_band(report,facts,cases):
    """Published weekly room range. Never combine it with fixed rent or payroll alternatives."""
    low,high=facts.get('rentLow'),facts.get('rentHigh')
    data=report['data']
    if (low is None or high is None or not 0<=low<high or
            report['lease'].get('suppressWeekly') or not cases):
        return
    minimum=data.get('minRentWeeks') or 0
    weeks=max(minimum,cases[0]['weeks'])
    costs=[amount(x)*weeks for x in (low,high)]
    return dict(billed=weeks,rent=[x/100 for x in costs],minimum=minimum,
                minimumRent=[amount(x)*minimum/100 for x in (low,high)] if minimum else [],
                balances=[[(amount(c['gross'])-x)/100 for x in reversed(costs)] for c in cases])


def _early_cash(report, raw):
    """Keep the season average and an after-training schedule as mutually exclusive scenarios."""
    facts = raw.get('contractFacts', {})
    f = raw['fields']
    data = report['data']
    cash = {}
    rents = [facts.get('rentLow'), facts.get('rentHigh')]
    if report['lease'].get('suppressWeekly') or None in rents:
        rents = []
    if rents and facts.get('depositOnArrival') and all(facts.get(k) is not None for k in ('depositLow','depositHigh')):
        cash['ifRentAlsoDue'] = [(amount(r)+amount(facts[k]))/100
                                 for r,k in zip(rents,('depositLow','depositHigh'))]
    train = facts.get('trainingWeeks')
    hrs = [facts.get('trainingHoursLow'),facts.get('trainingHoursHigh')]
    base = data.get('rate')
    rate = f.get('trainingRate') or report.get('narrative',{}).get('trainingRate') or base
    if (not base or not train or None in hrs or not 0 <= hrs[0] <= hrs[1] <= 40
            or data.get('tips')=='included' or report.get('rotation',{}).get('cases')
            or data.get('trainingHours') is not None or data.get('trainingWeeks') not in (None,train)):
        return cash
    weekly = [amount(D(str(h))*D(str(rate))) for h in hrs]
    cash.update(trainingRate=rate, trainingWeekly=[v/100 for v in weekly],
                trainingTotal=[v*train/100 for v in weekly])
    if rents:
        cash['trainingAfterWeeklyRent']=[(w-amount(r))/100 for w,r in zip(weekly,reversed(rents))]
    weeks = report.get('seasonPath',{}).get('weeks')
    target = data.get('hours')
    if weeks and weeks>train and target and target<=40:
        remain=weeks-train
        cash['weeks']=weeks
        cash['postTrainingHoursToAverage']=[round((target*weeks-h*train)/remain,2) for h in reversed(hrs)]
        wage=amount(D(str(base))*D(str(target)))
        cash['ifRegularHoursAfterTraining']=[(v*train+wage*remain)/100 for v in weekly]
    return cash


def _explain_early_cash(report,raw,sections,highlight):
    case = _early_cash(report,raw)
    report['crossCheck']['earlyCash']=case
    def span(k):
        return '–'.join(map(brief.usd,case[k]))
    if 'ifRentAlsoDue' in case:
        sections[6]['lines'].append('对适用该押金区间的房源，若首周租金与押金同交，住房需先备 '+span('ifRentAlsoDue')+'。实际交租日与首薪日另核。')
    if 'trainingWeekly' not in case:
        return
    n=raw['contractFacts']['trainingWeeks']
    text=f"按培训时薪 {brief.usd(case['trainingRate'])} 试算（未单列时假设同薪），培训 {n} 周，每周税前 "+span('trainingWeekly')+'，合计 '+span('trainingTotal')+'。'
    if 'trainingAfterWeeklyRent' in case:
        text+='培训周仅扣当周租金后 '+span('trainingAfterWeeklyRent')+'。'
    highlight(9,text+'这不是首次实际到账金额。')
    if 'weeks' in case:
        h=report['data']['hours']
        a,b=case['postTrainingHoursToAverage']
        sections[9]['lines'].insert(1,
            f"以 {case['weeks']} 周为例。若培训后每周 {h:g} 小时，整季税前 "+span('ifRegularHoursAfterTraining')+
            f"。若全季目标为周均 {h:g} 小时，培训后还需平均每周约 {a:g}–{b:g} 小时。两种假设分开看，不重复减培训工时。")


def _cross_check(report,raw,highlight):
    facts=raw.get('contractFacts') or {}
    rows=_rent_rows(report,facts)
    cases=_pay_rows(report)
    warnings=[]
    report['crossCheck']=dict(cases=cases,rents=rows,facts=facts,warnings=warnings)
    sections=[None]+report['sections']
    def warn(n,line):
        warnings.append(line)
        report['quality']['warnings'].append(line)
        highlight(n,line)
    _explain_early_cash(report,raw,sections,highlight)
    band=report['crossCheck']['rentBand']=_rent_band(report,facts,cases)
    if band:
        def span(pair):
            return '–'.join(brief.usd(v) for v in pair)
        if band['minimum']:
            sections[6]['lines'].append(f"最低计租 {band['minimum']} 周，租金 {span(band['minimumRent'])}。实住更久时按相应周数另算。")
        label=f"第 9 项的 {cases[0]['weeks']} 周示例若按房源价格区间计租 {band['billed']} 周，租金共 {span(band['rent'])}。"
        highlight(6,label+'表列周费或个人输入另作单价演示，不叠加。')
        balances='，'.join(f"{c['hours']:g} 小时档 {span(pair)}" for c,pair in zip(cases,band['balances']))
        sections[9]['lines'].insert(0,label+'税前仅扣租后，'+balances+'。未扣押金、餐费和其他支出。')
    for row in rows:
        i=row['option']
        count=row['count']
        total=row['total']
        if not row['complete']:
            # An undated deduction plan has a separate check of its count and
            # gross cost. Do not confuse missing dates with a missing payment.
            plans=[p for p in report['lease'].get('plans',[]) if p['option']==i]
            if plans and not count:
                if any(p.get('conflict') for p in plans):
                    warn(6,f'房源 {i} 分期金额、补贴或租金口径有冲突。先索取本人账单，暂不推算付款日。')
                continue
            if total is None and not count:
                continue
            line=f'房源 {i} 付款表待核。识别到 {count} 笔租金，共 {brief.usd(row["sum"])}，标注总额 {brief.usd(total)}。'
            if total is not None:
                gap=amount(total)-amount(row['sum'])
                line+=('相差 '+brief.usd(abs(gap)/100)+'，请核对漏列或重复款项。') if gap else '金额相符，笔数、日期或适用条件待确认。'
            warn(6,line+'本方案暂停估计付款日与垫资峰值。')
            continue
        line=f'房源 {i} 共 {count} 笔，租金合计 {brief.usd(total)}，与总租一致。押金另列。'
        if row['beforeFirst'] is not None:
            line+=f"到首薪日 {facts['firstPayDate']}（含当日），按先付后收，仅住房含押金需备 {brief.usd(row['beforeFirst'])}。"
            highlight(6,line)
        else:
            sections[6]['lines'].append(line)
    if facts.get('overtimeGuaranteed') is False:
        sections[9]['lines'].insert(0,'文件未保证加班。超时档仅在实际获排并适用相应计薪条款时成立。')
    if facts.get('housingRebate') and facts.get('rebateConditional'):
        sections[6]['lines'].append('满足约定后才可能收到'+brief.usd(facts['housingRebate'])+'住房返款。前期照付各期租金，基础档不先抵扣。')
    for c in cases:
        if not c['premium']:
            continue
        line=f"{c['label']} · 每周 {c['hours']:g} 小时，{c['weeks']} 周税前 {brief.usd(c['gross'])} 已含加班溢价 {brief.usd(c['premium'])}。"
        if c['afterRent'] is not None:
            line+='仅扣租金后 '+brief.usd(c['afterRent'])+'，尚未扣预扣、餐费及其他支出。'
        if not report['data'].get('applyWeeklyOT'):
            line+='这是按日期和假设计薪条件的对照。基础时薪表未含该溢价，二者不能相加。'
        sections[9]['lines'].insert(0,line)


def _verify_tables(report):
    """Recompute in cents, then verify the ledger and the rendered source tables."""
    summary=report['crossCheck']
    path=report['seasonPath']
    if summary['cases']!=_pay_rows(report) or summary['rents']!=_rent_rows(report,summary['facts']):
        raise ValueError('总览与分期、周薪表不一致。')
    if summary['rentBand']!=_rent_band(report,summary['facts'],summary['cases']):
        raise ValueError('租金范围与扣租余额不一致。')
    for c in path['cases']:
        weeks=c['weekly']
        if len(weeks)!=path['weeks'] or any(sum(amount(w[k]) for w in weeks)!=amount(c[k])
                                             for k in ('gross','after','topUp')):
            raise ValueError('工资周数或合计未对平。')
        for w in weeks:
            if (amount(w['base'])!=amount(D(str(w['rate']))*D(str(w['hours']))) or
                amount(w['gross'])!=sum(amount(w[k]) for k in ('base','premium','topUp')) or
                w['ot']+1e-6<max(0,w['hours']-40)):
                raise ValueError('基础工资、加班溢价与补差未对平。')
    payments=report['sections'][5]['rows']
    for i,opt in enumerate(report['lease'].get('options',[]),1):
        due={'arrival':'入住时','unknown':'日期待核',None:'日期待核'}
        rendered=[r[1:4] for r in payments if r[0]==f'方案 {i}' and r[2].startswith('租金记录 ')]
        expected=[[due.get(b['due'],b['due']),f'租金记录 {n}',brief.usd(b['amount'])]
                  for n,b in enumerate(opt['payments'],1)]
        if rendered!=expected:
            raise ValueError('租金付款表与合同识别结果不一致。')
    for flow in report.get('season',{}).get('flows',[]):
        opt=report['lease']['options'][flow['option']-1]
        if (not summary['rents'][flow['option']-1]['complete'] or
                sum(amount(p['rent']) for p in flow['payments'])!=amount(opt['total']) or
                any(amount(p['total'])!=amount(p['rent'])+amount(p['deposit']) for p in flow['payments'])):
            raise ValueError('付款日历与租约明细不一致。')
    chapter=report['sections'][8]
    fixed=report.get('season',{}).get('rows',[])
    if chapter['headers'][:2]==['演算周期','工时/周']:
        expected=[[str(r['weeks'])+' 周',brief.num(r['hours']),brief.usd(r['gross']),brief.usd(r['rent'])] for r in fixed]
        if [row[:4] for row in chapter['rows']]!=expected:
            raise ValueError('整季租金或工资与第 9 项表格不一致。')
    if report['data'].get('applyWeeklyOT'):
        # Differing floors, daily OT, training and shift arrangements are
        # separate scenarios, never equalized to the fixed-quote comparison.
        for c in path['cases']:
            if c['label']=='逐日班表' or path.get('trainingWeeks') or any(
                    w['topUp'] or w['hours']!=c['hours'] or abs(w['ot']-max(w['hours']-40,0))>1e-6
                    for w in c['weekly']):
                continue
            for row in fixed:
                if (row['hours']==c['hours'] and row['weeks']==path['weeks']
                    and amount(row['gross'])!=amount(c['gross'])):
                    raise ValueError('整季报价与逐周加班合计不一致。')
