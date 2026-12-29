"""Identify duties from actions rather than venue names. Emit only controlled labels and page numbers."""
from collections import defaultdict
import re
import unicodedata

# Group, local label, phrase for the supervisor question, activity pattern.
# A duty must be expressed as an action or appear in an explicit assignment list.
TASKS = (
    ('welcome', '迎宾与接待', 'welcoming visitors',
     r'(?:greet|welcom(?:e|ing)|receive|greeting|meet and greet)(?:s)? (?:and (?:welcome|assist|seat) )?(?:all |incoming |our |arriving )?(?:guests?|visitors?|customers?|patrons?|clients?)\b'),
    ('advice', '协助选购', 'helping customers select products',
     r'(?:assist|help|advise|guide)(?:ing)? (?:with )?(?:guest|client|customer)s? (?:with |in |on )?(?:their )?(?:product |menu |gift )?(?:selections?|choos(?:e|ing)|select(?:ing)?|pick(?:ing)? out)|(?:recommend|suggest|explain|describe)(?:ing)? (?:our |the )?(?:products?|flavors?|ingredients?|menu items|options|pairings?)'),
    ('demo', '试用、试饮或产品演示', 'assisting with samples or demonstrations',
     r'(?:assist(?:ing)?|help(?:ing)?|give|offer|conduct|run|lead|host|prepare|provide|manage|organize|set up|distribute|hand out|present)\b[^.;]{0,58}\b(?:tastings?|samples?|product trials?|(?:product |equipment |food |live |cooking )demo(?:nstration)?s?)|(?:demonstrate|demonstrating|show) (?:how to use |the use of |our |the )?(?:products?|equipment|items?|devices?|appliances?)'),
    ('alcohol', '酒类供应或销售', 'serving or selling alcoholic drinks',
     r'(?:pour|sell|dispense|serve|serving|mix|prepare|deliver)(?:ing)? (?:glasses of |bottles of |samples of |draft |craft )?(?:beer|wine|liquor|spirits|cocktails|alcohol(?:ic (?:drinks|beverages))?)\b'),
    ('complaints', '处理客诉', 'handling complaints',
     r'(?:handle|address|resolve|respond to|manage|deal with|report|escalate)(?:s|ing)?\b[^.;]{0,30}\b(?:complaints?|guest concerns|customer concerns|guest challenges|customer issues)'),
    ('shoot', '拍摄游客或活动', 'taking photos',
     r'(?:take|taking|capture|capturing|shoot(?:ing)?)\s+(?:(?:souvenir|guest|action|group|digital|event)\s+){0,2}(?:photo(?:graph)?s?|pictures?|portraits?|images?)\b|photograph(?:ing)? (?:tourists?|guests?|visitors?|families|customers?)|operate (?:a |the )?(?:camera|photography equipment)'),
    ('print', '制作或交付照片', 'preparing prints',
     r'(?:edit|print|process|download|package|prepare|retouch)(?:ing)?\b[^.;]{0,35}\b(?:photo(?:graph)?s?|images?|pictures?)\b|photo (?:preparation|printing|editing)'),
    ('sales', '推介销售', 'selling to guests',
     r'(?:sell(?:ing)?|upsell(?:ing)?|promote|offer(?:ing)?|present)\b[^.;]{0,46}\b(?:packages?|merchandise|products?|services|photos?|pictures?|prints?|souvenirs?|tickets?|upgrades?|passes|memberships?|add-ons?|tours?)|(?:make|making|drive|meet)\s+(?:daily )?sales\b|sales (?:targets?|quotas?|goals?)|(?:no|not responsible for|do not handle|may handle) sales\b'),
    ('cashier', '收银与结算', 'processing payments',
     r'(?:operat(?:e|ing)|use|using|run|manage|work|balance|count)\s+(?:at |on )?(?:(?:a|the|an|our|your) )?(?:cash register|till\b|pos\b|checkout\b|point.of.sale)|cash handling|handl(?:e|ing) (?:customer )?(?:cash|payments?|transactions?)|(?:collect|accept|process|ring up|take)(?:ing)?\s+(?:customer |guest |cash |credit card |all )?(?:payments?|transactions?|fees|sales)|(?:complete|process|finalize|record|ring up) sales\b|(?:with|through|using|via) (?:the (?:use|help) of )?(?:a |the )?(?:cash register|pos system)|enter sales into pos|(?:no|not required to do) (?:cashier(?:ing)?|cash handling)'),
    ('stock', '库存管理或补货', 'stocking merchandise',
     r'(?:re-?)?stock(?:ing)? (?:the )?(?:shelves|displays?|merchandise|inventory|products?)|(?:assist(?:ing)? with|help with|take|track|count|manage|monitor|replenish|update|maintain|check|organize|rotate|audit) (?:the |store |daily |product )?(?:stock|inventory)\b'),
    ('front', '前台接待与预订', 'reception and reservations',
     r'(?:check(?:ing)?|register(?:s|ing)?) (?:in |out )?(?:hotel )?guests?\b|(?:make|book|process|handling|handle|taking|take|manage|confirm) (?:hotel |room |guest |phone )?(?:reservations?|bookings?)|check[ -]in.{0,8}check[ -]out|reconcile guest folios'),
    ('phone', '接听电话', 'handling calls',
     r'(?:answer(?:ing)?|take|transfer|handle) (?:the |incoming |guest |customer |all )?(?:telephones?|phones?)(?: calls?)?|answer(?:ing)? (?:incoming )?calls|wake[ -]?up calls'),
    ('linen', '布草与洗衣', 'laundry and linens',
     r'(?:collect|chang(?:e|ing)|clean|strip|pick(?:s|ing)? up|wash|fold|deliver|sort|dry|transport|replace|load)(?:s|ing)?\b[^.;]{0,36}\b(?:linens?|laundry|bedding|sheets?|towels?)\b|operate (?:the )?(?:washers?|dryers?|laundry machines?)'),
    ('rooms', '客房与公共区清洁', 'housekeeping',
     r'(?:clean|sanitize|service|inspect|turn over|vacuum)(?:s|ing)? (?:the |all |assigned )?(?:guest ?rooms?|rooms?|bathrooms?|public areas?|restrooms?|toilets?|cabins?)|make (?:the |guest )?beds|(?:remove|empty|take out) (?:the )?(?:garbage|trash)|trash removal'),
    ('clean', '工作区或设备清洁', 'cleaning the work area or equipment',
     r'(?:maintain|ensure|maintaining|ensure the|responsible for)\s+(?:a )?(?:cleanliness|clean (?:and (?:safe|sanitary|organized|tidy) )?(?:work ?(?:station|area|space)|environment|counter|appearance of the store))|(?:clean|sanitize|disinfect|wipe down|sweep|mop|scrub|tidy)(?:ing)? (?:the |all |assigned |your )?(?:floors?|equipment|tables?|counters?|shelves|displays?|store|shop|surfaces?|tools|stations?|work ?(?:areas?|stations?|spaces?)|machines?|kitchen)|(?:property|grounds|site) clean[ -]?up|(?:remove|clear) (?:trash|debris|litter)|keep (?:the |all |your )?(?:areas?|work ?areas?|equipment|stations?|counters?|shop|store|floor) clean'),
    ('service', '餐饮服务或收台', 'taking and serving orders',
     r'(?:take|taking|place|deliver|serve) (?:customer |guest |food |drink |meal )?orders|(?:serve|serving|run|deliver|bring) (?:meals|food|drinks?|beverages|plates)|(?:clear|bus|reset)(?:sing|ing)? (?:the |used |dirty )?(?:tables|dishes|plates)|(?:serve|work) (?:at |during )?(?:weddings?|banquets?|receptions?)\b'),
    ('kitchen', '备餐与烹饪', 'food preparation',
     r'(?:prep(?:are|aring)?|cook|portion|assemble|grill|slice|chop|bake)(?:ing)? (?:the |hot |cold |fresh )?(?:food|meals?|sandwiches?|vegetables|burgers|bread|pastries|pizzas?|ingredients|menu items)|food prep(?:aration)?\b'),
    ('dish', '清洗餐具', 'dishwashing',
     r'(?:wash|clean|sanitize|stack)(?:ing)? (?:the )?(?:dishes|pots|pans|utensils|tableware|kitchenware)|operate (?:a |the )?dishwash(?:er|ing machine)'),
    ('cafe', '调制饮品', 'making drinks',
     r'(?:brew|prepare|make|mix|pour)(?:ing)? (?:hot |cold |specialty )?(?:coffee|espresso|drinks?|beverages|smoothies|cocktails)|operate (?:the |an )?espresso machine'),
    ('ticket', '售验票或入场', 'ticketing and admission',
     r'(?:sell|scan|check|issue|take|collect|validate|verify|redeem)(?:ing)? (?:admission |guest |entry |season |ride |event )?(?:tickets?|passes|wristbands?)|(?:process|handle|manage) admissions'),
    ('ride', '游乐设备与乘客引导', 'ride operations',
     r'(?:operate|operating|dispatch|monitor|inspect|start|stop|test) (?:the |a |amusement |assigned )?(?:rides?|attractions?|roller coasters?|go[ -]?karts?|slides?|zip[ -]?lines?)\b|(?:check|secure|fasten|inspect) (?:guest |safety )?(?:restraints?|seat ?belts)|(?:load|unload) (?:ride )?passengers'),
    ('rescue', '水域安全与监护', 'water supervision and rescue',
     r'(?:enforce|monitor)(?: and enforce)? (?:the )?(?:pool|waterpark|water park|water safety) rules|(?:monitor|watch|supervise|scan)(?:ing)? (?:the |all )?(?:swimmers|pools?|bathing areas?|water safety|swimming areas?)|(?:perform|provide|conduct) (?:water |aquatic )?rescues|(?:rescue|rescuing) (?:swimmers|guests|patrons)'),
    ('rental', '租借与归还设备', 'equipment rentals',
     r'(?:rent(?:ing)?(?: out)?|issue|return|fit|check out|hand out) (?:the )?equipment|(?:rent(?:ing)?(?: out)?|issue|return|fit|distribute|check out|hand out|inspect|clean|repair) (?:rental |the |sports? )?(?:bikes?|bicycles?|kayaks?|canoes?|paddle ?boards?|rental equipment|golf carts?|helmets?|life jackets?|skis|boats?)|(?:handle|process|coordinate|manage|check in) (?:rental |[a-z]+ )?(?:rentals?|rental returns?)'),
    ('dock', '码头与船艇服务', 'dock operations',
     r'(?:launch|tie up|moor|load|unload|fuel|dock|secure)(?:ing)? (?:the |rental |guest )?(?:boats?|vessels?|canoes?|kayaks?|rafts?|pontoons?)|(?:assist|help) (?:guests|passengers|customers) (?:with |in )?(?:boarding|embarking|launching)|handle (?:dock lines?|boats?)'),
    ('guide', '导览与解说', 'giving tours',
     r'(?:lead|conduct|give|host|deliver|provide)(?:ing)? (?:daily |guided |group |walking |educational |nature |museum |cave |historic |historical )*(?:tours?|talks?|demonstrations?|presentations?)|(?:guide|escort)(?:ing)? (?:guests|visitors|groups|tourists) (?:through|on|around)|(?:explain|interpret) (?:the )?(?:exhibits?|history|displays?|artifacts?)'),
    ('recreation', '活动组织与带领', 'leading activities',
     r'(?:plan|lead|host|run|organize|supervise|coordinate|facilitate|conduct)(?:ning|ing)? (?:daily |guest |group |team |recreational |social |outdoor |family |evening |sports? )*(?:activities|games|events|crafts|tournaments|competitions|programs)|(?:set up|supervise) game booths?|supervise events?'),
    ('games', '游戏摊位与奖品', 'running game booths',
     r'(?:operate|run|host|explain) (?:a |the |carnival |arcade |midway )?(?:games?|game booths?|game rules|rules of the game)|(?:award|redeem|distribute|hand out|give out) (?:tickets for )?prizes'),
    ('event', '活动布场或撤场', 'event setup and cleanup',
     r'(?:prepare|arrange|reset|set ?up|break ?down|take ?down|tear ?down|clean ?up|clear|decorate) (?:the |for |after |before )?(?:outdoor |indoor |special |meeting |banquet |function |conference |event |wedding )?(?:spaces? for|events?|weddings?|receptions?|functions?|banquets?|conferences?|ceremonies|halls?|venues?|meeting rooms?|tables and chairs)|(?:banquet|wedding|conference|event|reception|function|ceremony|meeting room) (?:set[ -]?up|break[ -]?down|take[ -]?down|tear[ -]?down|clean[ -]?up|preparation)'),
    ('grounds', '绿化与场地维护', 'grounds maintenance',
     r'(?:mow|trim|cut|water|plant|weed|maintain)(?:ing)? (?:the )?(?:lawns?|grass|gardens?|flower beds?|grounds|trees|plants|shrubs|landscaping)|(?:clean|maintain) (?:campsites?|trails?)'),
    ('facility', '设施保养与修缮', 'facilities maintenance',
     r'(?:maintenance|repairs?) (?:of|on|to) (?:the |all )?(?:hot tubs?|pools?|fences?|signs?|buildings?|decks?|cabins?|outdoor structures?|facilities|paths?|pathways?)|(?:property|building|facilit(?:y|ies)|pool|hot tub|general|routine) maintenance|(?:maintenance|repair) (?:work|projects?)|(?:maintain|repair|fix|inspect|service|paint|stain|pressure wash) (?:the |outdoor |guest )?(?:buildings?|furniture|decks?|patios?|fences?|signs?|pools?|hot tubs?|facilities|structures?|plumbing|fixtures?|cabins?)'),
    ('equipment', '工具或设备保养', 'equipment upkeep',
     r'(?:maintain|service|repair|inspect|organize|store|care for) (?:the |our |all |and organize |landscaping |maintenance |rental |cleaning |power )?(?:equipment|tools?|machines?|machinery|mowers?|lawn ?mowers?|trimmers?|generators?|pumps?)|(?:equipment|tool|machinery|machine) (?:upkeep|maintenance|repairs?)'),
    ('moving', '物资或设备搬运', 'moving equipment or supplies',
     r'(?:load|unload|carry|transport|move|deliver|haul|lift|stack)(?:ing)? (?:the |heavy |incoming |bulk |outdoor |event |office )?(?:supplies|equipment|furniture|boxes|materials?|deliveries|goods|shipments|tables|chairs|crates)|(?:loading|unloading|transport|movement) of (?:tools|supplies|equipment|materials)'),
    ('vehicle', '车辆清洁或保养', 'vehicle upkeep',
     r'(?:vehicle|cart|truck|van|car) (?:maintenance|cleaning|washing|repairs?)|(?:wash|maintain|clean|service|repair)(?:ing)? (?:the |company |guest |rental )?(?:vehicles?|cars?|trucks?|vans?|golf carts?)'),
    ('animal', '动物照料与清理', 'animal care',
     r'(?:feed|groom|saddle|brush|exercise|lead|care for|handle|walk)(?:ing)? (?:the |our )?(?:horses?|ponies|dogs?|pets?|animals?|cattle|livestock|birds?)|(?:clean|muck out)(?:ing)? (?:the )?(?:stalls?|stables?|kennels?|animal enclosures?)'),
    ('luggage', '行李搬运与寄存', 'handling luggage',
     r'(?:handle|store|load|unload|transport|deliver|carry|move|collect)(?:ing)? (?:guest[s’\x27]* |the )?(?:bags?|luggage|suitcases?|baggage)\b'),
    ('parking', '停车与车流引导', 'directing traffic',
     r'(?:park|direct|guide|manage|control)(?:ing)? (?:incoming |outgoing |guest |vehicle |parking )?(?:cars|vehicles|traffic)|collect parking fees|manage (?:the )?parking lot'),
    ('performance', '现场演出与角色互动', 'performing for guests',
     r'(?:perform|dance|act|appear) (?:in |as )?(?:a |the |live |costumed )?(?:shows?|parades?|mascot|character)|wear (?:a |the )?(?:mascot|character) costume|(?:apply|paint) (?:face paint|temporary tattoos|henna|faces)'),
    ('foodcraft', '现场食品制作', 'making specialty foods',
     r'(?:make|prepare|cook|scoop|dip|decorate|pour|wrap|produce|cut|package)(?:ing)? (?:homemade |fresh )?(?:candy|candies|fudge|chocolates?|ice cream|cones?|waffles?|donuts?|cookies|caramel apples?)'),
)
# Normalize only verbs whose productive English spelling changes before -ing.
# Keep the rest of each clause (including modal verbs and negations) intact.
_INFLECTED={v[:-1]+'ing':v for v in (
    'advise','guide','prepare','give','organize','provide','manage','distribute','demonstrate',
    'dispense','serve','resolve','escalate','capture','take','package','promote','use','operate',
    'arrange','remove','decorate','service','complete','finalize','update','rotate','make','sanitize','replace',
    'assemble','slice','bake','issue','validate','supervise','rescue','secure','coordinate',
    'facilitate','saddle','exercise','store','move','dance','produce'
)}
_INFLECTED.update(setting='set',fitting='fit',running='run',trimming='trim',cutting='cut',
                  dipping='dip',wrapping='wrap',chopping='chop',caring='care',tying='tie',
                  mopping='mop',scrubbing='scrub',applying='apply',checking='check')
