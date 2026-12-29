"""Extract hiring limits and check contradictory availability across pages."""
import re


def observe(lines, page, put):
    text=' '.join(lines).lower()
    for m in re.finditer(r'\b(?:participants?|employees?|applicants?|candidates?|staff|you) (?:must|need to|have to) be (?:at least )?(\d{2})\s*(?:\+|years? (?:of age|old)|or older)',text):
        if 14<=int(m[1])<=65:
            put('minimumAge',int(m[1]),page)
    for m in re.finditer(r'\b(?:average a minimum of|average at least|minimum average of)\s+(\d{1,3}(?:\.\d+)?)\s*(?:hours?|hrs?) (?:per|a|each) week\b',text):
        if 0<float(m[1])<=168 and not re.search(r'not |never |no ',text[max(0,m.start()-10):m.start()]):
            put('seasonAverageMinimum',float(m[1]),page)
    for m in re.finditer(r'\bovertime (?:is |may be |will be )?(often |sometimes |usually |occasionally |generally )?(not |never )?(?:available|offered|allowed)\b(?!\s*[:?])',text):
        if not re.search(r'no |if |whether ',text[max(0,m.start()-8):m.start()]):
            put('overtimeAvailable',not bool(m[2]),page)


def field(label,value,page,put):
    low=value.lower()
    if label in ('minimum age','age minimum','minimum age required','minimum age requirement','age requirement','required age'):
        m=re.fullmatch(r'(?:at least )?(\d{2})(?:\+| years? old| or older)?[.]?',low)
        if m and 14<=int(m[1])<=65:
            put('minimumAge',int(m[1]),page)
    if label in ('overtime available','overtime offered','overtime allowed','is overtime available') and re.fullmatch(r'(yes|no)\.?',low):
        put('overtimeAvailable',low.startswith('yes'),page)
    if label in ('overtime rate','overtime pay rate','hourly overtime rate'):
        m=re.fullmatch(r'(?:usd\s*)?\$?\s*(\d{1,3}(?:\.\d{1,2})?)(?:\s*(?:per |/)(?:hr|hour))?',low)
        if m and float(m[1])>=5:
            put('overtimeRate',float(m[1]),page)


def conflicts(candidates,warn):
    names={'minimumAge':'最低年龄','seasonAverageMinimum':'全季平均工时下限','overtimeRate':'加班时薪','overtimeAvailable':'加班机会'}
    for key,name in names.items():
        choices=candidates.get(key,{})
        if len(choices)<2:
            continue
        details=[]
        for value,pages in choices.items():
            label=('有可能' if value else '无') if key=='overtimeAvailable' else str(value)
            details.append('第 '+'、'.join(map(str,sorted(pages)))+' 页写'+label)
        advice='未计入加班收入，核对实际排班和计薪方式。' if key.startswith('overtime') else '请先书面核对。'
        warn('conflict_'+key,name+'有冲突，'+'，'.join(details)+'。'+advice,set().union(*choices.values()))


def work_checks(text,raw):
    """Flag task-specific exclusions for sponsor verification, never infer approval."""
    from duties import extract,status
    _,body=extract(text.split('\f'))
    equipment=(
        (r'chain[- ]?saws?', '链锯'),
        (r'circular saws?|band saws?|reciprocating saws?|wood chippers?|abrasive cutting discs?', '动力锯、切割设备或碎木机'),
        (r'fork[- ]?lifts?|power[- ]driven hoist[s]?', '叉车或动力起重设备'),
        (r'(?:meat|deli) slicers?|meat grinders?|power[- ]driven meat processing machines?', '切肉机或绞肉机'),
        (r'paper balers?|trash compactors?|cardboard balers?', '打包机或压实机'),
    )
    tasks={}
    for page,lines in enumerate(body,1):
        for line in lines:
            for pattern,name in equipment:
                for m in re.finditer(r'\b(?:'+pattern+r')\b',line):
                    prefix=line[:m.start()]
                    action=re.search(r'\b(?:operat(?:e|es|ing|ion of)|clean(?:ing)?|servic(?:e|ing)|repair(?:ing)?|use|using|maintain(?:ing)?|work with|assist with|handl(?:e|ing)|load(?:ing)?|unload(?:ing)?)\b[^;.!?]{0,110}$',prefix)
                    if not action and not re.match(r'\s+(?:operator|operation|maintenance|use)\b',line[m.end():]):
                        continue
                    if (status(line,m.start())=='excluded' or action and status(line,action.start())=='excluded'
                        or re.search(r'\b(?:not required|prohibited|not allowed|forbidden)\b',line[m.end():])):
                        continue
                    tasks.setdefault(name,set()).add(page)
            driving=re.search(r'\b(?:drive|driving|operate|operating|reposition|repositioning|park(?= (?:the |a |our |company |guest ))|parking(?= (?:the |a |our |company |guest ))|move|moving) (?:an? |the |company |our |guest |shuttle |motor |delivery )*(?:golf (?:carts?|cars?)|motorized carts?|trucks?|vans?|buses|bus|shuttles?|cars?|boats?|vehicles?)\b',line)
            if driving and status(line,driving.start())!='excluded' and not re.search(r'personal|to work|to the (?:site|job)|commut|your own|as a passenger',line):
                tasks.setdefault('车辆或船舶移动（先核实是否本人驾驶及是否须驾照）',set()).add(page)
    for name,pages in tasks.items():
        raw['issues'].insert(0,dict(code='task_review',pages=sorted(pages),
            message='职责涉及'+name+'，可能触及 SWT 禁止安置范围。先暂停接受，向 Sponsor 取得书面审核和适用的修订职责，未核清前不操作。'))


