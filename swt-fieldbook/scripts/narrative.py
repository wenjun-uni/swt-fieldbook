"""Supplement form fields with page-backed evidence from short English clauses.

A signal is an input for a labelled sensitivity test, never a change to the
personal budget or an assertion that the student will receive a benefit.
Only controlled labels, amounts, weekdays, clock times and page numbers leave
the scanner. In particular, do not reproduce addresses or contract prose.
"""
from bisect import bisect_right
import re

import brief
import logistics

_WEEK = r'(?:per |a |each |every |/) *(?:week|wk)\b'
_HOURS = r'(\d{1,3}(?:\.\d+)?) *(?:hours?|hrs?) *'
_FLOOR = re.compile(
    r'\b(?:(?:will (?:receive|get|have|work|be scheduled(?: for)?)|guarantee[sd]?) (?:a )?)?'
    r'(?:at least|a minimum of|minimum of|minimum work ?week (?:is|will be)|guarantee[sd]?) '
    + _HOURS + _WEEK)
_DAYS = re.compile(r'(?<![\d.])([1-7])(?: *(?:-|to|or) *([1-7]))? days? (?:'
                   + _WEEK + r'|on[, /]+(?:and )?([1-7]) days? off\b)')
_MONEY = r'(?:usd *\$?|\$) *(\d{1,4}(?:\.\d{1,2})?)(?!\d|[.,]\d)'
_DAY = r'(monday|tuesday|wednesday|thursday|friday|saturday|sunday)s?\b'
_NEG = re.compile(r"\b(?:no|not|never|cannot|without|won't|don't|isn't|aren't|can't|doesn't)\b")
_NUMBERS = {'one':1, 'two':2, 'three':3, 'four':4}
_RANGE = r'(\d{1,2}|one|two|three|four)(?: *(?:-|to|or) *(\d{1,2}|one|two|three|four))?'


def _num(token):
    return _NUMBERS[token] if token in _NUMBERS else int(token)


def _prefix(m):
    return re.split(r'[.;!?]|\bbut\b',m.string[max(0,m.start()-95):m.start()])[-1]


def _denied(m):
    return _NEG.search(_prefix(m)) or re.match(
        r' *(?:(?:is|are|will be) )?(?:[:?] *no|not (?:available|offered|provided|allowed|required|charged)|waived|excluded)\b',
        m.string[m.end():m.end()+45])


class _Document:
    """Retain page attribution across a soft break, including a repeated PDF heading."""
    def __init__(self,text):
        self.pages=[]
        self.starts=[]
        offset=0
        for lines in logistics._pages(text):
            body=' '.join(t.lower().replace('’',"'") for t in lines
                          if not re.fullmatch(r'(?i)(?:page )?\d{1,3} *(?:/|of) *\d{1,3}|position details',t))
            self.pages.append(body)
            self.starts.append(offset)
            offset+=len(body)+1
        self.body=' '.join(self.pages)

    def refs(self,m):
        return list(range(bisect_right(self.starts,m.start()),bisect_right(self.starts,m.end()-1)+1))

    def positive(self,pattern):
        return (m for m in re.finditer(pattern,self.body) if not _denied(m))


def work_schedule(match):
    # 'Open 24 hours a day, 7 days a week' often describes staff housing
    # or transport. Employees' availability is not a count of assigned days.
    prefix=_prefix(match)
    if _denied(match) or re.search(
            r'\b(?:open|operates?|operating|availability|available|closed|meals?|shuttle|bus|service runs|groceries|up to|training|days? off|cafeteria|guests?)\b[^,;]{0,58}$'
            r'|\b24 *(?:hr|hour)s? *(?:(?:a|per|each) *|/ *)?day\b[ ,/]*(?:and *)?$',
            prefix):
        return False
    return not re.match(r' *(?:will be provided|availability|off|during (?:training|orientation)|to accommodate arrivals)\b',
                        match.string[match.end():])


