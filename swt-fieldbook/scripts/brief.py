"""Presentation and provenance for one offer. Never look up a participant by name."""
from decimal import Decimal as D, ROUND_CEILING
import stress
import local_costs
import re

TITLES = '判断与条件|Offer 核对|雇主历史|职责与培训|工作城市与季节|住宿|交通|生活费|收入与现金流|回本与目标|第二份工作|语言与体验|风险压力测试|匹配与行动|证据与局限'.split('|')
NAMES = dict(stress.LABELS,applyWeeklyOT='按每周超 40 小时部分 1.5 倍演算',arrivalDate='入住日',seasonRent='整季租金',minimumAge='岗位最低年龄',seasonAverageMinimum='全季平均工时下限',overtimeRate='表列加班时薪',overtimeAvailable='有加班机会',employer='雇主',role='岗位',state='州',city='工作城市',year='招募年',tips='小费资格',
    rentTiming='扣租方式',english='英语要求',guaranteed='书面保障工时',previousHours='上年季节员工填报周均',
    trainingRate='培训时薪',uniform='制服费',airportLow='抵达交通低档',airportHigh='抵达交通高档',
    commute='表列通勤费用',commuteLow='通勤分钟下限',commuteHigh='通勤分钟上限',noticeDays='建议预备天数',
    start='开始',end='结束',earliestStart='最早开工',latestStart='最晚开工',earliestEnd='最早结束',latestEnd='最晚结束')


def label(k):
    return NAMES.get(k,k)


def num(n):
    if n is None:
        return '待核'
    return f'{n:g}' if type(n) in (int,float) else str(n)


def usd(n):
    return '待核' if n is None else ('−' if n<0 else '')+f'${abs(n):,.2f}'


def value(k,v):
    if v is None:
        return '待核'
    if k=='minimumAge':
        return str(v)+' 岁'
    if k in ('tips','rentTiming','overtimeAvailable','applyWeeklyOT'):
        return {True:'是',False:'否','included':'含小费未拆分','payroll':'工资代扣','weekly':'每周支付'}.get(v,'待核')
    if k in stress.HOURS or k in ('guaranteed','previousHours','seasonAverageMinimum'):
        return num(v)+' 小时'
    if k in ('noticeDays','firstPayDay','refundDay'):
        return num(v)+' 天'
    if k=='pct':
        return num(v)+'%'
    if k in ('weeks','minRentWeeks','trainingWeeks','payPeriod'):
        return num(v)+' 周'
    if k=='seasonRent' or k in stress.LABELS or k in ('trainingRate','airportLow','airportHigh','commute','uniform','overtimeRate'):
        return usd(v)
    return num(v)


def pages(seq):
    return '第 '+'、'.join(map(str,seq))+' 页' if seq else ''


def table(s,*cols):
    s['headers']=list(cols)
    return s['rows']


def link(s,title,url):
    if url and not any(x['url']==url and x['title']==title for x in s['links']):
        s['links'].append(dict(title=title,url=url))