_INFLECTIONS=re.compile(r'\b(?:'+'|'.join(_INFLECTED)+r')\b')


def normalize_actions(text):
    return _INFLECTIONS.sub(lambda m:_INFLECTED[m[0]],text)


LABELS={k:(zh,en) for k,zh,en,_ in TASKS}
PATTERNS={k:re.compile(r'\b(?:'+pat+r')\b',re.I) for k,_,_,pat in TASKS}
ASSIGNMENT={'cashier':r'cashier(?:ing)?','sales':'sales','linen':'laundry','rooms':'housekeeping',
            'stock':'stocking','kitchen':'kitchen','dish':r'dish ?washing|washing dishes','service':r'serve|table service|bus tables','front':'front desk',
            'shoot':'photography','print':'photo prep(?:aration)?','rental':'rentals?','guide':'tour guide'}
# Nouns in an assignment list have different meaning from venue descriptions.
EVENT_CONTEXT=re.compile(r'\b(?:weddings?|special events?|banquets?|conferences?|receptions?|functions?|ceremonies|catering|festivals?|concerts?|events?)\b')
EVENT_ACTION=re.compile(r'\b(?:set[ -]?up|take[ -]?down|tear[ -]?down|break[ -]?down|clean[ -]?up)\b')
WORK_HEADER=re.compile(r'^(?:(?:job|position) (?:description|summary|overview|duties|responsibilities)|(?:main |core |daily |required |primary |essential |key |job )?(?:responsibilities|duties|functions|tasks|skills|requirements)|physical (?:requirements|demands)|english level|qualifications|work environment|skills required|we train)\s*:?',re.I)
NONWORK=re.compile(r'^(?:(?:local |area |company |host company |city |housing |cultural |community |travel |arrival |accommodation |employer )(?:amenities|description|information|attractions|activities|opportunities|instructions|benefits)|things to do|nearby attractions|employee perks|area overview|about (?:us|the (?:company|area|town|employer))|our (?:company|resort)|benefits|perks|job.specific benefits|free time|off duty|on.site amenities|types of cultural opportunities|personal recognition|local cultural offering)\s*(?::|$)',re.I)
TOURIST=re.compile(r'\b(?:in (?:your|their) (?:spare|free) time|you can (?:visit|explore|rent|go|buy|enjoy)|(?:guests|visitors|tourists|students) (?:can|may) (?:enjoy|visit|explore|rent|buy|take|go)|(?:visitors|tourists|guests) (?:take photos|enjoy|sample|can sample|rent|explore)|(?:we|the area|the park|our (?:company|resort)) (?:offer|provide|organize|host)s?|during (?:your|their) time off|off[ -]duty|free admission|days? off|our guests enjoy|things to do|nearby (?:you can|attractions))\b',re.I)