def weekly_rotations(body):
    for m in _DAYS.finditer(body):
        if m[3] and not m[2] and int(m[1])+int(m[3])==7 and work_schedule(m):
            yield int(m[1])


def _hours(doc,out,add):
    candidates={}
    for m in _FLOOR.finditer(doc.body):
        value=float(m[1])
        before=_prefix(m)
        # A preceding table label can be adjacent to a complete prose clause.
        # Strip the label only with a distinct value, preserving the qualifier
        # in 'Average hours/week: at least ...'.
        before=re.sub(r'^.*\baverage (?:weekly )?hours? *(?:/|per )? *(?:week)? *: *(?:[<>]=? *)?\d+(?:\.\d+)? +','',before)
        after=doc.body[m.end():m.end()+95].split('.')[0]
        if not 0<value<=168 or _denied(m):
            continue
        if re.search(r'\b(?:averag\w*|over (?:the |your )?(?:course|program|season|summer)|on average|for the season|across the|throughout the)\b',before+' '+after):
            add('averageMinimum',5,doc.refs(m),f'正文的 {value:g} 小时下限带平均或全季限定，不能视为每个工作周的最低值。')
        elif (re.search(r'\b(?:available|availability|expected|expect|may|might|could|aim|try|hope|training|busy|during|peak|last year|typically|usually)\b',before)
              or re.match(r' *(?:on average|if |during |when |subject to|depending|in (?:the )?peak|(?:is |are )?not guaranteed)',after)):
            continue
        else:
            candidates.setdefault(value,set()).update(doc.refs(m))
    denial=re.search(r"\b(?:no (?:minimum |weekly )?hours (?:are )?guaranteed|hours (?:are |will be )?not guaranteed|(?:cannot|do not|can't) guarantee (?:any |minimum |weekly )?hours)\b",doc.body)
    if candidates:
        pages=set().union(*candidates.values())
        if len(candidates)==1 and not denial:
            out['minimumHours']=value=next(iter(candidates))
            avg=out['averageAbove']
            suffix=f'。平均栏的 >{avg:g} 小时与单周下限是不同口径' if avg else ''
            add('minimumHours',5,pages,f'正文提及每周至少 {value:g} 小时{suffix}。确认培训周、淡周、无薪休息及未排足时如何处理。')
        else:
            if denial:
                pages.update(doc.refs(denial))
            add('disputedHours',5,pages,'最低工时表述存在冲突。取得书面排班规则前，不按单周保底测算。')
    shifts={}
    for m in _DAYS.finditer(doc.body):
        a,b=int(m[1]),int(m[2] or m[1])
        if a>b or not work_schedule(m):
            continue
        if m[3] and (a+int(m[3])!=7 or a!=b):
            add('rotation',5,doc.refs(m),f'排班周期为上 {a} 天休 {m[3]} 天。需对齐实际工作周再算加班和小费。')
            continue
        shifts.setdefault((a,b),set()).update(doc.refs(m))
    if len(shifts)==1:
        out['days'],out['daysMax']=a,b=next(iter(shifts))
        days=f'{a}–{b}' if a!=b else str(a)
        add('days',5,shifts[(a,b)],f'班表线索为每周 {days} 天。一天可能分段，须另核每天带薪时长。涉及小费时还需确认哪些班次有资格。')
    elif shifts:
        add('daysConflict',5,set().union(*shifts.values()),'出现不同工作天数，先核对适用月份、岗位和实际排班。')