def timeline(s,hist,f):
    rows=table(s,'夏季','场所与岗位','时薪','周工时 · 范围','表列周薪','上年栏','住宿说明')
    if not hist['groups']:
        s['lines'].append('匹配需要州、市、雇主和岗位。请用合同上的英文主体和门店确认，附近同名商家不可代用。')
    checks={x['url']:x['status'] for x in hist['checks']}
    for n,group in enumerate(hist['groups'],1):
        records=group['rows']
        s['lines'].append('候选 '+str(n)+' · '+records[-1]['employer']+' / '+records[-1]['role'])
        s['lines'].extend(group['notes'])
        if any(r.get('tips') for r in records):
            s['lines'].append('周薪栏可能含额外小费，不能据此倒推固定时薪。')
        for r in records:
            yr=str(r['year'])
            hours=num(r.get('hours'))
            if any(r.get(x)!=None for x in ('hoursLow','hoursHigh')):
                hours+=' · '+num(r.get('hoursLow'))+'–'+num(r.get('hoursHigh'))
            prev=(str(r['previousYear'])+' 年 '+num(r['previousHours'])+' h') if r.get('previousHours')!=None else '未列'
            quote=group.get('weekly',{}).get(r['id'])
            shown=usd(quote['amount'])+' · p.'+str(quote['page']) if quote else '未核到'
            rows.append([yr,r['employer']+' · '+r['role'],usd(r.get('rate')),hours,shown,prev,(usd(r['rent'])+' · ' if r.get('rent')!=None else '')+(r.get('rentBasis') or '待核')])
            for item in (r,r.get('alternate')):
                if not item:
                    continue
                status=checks.get(item['url'],'未实时复核')
                title=' · '.join([yr,r['source'],item.get('pages') or '查原文',r['checked'],status])
                link(s,title,item['url'])
                if item is not r:
                    rows.append([yr+' 异价',r['role'],usd(item['rate']),'另查原文','另查原文','未使用','另查原文'])
            if f.get('year')==r['year']:
                diff=[label(k)+' '+num(f[k])+' / '+num(r[k]) for k in ('hours','rent','rate')
                      if f.get(k)!=None and r.get(k)!=None and f[k]!=r[k]]
                if diff:
                    s['lines'].append('上传件与同年候选不同（本人文件 / 档案） · '+'，'.join(diff)+'。先核实版本和具体部门。')
        for basis in dict.fromkeys(r.get('yearBasis') for r in records):
            if basis:
                s['lines'].append('年份依据 · '+basis)
    s['lines'].extend(hist['notes'])
    s['lines'].append('没有可核验的同岗个人工资单和出勤序列。不同渠道的数字不取平均，也不用于推断违约率。')


def locality(s,m,f):
    rent=m.get('住房背景') or {}
    meal=m.get('居住县开销') or {}
    if rent:
        r=rent['data']
        s[6]['lines'].append(f"{r['county']} · {rent['依据']}。ACS {rent['year']} 整户月租中位 {usd(r.get('median'))}，90% 误差 ±{usd(r.get('moe90'))}。不能折算为学生床位价。")
        link(s[6],rent['source']+' · '+rent['checked'],rent['url'])
    if meal.get('阿拉斯加整租调查'):
        a=meal['阿拉斯加整租调查']
        s[6]['lines'].append('州调查 · 整户合同月租中位数与空置率，样本和 ACS 不同。'+'，'.join(str(y)+' 年 '+usd(v[0])+' / '+num(v[3])+'%' for y,v in a['年度'].items()))
        link(s[6],'Alaska · 整租调查 · '+meal['查询日'],a['来源'])
    if meal.get('每餐模型美元'):
        s[8]['lines'].extend(['居住县候选 '+meal['居住县代码']+' · 每餐模型　'+'　'.join(str(y)+' 年 '+usd(v) for y,v in meal['每餐模型美元'].items()),
            '按 2025 年模型，假设每周自付 21 餐约 '+usd(meal['2025年假设每周自付21餐'])+'。'+meal['限制'],
            meal['署名']])
        link(s[8],'Urban Institute · '+meal['查询日'],meal['来源'])
        link(s[8],'ODC-BY 1.0',meal['许可'])
    else:
        options='、'.join(row[1] for row in m.get('可能的县，多个时请手选',[]))
        s[8]['lines'].append('居住县未唯一匹配，暂不选定个人餐费。'+('请在这些候选县中核实住处 · '+options if options else '请提供居住县或实际买菜账单。'))
        candidates=[(name,local_costs.lookup(code)) for code,name in m.get('可能的县，多个时请手选',[])]
        estimates=[name+' '+usd(price['2025年假设每周自付21餐']) for name,price in candidates if price]
        if estimates:
            first=next(price for _,price in candidates if price)
            s[8]['lines'].extend(['若每周自付 21 餐，2025 年候选县模型分别为 '+'，'.join(estimates)+'。不按平均值填入预算。'+first['限制'],first['署名']])
            link(s[8],'Urban Institute · '+first['查询日'],first['来源'])
            link(s[8],'ODC-BY 1.0',first['许可'])
    s[8]['lines'].append('按自付餐数、厨房开放时间、是否包餐和共购人数核对。手机、洗衣、用品、就医自付和休息日出行另留预算。')
    for x in m.get('地方价格例子',[]):
        brand=x.get('employer')
        if x['category'] in ('员工福利','住宿') and not brand:
            continue
        if brand and not re.search(r'\b'+re.escape(re.sub(r'[^a-z0-9]+',' ',brand.lower()).strip())+r'\b',
                                    re.sub(r'[^a-z0-9]+',' ',(f.get('employer') or '').lower())):
            continue
        s[8]['lines'].append('同城参考 · '+x['item']+' '+usd(x.get('amount'))+' / '+x['unit']+'。'+x['notes'])
        link(s[8],x['source']+' · '+x['checked'],x['url'])
    routes=m.get('可能相关线路',[])
    if not routes:
        s[7]['lines'].append('内置票价未覆盖或未匹配当地交通，不能按零成本安排返程。')
    for r in routes:
        terms=[name+' '+usd(r[k]) for k,name in [('ride','单次'),('day','日票'),('month','月票')] if r.get(k)!=None]
        if r.get('expires'):
            terms.append('适用期至 '+str(r['expires']))
        s[7]['lines'].append(r['agency']+' · '+'，'.join(terms)+'。'+r.get('notes',''))
        link(s[7],r['agency']+' · '+m['食品和线路核对日'],r['url'])
    return meal.get('2025年假设每周自付21餐')