def clauses(page,reverse):
    """Retain work descriptions, excluding tourism blurbs and employee perks."""
    lines=[' '.join(t.split()).strip(' -•') for t in re.split(r'[\r\n•]',unicodedata.normalize('NFKC',page))]
    # With some Intrax forms the label follows its value. Suppress introductory text
    # only between the preceding field boundary and the nonwork label.
    discard=set()
    if reverse:
        start=0
        for i,line in enumerate(lines):
            if re.fullmatch(r'[A-Za-z ?/&-]{2,53}:',line):
                if NONWORK.search(line):
                    discard.update(range(start,i+1))
                start=i+1
    skip=False
    work=[]
    for i,line in enumerate(lines):
        if not line or i in discard:
            continue
        if WORK_HEADER.search(line):
            skip=False
        elif NONWORK.search(line):
            skip=not reverse
            continue
        if skip:
            continue
        # Join soft PDF wraps while retaining list and conditional boundaries.
        if work and work[-1][-1] not in ';.!?:' and re.match(r'[a-z]',line) and not re.match(r'(?:no|not|must|may|will|you)\b',line):
            work[-1]+=' '+line
        else:
            work.append(line)
    for line in work:
        for chunk in re.split(r'[;!?]|\.(?!\d)|,\s+(?=(?:but |and )?(?:no |not |must |may |will |you |collects? |picks? up ))|\s+(?:but|however|instead|and(?= (?:may|must|never|sometimes|occasionally|do not|will)\b))\s+',line.lower()):
            if chunk.strip() and not TOURIST.search(chunk):
                yield normalize_actions(chunk.strip())