def _training(doc,out,add):
    first=r'\b(?:the )?first week(?: of (?:work|employment|the job))? (?:will (?:focus on|be|include|consist of)|is|includes?) (?:a |mainly |dedicated to )?(?:on.the.job )?training\b|\btraining (?:during|in|throughout) (?:the |your )?first week\b'
    weeks={}
    for m in doc.positive(first):
        weeks.setdefault(1,set()).update(doc.refs(m))
    units=r'\b(?:training(?: period)? (?:usually |typically )?(?:lasts?|takes?|is|will last|will be|of)|length of (?:job )?training:) (?:about |approximately )?'
    for m in doc.positive(units+_RANGE+r' (?:scheduled )?(weeks?|shifts?|days?|hours?)\b'):
        a,b=_num(m[1]),_num(m[2] or m[1])
        if not 0<a<=b:
            continue
        unit=m[3].rstrip('s')
        if unit=='week' and a==b:
            weeks.setdefault(a,set()).update(doc.refs(m))
        else:
            if unit=='shift':
                out['trainingShifts']=[a,b] if out['trainingShifts'] in ([],[a,b]) else None
            span=str(a) if a==b else f'{a}–{b}'
            name={'week':'周','day':'天','shift':'班','hour':'小时'}[unit]
            add('trainingShifts' if unit=='shift' else 'training'+unit.title(),4,doc.refs(m),f'培训涉及 {span} {name}。按实际培训时薪和班次核对，不能直接假设整周无薪。')
    if not out['trainingShifts']:
        out['trainingShifts']=[]
    if len(weeks)==1:
        out['trainingWeeks']=n=next(iter(weeks))
        add('trainingWeeks',4,weeks[n],('首周涉及培训' if n==1 else f'培训提及 {n} 周')+'。核对培训班的实际付薪时数、时薪和小费资格，未据此扣掉整周工资。')
    elif weeks:
        add('trainingConflict',4,set().union(*weeks.values()),'培训期描述不同，核准起止日、考核及各班工资。')
    elif (m:=next(doc.positive(r'\b(?:on.the.job training|training (?:is |will be )?provided on the job)\b'),None)):
        add('training',4,doc.refs(m),'文件提到在岗培训，确认培训排班、时薪和转入常规岗位的标准。')