def partial(s,risk,d,finance,food):
    """A clearly separated cost ceiling, never a synthetic personal take-home estimate."""
    rows=table(s,'工时情景','周税前','扣周租后','再扣餐费后','10 周可覆盖','12 周可覆盖')
    rent=d.get('rent')
    meal=d.get('food') if d.get('food') is not None else food
    s['lines'].append('缺少个人条件，先算还可以覆盖多少费用。以下全是税前，尚未扣预扣款、项目费、机票、通勤、押金和其他生活支出，不能当作可带回的钱。')
    s['lines'].append('10 和 12 周仅作时长对照，假设每周有薪，按在岗周数与已知的最低租期中较长者计租。'+
        ('按已输入餐费。' if d.get('food')!=None else ('仅在此处对照 2025 县模型每周 21 餐。' if meal!=None else '缺少餐费，相关项待核。')))
    t=d.get('trainingWeeks')
    if t is None:
        s['lines'].append('时长对照以全季平均工时演示，不再单独扣除培训期减排的小时数。')
    elif t:
        s['lines'].append('时长对照中已单列 '+str(t)+' 周培训，按表列培训工时和同薪计算。')
    train_pay=float(stress.week_pay(d['rate'],d['trainingHours'],True)) if t and d.get('trainingHours') and d.get('rate') and d.get('applyWeeklyOT') else (d.get('trainingHours') or 0)*(d.get('rate') or 0)
    for row in finance['cases']:
        if row['code'] not in ('base','low','high','quoted'):
            continue
        wage=row['weeklyGross']
        left=round(wage-rent,2) if wage!=None and rent!=None else None
        rest=round(left-meal,2) if left!=None and meal!=None else None
        def ceiling(w):
            if rest is None or t and (w<t or d.get('trainingHours')==None):
                return '待核'
            training=(train_pay-wage)*t if t else 0
            return usd(rest*w+training-rent*max(0,(d.get('minRentWeeks') or 0)-w))
        rows.append([row['label'],usd(wage),usd(left),usd(rest),ceiling(10),ceiling(12)])
    if not rows:
        s['lines'].append('缺少有效时薪或工时。每周基础税前工资等于基础时薪乘带薪工时，缺少的数值不补零。')
    if meal!=None and rent!=None and finance['base']['weeklyGross']!=None:
        gross=finance['base']['weeklyGross']
        rows2=table(risk,'12 周税前演示','还能覆盖的其他费用','相对参考')
        ceil=None
        if not t or (t<=12 and d.get('trainingHours')!=None):
            ceil=(12-(t or 0))*gross+(t or 0)*train_pay-12*meal-max(12,d.get('minRentWeeks') or 0)*rent
        if ceil!=None:
            effects=[('参考 · 仅扣租与餐费',0),('每周餐费或通勤多 $20',-240),('额外旅行 $500',-500)]
            if (t or 0)<12:
                effects.insert(1,('一个常规周无薪，照付食宿',-gross))
            if d.get('deposit'):
                effects.append(('若押金未退',-d['deposit']))
            for name,change in effects:
                rows2.append([name,usd(ceil+change),usd(change)])
            risk['lines'].append('按第 9 项的 12 周示意逐项扣减，仍要覆盖机票、项目费和预扣等，不能当作结余。')
    if finance['base']['gross']!=None:
        s['lines'].append('指定周数下全季基础税前 '+usd(finance['base']['gross'])+'，模拟预扣后 '+usd(finance['base']['after'])+'。')