def status(line,pos):
    context=line[max(0,pos-85):pos].split(',')[-1]
    context=re.sub(r'\bno(?: [a-z]+){0,3} experience(?: is)?(?: needed|required|necessary)?','',context)
    if (re.match(r'^(?:duties: )?(?:no|do not|never|must not)\b',line) and ',' in line[:pos] and not re.search(r'\b(?:but|except|instead|must|will)\b',line[10:pos])
        or re.search(r'^[a-z /-]{1,48}:\s*(?:no|none|n/a)\b',line[pos:])
        or re.search(r'\b(?:no|never|not|without|exclude[sd]?|cannot|won.t|don.t|doesn.t|prohibited from|not permitted to)\b(?! only)[^.]{0,49}$',context)
        or re.search(r'^(?:no|not) |^(?:cash handling|sales|photography|[a-z ]{1,24}) (?:is |are )?(?:not (?:required|permitted|allowed)|prohibited|excluded)',line[pos:])):
        return 'excluded'
    if re.search(r'\b(?:may|might|occasionally|sometimes|possible|potentially|if needed|when needed|as needed|anywhere needed|wherever needed|when required|if required|depending on|as assigned|if requested|as necessary|as requested)\b',line):
        return 'conditional'
    return 'listed'


def affirmative(pattern,line):
    return any(status(line,m.start())!='excluded' for m in re.finditer(pattern,line))