def details(text,raw):
    """Examples from schedules and tip ranges are separate from contractual pay."""
    work_checks(text,raw)
    terms=raw.setdefault('terms',[])
    deposit_parts(text,raw)
    equipment_deposit(text,raw)
    for p,page in enumerate(text.split('\f'),1):
        line=' '.join(page.lower().split())
        def add(key,value,unit,section,message,**extra):
            item=dict(key=key,page=p,unit=unit,section=section,message=message,op='=',basis='conditional',value=value)
            item.update(extra)
            if item not in terms:
                terms.append(item)
        city=raw.get('fields',{}).get('city')
        if city:
            for match in re.finditer(r'\b(?i:social security office|orientation|check[- ]?in)\b[^.]{0,85}\barrival (?:in|to) ([A-Z][A-Za-z-]*(?: [A-Z][A-Za-z-]*){0,3})[.!\n]',page):
                if match[1].casefold()!=city.casefold() and match[1].lower() not in ('us','usa','the united states','america','united states'):
                    raw['issues'].append(dict(code='arrival_city',pages=[p],message='报到或社保指引中的抵达城市与工作城市不同。可能是中转或旧模板，订票前向项目方核对。'))
                    break
        for m in re.finditer(r'\b(?:you|employees|participants|staff) (?:will |can expect to )?average (\d{1,3}) (?:hours?|hrs?) (?:per|a|each) week\b',line):
            avg=int(m[1])
            if 0<avg<=168:
                add('statedAverage',avg,'h/week',5,f'正文写平均每周 {avg} 小时。核对统计期间及实际带薪时间，不能当作单周保底。')
                bounds=[t for t in terms if t['key']=='hours' and t['basis'] in ('average','estimated') and
                        (t['op']=='=' and t['value']!=avg or t['op'] in ('>','<') and t['value']==avg)]
                if bounds:
                    raw['issues'].append(dict(code='average_mismatch',pages=sorted({p,*[t['page'] for t in bounds]}),
                        message=f'正文平均 {avg} 小时与工时栏口径不同，核实实际付薪、淡周与统计周期。'))
        for m in re.finditer(r'\b([1-7]) days? (?:per |a |each |/)week\s*[,;x×·-]?\s*(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2}) hours? (?:per |a |each |/)day\b',line):
            days,low,high=map(int,m.groups())
            if 0<low<=high<=24 and not re.search('(?:not |up to |to |[-–])$',line[:m.start()]):
                add('scheduleRange',low*days,'h/week',5,f'典型班表按 {days} 天 × 每天 {low}–{high} 小时折合 {days*low}–{days*high} 小时。休息和临时调班会影响付薪，不能据此增加预算。',op='range',high=days*high)
        for m in re.finditer(r'\b(\d{1,2}(?:\.\d+)?)\s*(?:hrs?|hours?)\s*(?:per|a|each|/)\s*day\s*[,;x×·-]?\s*(\d)\s*days?\s*(?:per|a|each|/)\s*week\b',line):
            length,days=float(m[1]),int(m[2])
            if not (0<length<=24 and 1<=days<=7) or re.search(r'[-–\d.]$|up to $|not $|to $',line[:m.start()]):
                continue
            add('schedule',length*days,'h/week',5,f'班表示例 {length:g} 小时 × {days} 天 = {length*days:g} 小时。须核对无薪休息、排班变动及培训，不能当固定工时。')
        for m in re.finditer(r'\btips?\b[^.$\d]{0,42}\$(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*\$?(\d+(?:\.\d+)?)(?: dollars?)?\s*(?:per |an |/)(?:hour|hr|h)\b',line):
            a,b=float(m[1]),float(m[2])
            if 0<=a<=b<=100 and not re.search(r'no |without ',line[max(0,m.start()-8):m.start()]):
                add('tipRange',a,'USD/hour',9,f'文件小费示意每小时 {a:g}–{b:g} 美元，受客流、分配和班次影响，未计入基础工资。',high=b,op='range')
        for m in re.finditer(r'\b(?:rotat(?:e|ing)|split (?:their |your )?(?:time|shifts?)|work|transfer|travel) (?:between|at|across|among) (?:the |our )?(?:two|different|multiple|both|several|all|\d+) (?:work ?sites|stores|locations|shops|branches|properties|outlets)\b',line):
            if not re.search(r'\b(?:not|never|cannot|no|guests|tourists|customers)\b[^.]{0,50}$',line[:m.start()]):
                raw['issues'].append(dict(code='multiple_sites',pages=[p],message='材料提及多个工作点或轮换。分别核实每处地址、职责、班次间交通和计薪，交 Sponsor 核对实际工作地点。'))
                add('locations',None,'unknown',7,'可能跨工作点排班。分别按住处到各点、班中转场和收工返程核对时间，不能只查一个地点。')
                break
        if re.search(r'(?:move out|leave|vacate|refus\w*|not to move into)[^.]{0,115}(?:housing|dorm|accommodation)[^.]{0,85}(?:required to resign|terminat\w*|lose (?:your|their) job)',line):
            raw['issues'].append(dict(code='housing_job',pages=[p],message='拒住或提前搬离可能影响工作资格。签约前核实住宿绑定、解约、转岗和搬离期限。'))
        if re.search(r'(?:not (?:be )?eligible for (?:a )?refund of (?:(?:the|their|your) )?(?:housing |security )?deposit|forfeit (?:the|your|their) (?:housing |security )?deposit|deposit (?:will not be refunded|will be forfeited)|(?:not be|won[’\']t be|cannot be) refunded (?:your |the |their )?(?:housing |security )?deposit)',line):
            add('refundRisk',None,'unknown',6,'文件列有不退押金情形，核对提前离职、搬离、损坏等条件及押金总额。')
        if re.search(r'deposit[^.]{0,95}(?:returned|refunded)[^.]{0,85}(?:if|provided|subject to)[^.]{0,65}(?:clean|damage)',line):
            add('refundCondition',None,'unknown',6,'退押金附清洁或无损条件。入住、退宿时保留检查记录，核实季末与提前离职的退款规则。')
        if re.search(r'(?:uniform|supplies|equipment)[^.]{0,170}(?:over|from|across|in) (?:the )?(?:first )?(?:several|multiple|a few|two|three|four|\d+) (?:paychecks?|pay checks?|pay periods?)',line):
            add('installments',None,'unknown',9,'制服或用品费提及分次扣款，需确认各期金额。不能将其当作房租代扣。')