def money_sections(s,d,fin,ctx,meal,blocked=False):
    b=fin['base']
    th=fin['thresholds']
    scenarios={item['code']:item for item in fin['cases']}
    for k,title in [('budget','本人填写'),('assumptions','单独演算假设')]:
        if ctx[k]:
            s[9]['lines'].append(title+' · '+'，'.join(label(x)+' '+value(x,v) for x,v in ctx[k].items()))
    if b['net']==None:
        if not blocked:
            partial(s[9],s[13],d,fin,meal)
        s[9]['lines'].append('全季结余待补 · '+'、'.join(fin['missing']))
        s[10]['lines'].append('先合计成本，再按每周工时逐档核对。超过 40 小时的部分以 1.5 倍计入本档周薪。' if d.get('applyWeeklyOT') else '先将一次性费用、全程租金、生活费和不退押金相加。减去培训预计到手，除以常规有薪周数和预扣后时薪，即为常规周回本工时。')
        if b['weeklyGross']!=None and d.get('rent')!=None:
            rent_h=(D(str(d['rent']))/D(str(d['rate']))).quantize(D('.01'),rounding=ROUND_CEILING)
            s[10]['lines'].append(f'按基础时薪，覆盖周租需税前 {rent_h} 小时。超 40 小时部分另计加班。' if d.get('applyWeeklyOT') else f'仅覆盖周租就需税前 {rent_h} 小时。每个常规周少排一小时，周税前少 '+usd(d['rate'])+'。')
        lost=('少一个有薪常规周且照付房租，税前少 '+usd(b['weeklyGross'])+'。') if b['weeklyGross'] is not None else ''
        s[13]['lines'].append(lost+'每周多花 $20，12 周累计多花 $240。押金未退、首薪推迟应另备现金。')
    else:
        rows=table(s[9],'情景','总工时','税前','预扣后','总支出','净结余')
        risk=table(s[13],'逐项变动','净结余','相对参考','首薪前需备','全程最高需备')
        for r in fin['cases']:
            if r['code'] in ('base','low','high','quoted'):
                rows.append([r['label'],num(r['hours']),usd(r['gross']),usd(r['after']),usd(r['totalCost']),usd(r['net'])])
            if r['code']!='base':
                risk.append([r['label'],usd(r['net']),usd(r['net']-b['net']),usd(r['reserve']),usd(r['peak'])])
        if not blocked:
            s[9]['lines'].append('参考情景 · 计租 '+str(b['rentWeeks'])+' 周，首薪前需备 '+usd(b['reserve'])+'，全程最高需备 '+usd(b['peak'])+'，对比本人现金的最大缺口 '+usd(b['peakGap'])+'。')
        if b['back']!=None:
            s[9]['lines'].append('计入末次发薪与费用后，从第 '+str(b['back'])+' 天起累计收支持续不低于零。到账可能晚于离职日。')
        s[10]['lines'].extend(['培训后常规每周至少 '+num(th['breakEven'])+' 小时可回本。按全期平均折合 '+num(th['allWeeksBreakEven'])+' 小时 / 周。每个常规周都少一小时，全季少 '+usd(th['hourImpact'])+'。',
            ('回本上限 · 整季租金 ' if blocked else '回本上限 · 周租 ')+usd(th['maxRent'])+' 或行前项目费与机票 '+usd(th['maxUpfront'])+'。每次只改变一项。'])
        if d.get('target')!=None:
            s[10]['lines'].append('若目标净攒 '+usd(d['target'])+'，常规每周需要 '+num(th['targetHours'])+' 小时，参考结余离目标还差 '+usd(max(d['target']-b['net'],0))+'。')
        s[13]['lines'].append('缩短行程与人仍在当地却整周无薪的支出不同。延长工作须先核本人许可日期与实际班次。逐项试算不等于最坏情况。')
    s[9]['lines'].extend(fin['notes'])
    if 'quoted' in scenarios:
        alt=scenarios['quoted']
        s[13]['lines'].append('周薪口径会改变判断。按表列周薪替代常规周收入，周税前差 '+usd(alt['weeklyGross']-b['weeklyGross'])+('，净结余 '+usd(alt['net']) if alt['net']!=None else '')+'。')