def extract(pages):
    hits=defaultdict(lambda:defaultdict(set))
    body=[]
    reverse=bool(re.search(r'(?:\n(?:State|Average Hours/Week|Pay Rate):\s*\n)', '\f'.join(pages)) and
                 re.search(r'(?:\b[A-Z]{2}\s*\nState:|USD [\d.]+\s*\nPay Rate:|\d+\s*\nAverage Hours/Week:)', '\f'.join(pages)))
    for page,text in enumerate(pages,1):
        lines=list(clauses(text,reverse))
        body.append(lines)
        for line in lines:
            rotate=re.search(r'\b(?:rotate[s]? between|rotating (?:through|between)|rotate (?:among|through)|rotation|duties include|responsibilities include|assigned to|duties|responsibilities|roles? (?:that )?include|cover both|may work in|work as a|(?:assist|help|support)(?: (?:out|anywhere|wherever|with|in|as))?|fill in for|cross.train(?:ed)? in|(?:no|never|do not|not required to)(?= (?:housekeeping|dish ?washing|table service|serve\b)))\b',line)
            event=EVENT_CONTEXT.search(line)
            if event and not rotate:
                rotate=re.match(r'(?:no|do not|never|must not)\b',line)
            for key,rx in PATTERNS.items():
                match=rx.search(line)
                if key=='event' and not match and event and (rotate or 'expected to' in line):
                    match=EVENT_ACTION.search(line)
                if not match and rotate and key in ASSIGNMENT:
                    match=re.compile(r'\b'+ASSIGNMENT[key]+r'\b').search(line,rotate.end())
                if match:
                    # Sales quotas and prior experience are distinct from selling or handling cash.
                    if re.match(r'(?:no )?(?:sales (?:targets?|quotas?|goals?)|sales experience|cash handling (?:skills?|experience))\b',line[match.start():]):
                        continue
                    hits[key][status(line,match.start())].add(page)
    result=[]
    for key in LABELS:
        if key not in hits:
            continue
        evidence=hits[key]
        if 'excluded' in evidence and len(evidence)>1:
            state='conflict'
        elif 'listed' in evidence:
            state='listed'
        else:
            state=next(iter(evidence))
        label=LABELS[key][0]
        if key=='demo' and any(re.search(r'\btastings?\b',line) and PATTERNS[key].search(line) for lines in body for line in lines):
            label='协助客人品尝产品'
        result.append(dict(code=key,label=label,pages=sorted(set().union(*evidence.values())),status=state))
    return result,body