def equipment_deposit(text,raw):
    """Track an explicit uniform/gear deposit apart from housing and purchases."""
    from terms import CUR,NUM
    gear = r'\b(?:uniforms?|equipment|work gear|tools?|protective gear)\b'
    dep = r'(?:security |damage )?deposit\b'
    label = rf'(?:{gear} (?:security |damage |refundable )?deposit\b|{dep} for (?:the |your |a |an )?{gear})'
    price = CUR+'('+NUM+')'
    patterns = (price+r' (?:(?:fully |partially |non[- ]?)?refundable )?'+label,
                label+r' *(?:(?:of|is|will be|amount|due|required|refundable) *)*[:=-]? *'+price,
                dep+r' (?:of |is )?'+price+r' for (?:the |your |a |an )?'+gear)
    hits, pages, ambiguous, refundable, separate = set(), set(), False, set(), False
    for page,body in enumerate(text.lower().split('\f'),1):
        for clause in re.split(r'(?<=[.!?;])\s+|\n(?=[ \t]*(?:housing|security deposit|rent|pay notes|uniform|equipment)\b)',body):
            line = ' '.join(clause.split())
            if not re.search(gear,line) or not re.search(r'\bdeposit\b',line):
                if re.search(r'\b(?:housing|security|rental) deposit\b',line) and re.search(price,line):
                    separate = True
                continue
            if re.search(r'\b(?:no (?:uniform |equipment )?deposit|not required|waived|no deposit required)\b',line):
                continue
            match = next((m for pattern in patterns if (m:=re.search(pattern,line))),None)
            if not match and not re.search(label,line):
                if re.search(r'\b(?:both|combined|housing and|and housing)\b',line):
                    ambiguous = True
                    pages.add(page)
                continue
            pages.add(page)
            if (not match or len(re.findall(price,line))!=1 or
                    re.search(r'\b(?:housing|rent|accommodation|dorm|same|single|combined|included|includes|part of|up to|about|approximately|may|optional|per week|per paycheck|each|between)\b|[-–] *\$?\d',line)):
                ambiguous = True
                continue
            value = float(match[1].replace(',',''))
            if value > 0:
                hits.add(('uniform' if 'uniform' in line else 'equipment',value))
            if re.search(r'\b(?:non[- ]?refundable|not (?:be )?refund\w*|partially refundable)\b',line):
                refundable.add(False)
            elif re.search(r'\b(?:refundable|will be refunded|will be returned)\b',line):
                refundable.add(True)
    if not pages:
        return
    message = '制服或装备押金可能与其他费用合并或金额不明，先核实是否另付，暂不重复计入。'
    if len(hits)==1 and not ambiguous:
        _,amount = hits.pop()
        housing = raw.get('fields',{}).get('deposit')
        housing_pages = set(raw.get('evidence',{}).get('deposit',[]))
        if amount!=housing or housing_pages-pages or separate:
            raw['equipmentDeposit'] = dict(amount=amount,pages=sorted(pages),
                                           refundable=True if refundable=={True} else None)
            message = f'制服或装备押金 {amount:g} 美元，和住宿押金分开核算。确认扣款日、归还条件及退款日期，未将退款提前入账。'
    raw.setdefault('issues',[]).append(dict(code='equipment_deposit',pages=sorted(pages),message=message))