def decision(s,f,raw,ctx,role,fin,d,cal):
    profile=ctx.get('profile',{})
    b=fin['base']
    cases={r['code']:r for r in fin['cases']}
    low=cases.get('low',{}).get('net')
    quote=cases.get('quoted',{}).get('net')
    key=[x for x in raw['issues'] if x['code']!='missing_fields' and not x['code'].startswith('review_')]
    if cal and not cal['日历交集']:
        verdict='目前日期没有交集，先让项目方确认可调整的时间。'
    elif b['peakGap']:
        verdict='现金不足以撑过全程，最大缺口 '+usd(b['peakGap'])+'，需先解决到账和付款时间。'
    elif b['net'] is not None and b['net']<0:
        verdict='以回本为目标，当前参考情景仍差 '+usd(-b['net'])+'。先核对工时和固定费用。'
    elif b['net'] is not None and any(n!=None and n<0 for n in (low,quote)):
        verdict='回本余量很小。参考情景剩 '+usd(b['net'])+'，'+('按表列周薪变为 '+usd(quote) if quote!=None and quote<0 else '按较低工时变为 '+usd(low))+'。决定前先拿到书面说明。'
    elif b['net'] is not None:
        verdict='按本次输入参考结余 '+usd(b['net'])+'。先核实低排班和现金低点是否仍在承受范围内。'
    elif b['weeklyGross'] is not None:
        verdict=('按报价及文件加班条件算出周税前 ' if d.get('applyWeeklyOT') else '基础周薪按时薪乘工时为税前 ')+usd(b['weeklyGross'])+('，扣周租后 '+usd(b['weeklyGross']-d['rent']) if d.get('rent')!=None else '')+'。个人开销还不全，先按第 9 项看可覆盖的费用。'
    else:
        verdict='现在无法确定常规周薪，请先核对时薪、工时及小费的口径。'
        if d.get('rate') and not d.get('hours') and any(t['key']=='hours' and t['op']!='=' for t in raw.get('terms',[])):
            verdict='先看工时边界和可承受的低排班，实际周薪仍取决于带薪时数。'
    s[1]['lines'].append(('含演算假设 · ' if ctx['assumptions'] else '')+verdict)
    if fin['base']['net'] is None and f.get('rent') and d.get('rent') is not None and not any(t['key']=='rent' and t['basis']=='person' and t['value']==f['rent'] for t in raw.get('terms',[])):
        s[1]['lines'].append('房租按文件周费由本人承担试算，签前核对计费单位。')
    if key:
        s[1]['lines'].extend([x['message'] for x in key[:2]])
    else:
        s[1]['lines'].append('先核对新人的低排班周与工时下限，再决定能否承担固定开销。')
    if profile:
        detail='　'.join(name+' '+str(profile[k]) for k,name in [('goal','目标'),('limit','限制'),('english','英语'),('physical','体力')] if k in profile)
        if detail:
            s[1]['lines'].append('个人条件 · '+detail)
        if profile.get('car') is False:
            s[14]['lines'].append('无车时把末班之后的返程作为硬条件，先取得员工班车表和备用价格。')
    else:
        s[14]['lines'].append('你还没有指定目标。想攒钱先看低工时能否回本，想练口语先看新人实际对客时间，不能晚归则先查最晚下班的交通。')
    if profile.get('car') is False:
        s[7]['lines'].append('你没有车。若收工晚于末班且无可负担的备用路线，暂缓接受晚班。')
    if profile.get('late') is False:
        s[1]['lines'].append('你不能上晚班。取得可执行的最晚离场时间前，暂缓承诺。')
    if profile.get('loss')!=None:
        cap=profile['loss']
        line='可承受损失 '+usd(cap)+'。'
        if low!=None:
            line+=('低工时的损失超过上限，需重新谈条件。' if low < -cap else '所测低工时未越线，仍要考虑多项风险同时发生。')
        else:
            line+='暂缺完整预算，无法判断是否越线。'
        s[1]['lines'].append(line)
    s[14]['lines'].append('下一步 · 先取得以下书面回复，交叉核实排班、考核与住宿。条件变化后按新数字重新试算。')
    questions=table(s[14],'确认对象','中文','English')
    if 'quoted' in cases:
        a=f"表列周薪 {usd(d['weekly'])} 与 {num(d['hours'])} 小时按时薪算出的 {usd(b['weeklyGross'])} 不同。实际按哪个口径？淡周给多少小时？"
        e=f"Why does the listed {usd(d['weekly'])} differ from {usd(b['weeklyGross'])} for {num(d['hours'])} hours? What paid hours should I expect in a slow week?"
    else:
        a='新人淡周实际带薪多久？首薪哪天到账？培训、小费和扣费如何处理？'
        e='What are paid hours in a slow week for new hires, when is the first payday, and how are training, tips and deductions handled?'
    questions.append(['人事与薪资',a,e])
    questions.append(['部门主管',*role['question']])
    questions.append(['住宿与排班负责人','每人周租和最低租期是多少？离职几天内搬出？最晚班后还有员工车吗？','What is the weekly rent per person and minimum term? How soon must I move out after my last shift, and is there a shuttle after closing?'])