def _housing(doc,out,add):
    bonus=r'\b(?:(?:housing|lodging|accommodation|rent(?:al)?) (?:fees? |costs? |charges? |payments? )?(?:(?:may|will|can|could) be |is |are )?(?:reimburs(?:ed|ement)|bonu(?:s|ses)|paid back)|(?:refund|reimbursement) of (?:your |the )?(?:housing|rent|lodging) (?:fees?|costs?|payments?)|reimburse (?:you for )?(?:your |the )?(?:rent|housing costs?|housing fees?|lodging expenses?))\b'
    matches=list(doc.positive(bonus))
    if matches and not re.search(r'\b(?:no (?:housing|rent) (?:reimbursement|bonus)|(?:housing|rent)(?: fees?| costs?)? (?:is not|will not be|cannot be) reimbursed)\b',doc.body):
        m=matches[0]
        extra=re.match(r'[^.;!?]{0,160}(?:\. (?:this |it |payment |bonus )?(?:is )?not guaranteed)?',doc.body[m.end():])[0]
        conditions=[name for pattern,name in [(r'\b(?:season|finish\w*|complet\w*|full contract)\b','做满约定期限'),
                    (r'\b(?:performance|good standing|satisfactory|evaluation)\b','绩效或考核'),
                    (r'\b(?:not guaranteed|discretion\w*)\b','不保证发放')] if re.search(pattern,extra)]
        qualifier='，涉及'+'、'.join(conditions) if conditions else ''
        pages=set(doc.refs(m))
        pages.add(bisect_right(doc.starts,m.end()+len(extra)-1))
        # A capped or partial award must not trigger a full-rent scenario.
        previous=_prefix(m)
        limited=bool(re.search(r'(?:\b(?:up to|capped|limited|part(?:ial|ly)?|portion|half|maximum|fixed)\b|\d+ *%|\$|\busd\b)',extra) or
                     re.search(r'(?:\d+ *%|\$\d+(?:\.\d+)?|\b(?:half|partial|portion|fixed)\b) *(?:of (?:the )?)?$',previous))
        out['housingBonus']=not limited
        key='limitedBonus' if limited else 'housingBonus'
        note='可能有指定金额、上限或比例，暂不演算全额返租。' if limited else ''
        add(key,6,pages,'材料有住宿费返还或奖金条款'+qualifier+'。'+note+'先照常备租金，另核返还比例、上限、到账日及工资单处理。与退押金分开，不提前抵租。')
    deposit=next(doc.positive(r'\bdeposit,? (?:is |will be )?(?:refundable|returned|refunded) (?:as long as|if|provided|when|subject to)[^.]{0,120}\b(?:clean|undamaged|no damage)\b'),None)
    if deposit:
        end='履行合同、' if re.search(r'\b(?:finish|complete|end)\b',deposit[0]) else ''
        add('depositCondition',6,doc.refs(deposit),'退押金要核对'+end+'房间清洁与损坏情况。保留入住及退房检查记录，确认退还日期和收款方式。')
    # In reversed form layouts a column can continue on the next page after
    # unrelated labels. Recognise a continuation only with matching syntax.
    cleaning=r'\b(?:cleaning (?:fees?|charges?|deductions?)|(?:fee|deduction|charge) for (?:room )?cleaning)\b'
    for m in doc.positive(cleaning):
        pages=doc.refs(m)
        p=pages[0]
        if p>1 and re.search(r'\bdeduction for (?:a |an |the )?(?:small )?$',_prefix(m)):
            if re.search(r'\bdeposit\b.{0,180}there (?:may|could|will) be (?:some|a|an)(?: additional)? (?:additional cost description|deposit details|housing notes):',doc.pages[p-2]):
                pages.insert(0,p-1)
        out['cleaning']=True
        before=re.search(_MONEY+r' (?:one.time |non.refundable )?$',m.string[max(0,m.start()-42):m.start()])
        after=re.match(r' *(?:of |is |: *)?'+_MONEY,m.string[m.end():m.end()+35])
        fixed=re.search(_MONEY+r' of (?:this|the) (?:fee|deposit) is non[- ]?refundable as (?:a )?$', m.string[max(0,m.start()-85):m.start()])
        if fixed:
            add('cleaning',6,pages,'材料注明内有 '+brief.usd(float(fixed[1]))+' 不退清洁费，与押金拆分核对，同一项只扣一次。')
            break
        value=' '+brief.usd(float((before or after)[1])) if before or after else '，金额待核'
        add('cleaning',6,pages,'材料提到清洁费'+value+'。问清是否只在退房不达标时收取、从押金中扣还是另付，防止重复计算。')
        break


def _meals(doc,out,add):
    pattern=(r'\b(?:(?:free |complimentary |discounted )?(?:shift meals?|meals? (?:are |will be |is )?'
             r'(?:(?:provided|included|offered|available|free) )?(?:during|per|each|every|on|while on|for each) '
             r'(?:(?:your|their|a|the|every|work|scheduled) ){0,3}shifts?))\b')
    for m in doc.positive(pattern):
        after=doc.body[m.end():m.end()+40]
        if re.match(r' (?:cannot|are not|are unavailable|will not|not provided|is not)\b',after):
            continue
        out['mealPerShift']=True
        out['freeMeal']=bool(re.search(r'\b(?:free|complimentary)\b',m[0]) or re.match(r' (?:is |are )?(?:free|at no cost|free of charge)\b',after))
        info='文件提到免费工作餐' if out['freeMeal'] else '文件提到工作餐，未据此认定免费'
        add('mealPerShift',8,doc.refs(m),info+'。确认每班餐数、资格、可选菜单、工资扣款和休息日安排，再按实际少买的餐数核算。')
        break
    bundled=next(doc.positive(r'\b(?:meals? (?:are )?included in (?:the )?(?:rent|housing)|(?:rent|housing) (?:also )?includes? (?:\d+ )?meals?)\b'),None)
    if bundled:
        add('mealBundle',8,doc.refs(bundled),'住宿费可能含餐，确认供应天数、餐次和提前退宿时的结算。')