# A title triggers questions, never an assertion about the assigned station.
SPECIALTIES = [
 ('demo alcohol', r'product (?:demonstrator|specialist|ambassador)|sample (?:server|distributor)|tasting (?:room|attendant)|brand ambassador|产品演示|试饮',
  '产品体验与接待','分清协助客人挑选、提供样品、现场讲解与结账，核实培训、卫生要求及独立操作的范围。','准备向客人比较两款产品、说明体验流程和处理异议。现场讲解与后台补货的对话量可能差别很大。','新人主要做讲解、样品准备还是收银？谁负责培训和处理客诉？','Will I explain products, prepare samples or handle payments? Who provides training and handles complaints?'),

 ('shoot print', r'photograph\w*|photo(?:s|graphy)? (?:sales|attendant|associate|booth|operator|tech|lab)|imaging (?:sales|associate)|souvenir photo|摄影|拍照',
  '景区摄影与照片制作','问清实际拍摄、制作和销售占比，器材由谁提供，作品能否经许可用于个人作品集。','引导合影和解说套餐都要对客开口，批量修图的对话机会可能较少。','新人拍摄和后期各占多久？是否要推销套餐、收款或达到销售指标？','How much time do new hires spend shooting and editing? Do they sell packages, take payments or have sales targets?'),
 ('dock',r'dock(?:hand| worker| attendant| crew| staff)?|marina (?:attendant|crew|worker|associate)|boat (?:attendant|crew|handler)|deckhand|码头',
  '码头与船艇服务','核对岸上与水上任务、系泊搬运、救生装备和恶劣天气停航安排。','靠岸引导与游客问答不同，确认是否需要独立解释登船流程。','新人在岸上还是船上工作？哪些任务需要培训，停航时如何安排？','Will I work on shore or on board? What training is required and what happens during cancellations?'),
 ('rental',r'rentals?|equipment attendant|bike attendant|golf cart|outfitter|ski tech\w*|租赁|租借',
  '设备租借与归还','分清柜台登记、尺寸调整、搬运检修与回收入库，核实破损处理及授权边界。','柜台可能需要解释费用、归还规则及争议处理，后台保养则偏重团队协作。','柜台、交接和设备维护各占多久？如何处理损坏或逾期归还？','How much time is spent at the counter, on handovers and on maintenance? How are damage and late returns handled?'),
 ('guide',r'(?:tour|cave|river|nature|adventure|canopy|zip[ -]?line|trail) guide|guide|docent|museum educator|interpreter|讲解|导览',
  '导览与解说','先问是否独立带队、需要背诵讲稿或使用设备，谁负责培训与异常情况。','背诵讲稿、临时答疑和组织多人活动需要不同的表达能力。','新人会独立带队还是辅助检票？能否提前了解讲稿和考核要求？','Will I lead groups or assist at admission? Could I see the script and training requirements in advance?'),
 ('animal',r'wrangler|stable (?:hand|attendant|worker)|ranch hand|kennel|animal (?:care|handler|attendant)|barn (?:hand|attendant)|horse (?:handler|attendant)|动物|马厩',
  '动物照料与场地支援','核实直接接触动物、清扫、搬运饲料、经验要求以及现场带教。','照料和清扫常靠团队交接，对客介绍的时间应另外确认。','哪些任务会接触动物？是否有人带教，清扫和游客讲解各占多久？','Which tasks involve animals, what supervision is provided and how much time goes to cleaning or visitor contact?'),
 ('games',r'arcade|game(?:s)? (?:attendant|operator|host|associate)|midway|prize|游戏|奖品',
  '游戏摊位与奖品兑换','核实游戏示范、推介、收款、兑奖和设备故障时的分工。','持续招呼游客和解释游戏规则较重复，争议处理更考验听力。','新人要主动招徕游客吗？是否有销售指标，谁处理兑奖争议？','Do new hires attract guests or have sales targets? Who handles disputes about prizes?'),
 ('recreation',r'recreation\w*|activity|activities|sports? attendant|event host|program leader|campground attendant|活动组织',
  '娱乐活动与场地服务','确认策划、带领、布置、清场各占多久，核对培训及责任范围。','独立主持、解释规则与器材布置的口语机会差别很大。','新人带活动还是负责布置和清场？天气变化时有什么替代任务？','Do new hires lead activities or handle setup and cleanup? How do plans change in bad weather?'),
 ('performance',r'mascot|entertainer|performer|costum\w* character|face paint\w*|henna|portrait artist|caricature artist|吉祥物|表演',
  '现场表演与创意互动','核对服装或材料、单场时长、休息安排、技能考核和额外销售任务。','无台词互动、舞台表演和面向顾客介绍服务的口语量不同。','每场持续多久？新人需要表演、与客人交流还是销售产品？','How long is each session? Do new hires perform, speak to guests or sell products?'),
 ('grounds',r'grounds\w*|landscap\w*|gardener|trail maintenance|maintenance (?:worker|assistant|staff)|场地维护|园艺',
  '场地维护与园艺','核对工作区域、体力负荷、工具授权、个人防护和坏天气安排。','任务分派和故障汇报可能多于游客对话，先问对客频率。','具体用哪些工具？谁负责安全培训，天气不佳时如何排班？','Which tools will I use, who trains me and what happens in bad weather?'),
 ('parking',r'parking|traffic attendant|停车',
  '停车与车流引导','分清引导、收费、巡查与驾驶，先向 Sponsor 确认具体职责。','现场引导常用短句，处理路线咨询和争议时需要临时应答。','需要驾驶车辆吗？路口引导、收费和清场的分工是什么？','Does the work involve driving? How are traffic directions, fee collection and closing duties assigned?'),
 ('luggage',r'bell(?:man|person|hop| attendant)|porter|luggage|baggage|行李',
  '行李与迎宾服务','确认行李单件上限、搬运协助、寄存交接和小费规则。','迎接、指路和介绍酒店服务能否轮到新人，应看具体分岗。','每班搬多少件，单件多重？有无推车或同事协助？','How many bags per shift, what is the weight limit and are carts or team lifts available?'),
 ('foodcraft',r'candy|chocolat\w*|fudge|ice cream|baker|bakery|donut|confection\w*|糖果|冰淇淋',
  '特色食品制作与柜台','核实制作、展示、包装、试吃推介和收尾分工，确认培训要求。','制作间偏团队协作，展示和柜台则偏口味推荐与顾客交流。','新人在制作间和柜台各做多久？需要现场展示或销售吗？','How much time is spent on production versus counter service? Are demonstrations or sales required?'),
 ('welcome complaints advice',r'guest services?|visitor services?|customer service|guest relations|greeter|迎宾|客服',
  '宾客接待与咨询','确认迎宾、咨询、排队引导和客诉处理的分工，在哪些情况下能请主管接手。','迎宾常用固定说法，临场解释政策和处理异议更依赖听力，先核实独立接待要求。','新人独立接待吗？哪些问题需转给主管？','Will I work with visitors independently? Which issues should be escalated to a supervisor?'),
 ('clean',r'janitor|sanitation attendant|cleaning attendant|清洁员',
  '场地与设备清洁','问清工作区、清洁流程、器材培训、用品配发和收尾交接。','看懂标签和听懂操作要求很重要，还要确认是否会轮到对客岗位。','主要清洁哪些区域或设备？谁示范操作，防护用品由谁提供？','Which areas or equipment will I clean? Who demonstrates the procedures and provides protective equipment?'),
 ('ticket',r'ticket\w*|admissions?|box office|售票|检票',
  '售验票与游客服务','核实票种、入场检票、改签退款和排队管理，确认对账责任。','解释优惠条件与处理退票的口语要求通常高于单纯扫描。','是售票还是扫码入场？谁负责退款和异常票据？','Will I sell tickets or scan them at entry? Who handles refunds and invalid tickets?'),
]
STANDARD = {'rescue':0,'front':1,'phone':1,'rooms':2,'linen':2,'service':3,'cafe':3,
            'kitchen':4,'dish':4,'ride':5,'cashier':6,'sales':6,'stock':6}