def _cleaning_fees(text,total):
    """Only count fixed deductions tied to the housing deposit, once per amount."""
    from terms import CUR, NUM
    money=CUR+'('+NUM+')'
    dep=r'\b(?:(?:housing|room|rental|security|damage) ){0,2}deposit\b'
    fee=r'(?:(?:non[- ]?refundable|fixed|mandatory) )?cleaning (?:fee|charge)\b'
    amount=rf'(?:(?:a|an|the) )?(?:non[- ]?refundable )?(?:{money} (?:usd )?{fee}|{fee} of {money})'
    direct=re.compile(rf'{dep} (?:is |will be |shall be )?(?:refunded|returned) *,? *(?:minus|less) {amount}|'
                      rf'{amount} (?:is |will be |shall be )?(?:taken|deducted|withheld|subtracted) (?:out of|from) (?:your |the |this )?{dep}')
    linked=re.compile(rf'^{money} (?:usd )?of this (?:fee|amount) (?:is |will be |shall be )?'
                      rf'(?:non[- ]?refundable|not refundable) (?:as|for) (?:a |the )?{fee}')
    uncertain=(r'\b(?:if|unless|when|may|might|could|can|optional|possible|depending|depends|vary|variable|'
               r'estimated|approximately|about|up to|from as little as|between|minimum|maximum|per week|per day|'
               r'as needed|as necessary|subject to|waived|separate\w*|extra|additional|no|not deducted|not refunded|not required)\b|'
               r'\d\s*(?:-|–|to)\s*\$?\d')
    other=r'\b(?:uniform|equipment|key|bike|locker|direct|pet|tool|vehicle|gear)\b'
    options=len(re.findall(r'\b(?:(?:accomm?odation|housing|room|lodging) )?option\b *(?:[:#]|\d+\b|[a-z]\b)',text.lower()))
    fixed, ignored, covered, full=set(), set(), set(), set()
    bill=0
    for p,body in enumerate(text.lower().split('\f'),1):
        previous=False
        for sentence in re.split(r'(?<=[.!?;])\s+|(?<=:)[ \t]*\n|\n(?=[ \t]*(?:option|accomm?odation option)\b)',body):
            line=' '.join(sentence.split())
            if not line:
                continue
            match=direct.search(line) or (linked.search(line) if previous else None)
            previous=False
            if re.search(other,line):
                continue
            if re.search(dep,line):
                if re.search(r'\b(?:fully refundable|refunded in full|returned in full|no cleaning fee)\b',line):
                    full.add(p)
                prices=re.findall(money,line)
                if len(prices)==1 and float(prices[0].replace(',',''))==total and not re.search(
                        r'\b(?:rent|fee|charge|penalty|cleaning|withheld from|refunded|returned)\b',line):
                    bill+=1
                    previous=True
            if not re.search(fee,line):
                continue
            if re.search(uncertain,line):
                # A broad single-line "includes" match from the initial reader
                # cannot turn a contingent cleaning charge into a fixed loss.
                for m in re.finditer(amount,line):
                    ignored.add((p,float(next(v for v in m.groups() if v).replace(',',''))))
                for m in re.finditer(money+r' (?:usd )?(?:of|from) (?:the |your |this )?'+dep,line):
                    ignored.add((p,float(m[1].replace(',',''))))
            elif match:
                fixed.add((p,float(next(v for v in match.groups() if v).replace(',',''))))
                covered.add(bill)
    # Some PDFs place both room headings after their descriptions. Require
    # a matching clause for each room, rather than applying one room's fee to all.
    mixed=bool(fixed and (full or (options>1 and len(covered)<options)))
    return fixed, ignored, full, mixed