def _arrival(doc,out,add):
    windows={}
    for m in logistics._SPAN.finditer(doc.body):
        prefix=_prefix(m)
        if _denied(m) or not re.search(r'\b(?:arrive|arrival time|pick[ -]?up|pick you up|arrival window)\b[^.;!?]{0,50}$',prefix):
            continue
        a,b=map(logistics._clock,m.groups())
        if None not in (a,b) and a!=b:
            windows.setdefault((logistics._hm(a),logistics._hm(b)),set()).update(doc.refs(m))
    if len(windows)==1:
        window=next(iter(windows))
        out['arrivalWindow']=list(window)
        add('arrivalWindow',7,windows[window],'抵达或接送时段为当地时间 '+'–'.join(window)+'。先确认预约要求、以落地还是出关计时及延误后的接驳方式。')
    elif windows:
        add('arrivalConflict',7,set().union(*windows.values()),'文件列有多组抵达或接送时间，请按实际路线和日期确认适用时段。')
    nightly={}
    for m in doc.positive(_MONEY+r' *(?:/|per |a |each )night\b'):
        near=doc.body[max(0,m.start()-180):m.start()]
        if not re.search(r'\b(?:hotel|motel|hostel|rooms?|suites?)\b',near) or not re.search(r'\b(?:arrival|arrive|book(?:ed|ing)?|airport|flight|late|overnight)\b',near):
            continue
        if re.search(r'\b(?:from|starting at|up to|to) *$|[-–] *$',near):
            continue
        nightly.setdefault(float(m[1]),set()).update(doc.refs(m))
    if len(nightly)==1:
        out['arrivalHotel']=cost=next(iter(nightly))
        add('arrivalHotel',7,nightly[cost],'临时住宿报价 '+brief.usd(cost)+' / 晚。晚到若需自付，另备房税、往返交通和押金。核实当季价格及分摊规则。')


def _tips(doc,out,add):
    pool=next(doc.positive(r'\b(?:tips? (?:are |will be )?(?:shared|split|pooled)|tips?[- ](?:pool|out|share)|pooled tips|share tips)\b'),None)
    if pool:
        out['tipPool']=True
        add('tipPool',9,doc.refs(pool),'小费涉及共享或分配。请按本人实际留存额核算，先核对参与工位、分配比例、培训期和结算时间。')
    for key,subject,label in [('tipDay',r'tips? (?:are |will be )?(?:paid|distributed|split|shared|pooled|issued|dispersed)','小费分配'),
                              ('payDay',r'(?:pay ?checks?|wages?|paydays?) (?:are |is |will be )?(?:paid|distributed|issued|dispersed|available|deposited)?','发薪')]:
        days={}
        for m in doc.positive(r'\b'+subject+r' *(?:and (?:shared|split|distributed|paid) )?(?:on |every |each )?'+_DAY):
            days.setdefault(m[1],set()).update(doc.refs(m))
        if len(days)==1:
            day=next(iter(days))
            out[key]=day.title()
            zh='一二三四五六日'['monday tuesday wednesday thursday friday saturday sunday'.split().index(day)]
            add(key,9,days[day],f'{label}提及周{zh}，具体首次到账日、覆盖的工作日期及结算延迟需另核。')


_WORK = {'training':'培训','orientation':'入职说明会','server':'餐厅服务','busser':'收台','runner':'传菜',
         'food runner':'传菜','cashier':'收银','barback':'吧台支援','bartender':'调酒','cook':'厨师',
         'host':'迎宾','hostess':'迎宾','dishwasher':'洗碗','lifeguard':'救生','attendant':'服务岗'}
_HOURLY = r' *(?:p/|/|per |an? ) *(?:hr|h|hour)\b'
_ASSIGNMENT = r'\b('+'|'.join(_WORK)+r')\b'