def build(raw,ctx,m,region,hist,role,d,fin,cal):
    f=raw['fields']
    s=[None]+[dict(title=t,lines=[],headers=[],rows=[],links=[]) for t in TITLES]
    title_role=f.get('role') or '岗位待核'
    if f.get('employer'):
        shortened=re.sub(r'^\s*'+re.escape(f['employer'])+r'\s*[-–:]\s*','',title_role,flags=re.I)
        title_role=re.sub(r'(?i)\s*[-–]\s*(?:WT[- ]?)?Sum(?:mer)?\s*\d{2,4}$','',shortened).strip() or title_role
    title=' · '.join([f.get('employer') or '雇主待核',title_role])
    location=' · '.join([f.get('city') or '城市待核',f.get('state') or '州待核',num(f.get('year'))])
    rows=table(s[2],'条款','文件所列','依据')
    for k,v in f.items():
        if v is not None:
            origin='人工复核 ' if k in ctx['fields'] else ''
            rows.append(['文件周费' if k=='rent' else label(k),value(k,v),origin+(pages(raw['evidence'].get(k)) or raw.get('yearBasis','') if k=='year' else pages(raw['evidence'].get(k)) or '页码待核')])
    if f.get('rent') and 'rent' not in ctx['budget'] and 'rent' not in ctx['assumptions'] and not any(t['key']=='rent' and t['basis']=='person' and t['value']==f['rent'] for t in raw.get('terms',[])):
        s[6]['lines'].append('试算暂按该周费由本人承担。计价单位或分摊方式未核实前，金额仅作情景对照。')
    if raw.get('yearBasis'):
        s[2]['lines'].append('招募年 · '+raw['yearBasis'])
    s[2]['lines'].extend([(pages(x['pages'])+'　' if x['pages'] else '')+x['message'] for x in raw['issues']])
    s[2]['lines'].append('预计范围、资料方填写的上年均值和书面承诺须分开。培训、淡旺季和实际入职日都可能改变排班。')
    if raw['status']!='ok':
        s[1]['lines'].insert(0,'文件存在不可读或需人工复核的部分。以下仅依据已识别内容和明确补充。')
    timeline(s[3],hist,f)
    facts=raw.get('contractFacts',{})
    training=('培训时长和预计工时区间见下方条款。' if facts.get('trainingHoursLow') is not None else
              '培训周数 '+num(f.get('trainingWeeks'))+'，培训周工时 '+num(f.get('trainingHours'))+'。')
    s[4]['lines'].extend([role['name']+' · '+role['work'],training+'培训时薪 '+usd(f.get('trainingRate'))+'。确认等待开班与复训如何计薪。'])
    s[5]['lines'].append(location+'。核对淡旺季、每周休息日和实际开工日。可选的开始和结束窗口不等于本人已获批准的起止日。')
    if f.get('earliestStart'):
        s[5]['lines'].append('开工窗口 '+f['earliestStart']+' 至 '+num(f.get('latestStart'))+'，结束窗口 '+num(f.get('earliestEnd'))+' 至 '+num(f.get('latestEnd'))+'。')
    if cal:
        s[5]['lines'].append('已给日期交集 · '+(' 至 '.join(cal['日历交集']) if cal['日历交集'] else '无交集')+'，含首尾共 '+str(cal['交集日历天数'])+' 天。待确认 '+('、'.join(cal['待确认']) or '具体排班')+'。')
        if d.get('weeks') and d['weeks']*7>cal['交集日历天数']:
            s[1]['lines'].append('预算周数超过已知日期交集，只能作为假设，需缩短后重算。')
    else:
        s[5]['lines'].append('须核对校假、项目允许日期、本人可在岗期及岗位起止日的交集，不能直接折算有薪周数。')
    if region:
        s[5]['lines'].append('工作州核查 · '+region.get('wageNote','核实工作期适用的工资规定。'))
        for k,name in [('labor','州劳动部门'),('wage','联邦工资表'),('tax','州税务')]:
            link(s[5],name+' · 查询入口 '+region.get('checked',''),region.get(k))
    if not raw.get('lease',{}).get('suppressWeekly'):
        s[6]['lines'].extend(raw.get('lease',{}).get('lines',[]))
        s[6]['lines'].append('文件周费 '+usd(f.get('rent'))+'，押金 '+usd(f.get('deposit'))+'，支付方式 '+value('rentTiming',f.get('rentTiming'))+'。签前确认每人还是每房、床位、最低租期、水电、提前退宿和失去岗位后搬离时限。')
    if f.get('commute')!=None:
        s[7]['lines'].append('材料通勤报价 '+usd(f['commute'])+'，核实计费单位和适用班次，未自动带入个人预算。')
    if f.get('commuteLow')!=None:
        s[7]['lines'].append('文件通勤 '+num(f['commuteLow'])+'–'+num(f.get('commuteHigh'))+' 分钟。先问是单程还是往返、是否含候车。')
    if f.get('airportLow')!=None:
        s[7]['lines'].append('抵达交通 '+usd(f['airportLow'])+' 至 '+usd(f.get('airportHigh'))+'。到站后最后一段及离开费用需分开核实。')
    s[7]['lines'].append('用住宿区与员工入口逐段检查，实际离场加步行和候车时间须赶上工作日、周末和节假日末班。分段班需多算一次往返。')
    meal=locality(s,m,f)
    if f.get('noticeDays')!=None:
        s[9]['lines'].append('建议备 '+num(f['noticeDays'])+' 天生活费，首薪到账日需另查。工资代扣与提前交租应分开。')
    money_sections(s,d,fin,ctx,meal,raw.get('lease',{}).get('suppressWeekly'))
    s[11]['lines'].append('先向本人 Sponsor 确认额外岗位、雇主审核、准许开工时间和证明要求，未确认前不要开工。核对主岗临时调班、休息时间、通勤和额外扣费后再看净增加。主岗测算不含二工。')
    link(s[11],'核查入口 · 美国国务院 Summer Work Travel','https://j1visa.state.gov/programs/summer-work-travel/')
    s[12]['lines'].extend(['文件英语要求 · '+num(f.get('english'))+'。'+role['language'],'问新人能参加哪些员工活动，休息日能否与同事错峰安排，活动费和回程是否另付。'])
    s[13]['lines'].append('如果培训未通过或开工推迟，先问替代岗位、继续住宿和退款安排。缺少这些条件时，不能界定最大损失。')
    for n,lines in role['signals'].items():
        s[n]['lines'].extend(lines)
    decision(s,f,raw,ctx,role,fin,d,cal)
    s[15]['lines'].extend(['原件页码按提供的文件顺序计。外部来源链接列在对应章节，日期为资料核对日。网页内容可能变化，点击外链才会访问相应网站。',
        '只有本人确认的预算进入个人测算。假设演示不构成税务、工资、排班或签证保证。待核项不能当零，分享前再次检查个人信息。'])
    priority=[]
    for x in ctx.get('notes',[]):
        lines=priority if x['section']==1 else s[x['section']]['lines']
        lines.append(x['ref']+' · '+x['fact'])
    s[1]['lines'][int(raw['status']!='ok'):int(raw['status']!='ok')]=priority
    for x in ctx.get('sources',[]):
        section=s[x['section']]
        section['lines'].append(x['title']+' · '+x['fact'])
        link(section,x['title']+' · '+x['date'],x['url'])
    return dict(title=title,location=location,sections=s[1:])