def profile(title, activities, defaults):
    for keys,pattern,*item in SPECIALTIES:
        if keys.startswith('welcome') and re.search(r'front desk|front office|reception|concierge|night audit|hotel guest',title,re.I):
            continue
        if re.search(r'(?<![a-z])(?:'+pattern+r')(?![a-z])',title,re.I):
            return (*item[:3],tuple(item[3:]),'title')
    for pattern,*item in defaults[:-1]:
        if re.search(pattern,title,re.I):
            return (*item,'title')
    active=[x['code'] for x in activities if x['status']=='listed']
    for keys,_,*item in SPECIALTIES:
        if (keys.startswith('welcome') or keys=='clean') and set(active) & set(STANDARD):
            continue
        if set(keys.split()) & set(active):
            return (*item[:3],tuple(item[3:]),'duties')
    for key in STANDARD:
        if key in active:
            return (*defaults[STANDARD[key]][1:],'duties')
    return (*defaults[-1][1:],'unknown')


CONDITIONS = (
    (r'pre[- ]employment drug (?:screen|test)|drug test required:\s*yes','入职药检条款，确认时间、费用和等待期间的排班。'),
    (r'written (?:and|&) (?:swim|practical)|practical and written','笔试与实操考核，核实补考次数及培训失败后的去向。'),
    (r'\bcpr\b|first aid','涉及急救或 CPR，请区分必备证书、到岗培训与加分项。'),
    (r'\b(?:work(?:ing)? (?:outdoors?|outside)|direct sunlight)\b','涉及户外工作，核实轮换、休息和天气变化时的安排。'),
    (r'\bstanding for (?:the )?entire shift\b','有全班站立的要求，核实休息、轮换与体力限制。'),
    (r'\b(?:stand|standing) (?:for )?long (?:hours|periods)','材料提到长时间站立，需确认单次时长与休息安排。'),
    (r'\b(?:kneel|crouch|bend|stair climb)(?:ing)?\b','涉及弯腰、蹲跪或爬楼等动作，确认频率及负重条件。'),
    (r'\b(?:cleaning (?:and sanitation )?(?:chemicals?|products?|agents?|supplies)|sanitizing solutions?|disinfectants?)\b','出现清洁剂或消毒用品，问清接触频率、防护用品和操作培训。'),
    (r'\b(?:strong math skills|american currency|make change|count change|basic arithmetic)\b','有计算或现金操作能力要求，可先练习用英语报总价、找零与复核账单。'),
)