def _rates(doc,out,add):
    # Only attribute explicit rates to their own station. Never blend rates
    # or infer the number of hours spent at a second station.
    evidence={}
    before=_ASSIGNMENT+r'(?: period)?(?: pay)?(?: rate| wage)? *(?:(?:is|of|:|=|will be|at) *)?'+_MONEY+_HOURLY
    after=_MONEY+_HOURLY+r' (?:(?:when|as|during|while|for) (?:a |an )?)?'+_ASSIGNMENT
    for pattern,job,amount in [(before,1,2),(after,2,1)]:
        for m in doc.positive(pattern):
            if re.search(r'\b(?:tips?|bonus|up to|including|from|approximately|about|to) *$|[-/] *$',_prefix(m)):
                continue
            if re.match(r' *(?:bonus|in tips|including tips|tip credit|reimbursement|fee|cost|deduction)\b',doc.body[m.end():]):
                continue
            value=float(m[amount])
            if 0<value<=250:
                evidence.setdefault((_WORK[m[job]],value),set()).update(doc.refs(m))
    train=[(v,p) for (name,v),p in evidence.items() if name=='培训']
    if len(train)==1:
        out['trainingRate']=v=train[0][0]
        add('trainingRate',4,train[0][1],f'培训时薪线索为 {brief.usd(v)}，核对覆盖哪些班次、转入常规工资的日期和培训期小费。')
    elif train:
        add('trainingConflict',4,set().union(*(p for v,p in train)),'出现多个培训时薪。请按培训内容和日期拆分核准，未合并作为单一时薪。')
    stations=[dict(label=name,value=v,pages=sorted(p)) for (name,v),p in evidence.items() if name!='培训']
    if stations and (len(stations)>1 or train or re.search(r'\b(?:when|as|while|during) (?:a |an )?'+_ASSIGNMENT,doc.body)):
        out['otherRates']=stations
        pages={p for item in stations for p in item['pages']}
        rates='、'.join(item['label']+' '+brief.usd(item['value']) for item in stations)
        add('otherRates',9,pages,'工位时薪线索包括'+rates+'。先分清是否适用于本人、各岗工时和小费规则，再按工作周核算。不可把不同工位时薪相加。')