def deposit_parts(text,raw):
    """Reconcile components only against one identified deposit, never gross up a fee."""
    from terms import CUR,NUM
    terms=raw['terms']
    total=raw.get('fields',{}).get('deposit')
    if not total:
        return
    fixed, ignored, full, mixed=_cleaning_fees(text,total)
    parts={'fee':{v for _,v in fixed},'refund':set()}
    pages=set(raw.get('evidence',{}).get('deposit',[])) | {p for p,_ in fixed} | full
    for t in terms:
        source=(t['page'],t.get('value'))
        if t['key']=='fees' and t['basis']=='included_fee' and source in ignored:
            t.update(basis='unknown',message=f"清洁费 {t['value']:g} 美元可能附条件，须核实是否从押金内扣。")
        if t['key']=='fees' and t['basis']=='separate' and source in fixed and not mixed:
            t.update(basis='included_fee',message=f"清洁费 {t['value']:g} 美元从押金内扣，不另计。")
        if t['basis']=='included_fee' and t['op']=='=':
            parts['fee'].add(t['value'])
            pages.add(t['page'])
        if t['key']=='deposit' and t['basis']=='nonrefundable' and t['value']==total:
            parts['fee'].add(total)
            pages.add(t['page'])
    for p,page in enumerate(text.split('\f'),1):
        line=' '.join(page.lower().split())
        for m in re.finditer(CUR+'('+NUM+r') (?:usd )?(?:of|from) (?:the |your |this )?(?:(?:housing|security|rental) )?deposit (?=(.{1,80}))',line):
            phrase=re.split(r'[\$.;]',m[2])[0]
            value=float(m[1].replace(',',''))
            if (p,value) in ignored:
                continue
            if re.match(r'(?:(?:is|will be|shall be) )?(?:(?:a |an )?non[- ]?refundable|not refundable)',phrase):
                parts['fee'].add(value)
            elif re.match(r'(?:(?:is|will be|may be|shall be|can be) )?(?:refund(?:able|ed)|returned)',phrase):
                parts['refund'].add(value)
            else:
                continue
            pages.add(p)
    details = raw.get('contractFacts',{})
    admin = details.get('depositAdminFee')
    conditional = details.get('depositConditionalFee')
    if admin is not None:
        parts['fee'].add(admin)
    if details.get('depositRefund') is not None:
        parts['refund'].add(details['depositRefund'])
    if not any(parts.values()):
        return
    fee=next(iter(parts['fee']),None)
    refund=next(iter(parts['refund']),None)
    if (mixed or any(len(v)>1 for v in parts.values()) or max(fee or 0,refund or 0)>total or
        (fee is not None and refund is not None and round(fee+refund+(conditional or 0),2)!=total)):
        raw['issues'].append(dict(code='deposit_breakdown',pages=sorted(pages),
            message='押金内扣费、退款与总额未对平。分开核实，不把费用再扣一次。'))
        raw['depositTerms']=dict(total=total,conflict=True,pages=sorted(pages))
        return
    cap=refund if refund is not None else round(total-fee,2)
    raw['depositTerms']=dict(total=total,nonrefundable=fee,refundCap=cap,pages=sorted(pages),conflict=False)
    if conditional is not None:
        raw['depositTerms']['conditionalFee'] = conditional
    msg=f'押金共 {total:g} 美元。'
    if fee is not None:
        msg+=f'内含不退部分 {fee:g} 美元，不再另扣。'
    if conditional is not None:
        msg+=f'另有附条件内扣 {conditional:g} 美元，条件不适用时的退款金额需另问。'
    msg+=f'按已列条款至多退 {cap:g} 美元，须核实履约条件及退款日期。'
    raw['issues'].append(dict(code='deposit_limit',pages=sorted(pages),message=msg))