def physical(body):
    """Keep ranges and qualifiers as written. Never infer a specific safe workload."""
    results=[]
    weights=set()
    for n,lines in enumerate(body,1):
        for line in lines:
            for pattern,message in CONDITIONS:
                if affirmative(pattern,line):
                    results.append((n,message))
            pat=r'\b(?:standing|stand|on (?:your |their )?feet)(?: for)?(?: up to)?\s+(\d{1,2}(?:\.\d+)?(?:\s*(?:to|[-–—])\s*\d{1,2}(?:\.\d+)?)?)\s*[- ]?(?:hours?|hrs?)\b'
            m=re.search(pat,line)
            if m and status(line,m.start())!='excluded':
                results.append((n,'站立时长涉及 '+m[1]+' 小时，问清是否连续、休息和轮换安排。'))
            m=re.search(r'\b(?:lift(?:ing)?|carry(?:ing)?|move|moving|handle)(?:\s*(?:&|/|and|or)\s*(?:transporting|carry|carrying))?(?: requirement)?:?\s*(up to|at least|over|more than|maximum of)?\s*((?:\d{1,3}\s*(?:/|[-–]|to)\s*)*\d{1,3}|fifty|thirty|twenty)\s*(lbs?|pounds?|kg|kilograms?)\b',line)
            if m and status(line,m.start())!='excluded':
                number={'fifty':'50','thirty':'30','twenty':'20'}.get(m[2],m[2])
                unit='公斤' if m[3].startswith('k') else '磅'
                weights.add((number,unit))
                mode={'up to':'最多','at least':'至少','over':'超过','more than':'超过','maximum of':'上限为'}.get(m[1],'')
                if '/' in number:
                    results.append((n,'搬抬栏并列 '+number+' '+unit+'，无法判断哪一档适用，请确认单人上限、频率和协助条件。'))
                else:
                    assisted='，有协助' if 'with assistance' in line[m.end():m.end()+25] else ''
                    if line[m.end():].lstrip().startswith('+'):
                        mode='至少'
                    results.append((n,'搬抬栏涉及'+mode+' '+number+' '+unit+assisted+'，核实单人上限、频率和协助条件。'))
            if re.search(r'previous experience required: no|no (?:prior |previous |photography |work |related |customer service ){0,3}experience(?: (?:is )?(?:needed|required|necessary))?\b',line):
                results.append((n,'出现无需相关经验的说明，先核实具体技能与培训考核。'))
            if 'no previous' not in line and re.search(r'\b(?:need|require|must have|previous) (?:prior |previous )?customer service experience',line):
                results.append((n,'材料提及以往客服经验，请确认应聘前需提供哪些经历证明。'))
    if len(weights)>1:
        results.append((None,'搬抬条款出现多个重量口径，核对是否属于同一任务，不能直接选较轻一档。'))
    return list(dict.fromkeys(results))


def summarize(title,pages,defaults):
    tasks,body=extract(pages)
    name,work,language,question,basis=profile(title,tasks,defaults)
    if basis=='duties':
        name+='（按职责推断）'
    lines=[]
    for state,heading in [('listed','原件任务'),('conditional','可能安排'),('excluded','否定或非必需条款'),('conflict','正反条款需复核')]:
        group=[t['label']+'（第 '+'、'.join(map(str,t['pages']))+' 页）' for t in tasks if t['status']==state]
        if group:
            lines.append(heading+' · '+'、'.join(group)+'。')
    listed=[t for t in tasks if t['status']=='listed']
    if len(listed)>=2:
        lines.append('同一材料列出多项任务，不能由条目数推断轮岗占比或确定每天都做。')
        if basis=='duties' or (len(listed)>2 and name not in ('景区摄影与照片制作','酒店前台与宾客服务','救生员与水上设施')):
            selected=listed[:4]
            question=('新人在'+'、'.join(t['label'] for t in selected)+'各花多少时间？能否发一周样例班表？',
                      'How much time do new hires spend on '+', '.join(LABELS[t['code']][1] for t in selected)+'? Could you share a sample week?')
    active={t['code'] for t in tasks if t['status'] in ('listed','conditional')}
    if 'event' in active and active & {'service','dish','rooms','kitchen'}:
        lines.append('活动支援涉及不同工种。比较有活动和无活动的两周，问清临时调岗是否替代日常任务，以及收尾怎么计时。')
        language+=' 活动支援可能需要听懂临时分工、确认餐桌需求和交接进度，先问哪些任务需要直接对客。'
        question=('能否给一份有活动和无活动时的新人班表？活动日我会支援哪些工种，谁负责培训，布场和收尾如何计时？',
                  'Could you share sample schedules with and without events? Which teams would I support, who trains me, and how are setup and cleanup hours recorded?')
    # Product demonstrations do not in themselves establish permission to pour,
    # sell or consume alcohol. The scope question is tied to a work clause.
    if any(t['code'] in ('demo','alcohol') and t['status'] in ('listed','conditional') for t in tasks):
        drink_pages=[i for i,lines_on_page in enumerate(body,1) if any(
            re.search(r'\b(?:wine|wines|beer|spirits|liquor|cocktails?|alcohol(?:ic)?)\b',line)
            and any(affirmative(PATTERNS[key],line) for key in ('demo','alcohol')) for line in lines_on_page)]
        if drink_pages:
            lines.append('第 '+'、'.join(map(str,drink_pages))+' 页 · 涉及酒类。协助选购或试饮不能直接推成独立倒酒、售酒或本人饮酒，先向雇主和 Sponsor 核实具体权限。')
            question=('我会负责讲解、试饮协助、倒酒、收款或核验年龄中的哪些任务？上岗前需要什么培训和授权？',
                      'Will I explain products, assist with tastings, pour drinks, take payments or check IDs? What training and authorization are required first?')
    locations=defaultdict(list)
    for n,message in physical(body):
        if n:
            locations[message].append(str(n))
        else:
            locations[message]=[]
    for message,refs in locations.items():
        if '长时间站立' in message and any('站立时长' in m or '全班站立' in m for m in locations):
            continue
        lines.append(('第 '+'、'.join(refs)+' 页 · ' if refs else '')+message)
    return dict(name=name,work=work,language=language,question=question,signals={4:lines} if lines else {},
                basis=basis,activities=tasks)