def inspect(text,raw,ctx=None):
    out=dict.fromkeys(['minimumHours','averageAbove','days','daysMax','trainingWeeks','trainingRate','gear','arrivalHotel','payDay','tipDay'])
    out.update(items=[],otherRates=[],trainingShifts=[],arrivalWindow=[],mealPerShift=False,freeMeal=False,housingBonus=False,cleaning=False,tipPool=False)
    doc=_Document(text)
    def add(key,section,pages,message):
        item=dict(key=key,section=section,pages=sorted(set(pages)),message=message)
        if item not in out['items']:
            out['items'].append(item)
    terms=raw.get('terms',[])
    averages=[t for t in terms if t['key']=='hours' and t['basis']=='average']
    if averages and all(t['op']=='>' and t['value']==averages[0]['value'] for t in averages):
        out['averageAbove']=averages[0]['value']
    purchases=[t for t in terms if t['key'] in ('gear','uniform')]
    if purchases and all(t['op']=='=' and t['unit']=='USD' and t['value']==purchases[0]['value'] for t in purchases):
        recurring=(r'\b(?:uniform|supplies|equipment|gear) (?:costs?|fees?) *[:=]? *(?:of |is )?'
                   r'(?:usd *)?\$? *[\d.,]+ *(?:(?:per |/) *(?:week|day|shift)|deposit|refundable|optional|waived)\b')
        if not re.search(recurring,doc.body):
            out['gear']=purchases[0]['value']
            if out['gear']:
                repeat='同额报价暂按一笔。' if len(purchases)>1 else ''
                add('gear',4,[t['page'] for t in purchases],
                    '用品或制服按一次性费用 '+brief.usd(out['gear'])+' 做备款试算。'+repeat+'核实是否自备、分期或可退。')
    elif not purchases and raw.get('fields',{}).get('uniform') is not None:
        out['gear']=raw['fields']['uniform']
    if purchases and out['gear'] is None:
        add('gearConflict',4,[t['page'] for t in purchases],'用品、装备或制服报价有区间、重复或支付性质待核。先核对总额，暂不自动相加。')
    # Generic form checkboxes can list several weights. A role-specific
    # instruction is a separate safety question, never an inferred capacity.
    loads={}
    for page,body in enumerate(doc.pages,1):
        for m in re.finditer(r'\b(?:lift(?:ing)?|carry(?:ing)?|transporting)\b[^.!?;]{0,65}?\b(?:up to |at least )?(\d{1,3}(?: */ *\d{1,3})*) *(?:pounds?|lbs?)\b',body):
            if re.search(r'\b(?:not required to|never|do not|no) *$',body[:m.start()]):
                continue
            ns=tuple(int(x) for x in m[1].split('/'))
            loads.setdefault(ns,[]).append(page)
    if len(loads)>1 or any(len(k)>1 for k in loads):
        desc='，'.join(brief.pages(sorted(set(v)))+' 列 '+ '/'.join(map(str,k))+' 磅' for k,v in loads.items())
        add('lifting',4,[pg for v in loads.values() for pg in v],desc+'。多个重量不能直接当成个人单次要求。请确认楼梯、搬运频次、单人上限及同伴或推车支持。')
    _hours(doc,out,add)
    _training(doc,out,add)
    _housing(doc,out,add)
    _meals(doc,out,add)
    _arrival(doc,out,add)
    _tips(doc,out,add)
    _rates(doc,out,add)
    excluded=(ctx or {}).get('excludeSignals',[])
    if excluded:
        removed={item['key'] for item in out['items']
                 if _line(item) in excluded or item['message'] in excluded}
        if 'days' in removed:
            removed.add('daysMax')
        if 'mealPerShift' in removed:
            removed.add('freeMeal')
        if 'minimumHours' in removed:
            out['averageAbove']=None
        for k in removed & out.keys():
            out[k]=False if type(out[k]) is bool else [] if isinstance(out[k],list) else None
        out['items']=[item for item in out['items'] if item['key'] not in removed]
    return out


def _line(item):
    return brief.pages(item['pages'])+' · '+item['message']


def integrate(report,result,ctx):
    report['narrative']=result
    sections=[None]+report['sections']
    for item in result['items']:
        msg=_line(item)
        if msg not in ctx.get('excludeSignals',[]):
            sections[item['section']]['lines'].append(msg)
    if ctx.get('questions'):
        return
    questions=sections[14]['rows']
    if result['minimumHours'] and questions[0][0]=='人事与薪资' and '小费分池' not in questions[0][1]:
        h=result['minimumHours']
        questions[0]=['人事与薪资',f'每周至少 {h:g} 小时是否含培训周和淡周？若实际排少了怎样处理？培训的时薪、小费、扣款及首薪日是什么？',
                      f'Does the {h:g}-hour weekly minimum apply during training and slow weeks? What happens if I get fewer hours? How are training, tips and deductions handled, and when is the first payday?']
    if (result['housingBonus'] or any(t['key']=='limitedBonus' for t in result['items'])) and questions[2][0] not in ('项目 Sponsor','住宿与薪资负责人'):
        questions[2]=['住宿与薪资负责人','房费返还的期限、绩效标准、计算上限和支付日是什么？清洁费与押金如何分开结算？',
                          'What are the service dates, performance criteria, cap and payment date for housing reimbursement? How are cleaning fees and the deposit settled separately?']
    if questions[0][0]=='人事与薪资' and result['tipDay'] and result['payDay'] and result['tipDay']!=result['payDay']:
        questions[0]=['薪资负责人','小费与工资日期不同，分别覆盖哪几天？培训期和离职后怎样领取最后一笔？',
                          'Which dates does each tip payout and paycheck cover? How are training shifts and final payouts handled after departure?']
