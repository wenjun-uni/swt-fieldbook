"""Identify duties from actions rather than venue names. Emit only controlled labels and page numbers."""
from collections import defaultdict
import re
import unicodedata

ORDER_CHANNEL=r'(?:to[ -]?go|take[ -]?(?:out|away)|carry[ -]?out|pick[ -]?up|curbside|(?:tele)?phone|call[ -]?in|online|web|mobile|counter|drive[ -]?thr(?:u|ough))'
ORDER_SUFFIX=r'(?:over|by|on|via|through) (?:the |a )?(?:tele)?phone|for (?:curbside )?'+ORDER_CHANNEL
ORDER_TYPE=r'(?:(?:the|all|incoming|food|guest|customer|drink|meal|merchandise) )*'

# Group, local label, phrase for the supervisor question, activity pattern.
# A duty must be expressed as an action or appear in an explicit assignment list.
TASKS = (
    ('onboard', '随车或船上餐饮', 'providing onboard food service',
     r'(?:provide|deliver|manage|operate|offer|serve|work in)(?:s|ing)? [^.;]{0,53}?(?:food|drinks?|beverages?|dining|catering|bar|bistro|café|galley|meals?)\b[^.;]{0,60}?\b(?:on[ -]?board|aboard|on (?:a |the )?(?:train|ferry|boat|vessel))|'
     r'(?:operate|staff|manage|work in)(?:s|ing)? (?:the |our )?(?:on[ -]?board )?(?:bistro|cafe|dining|lounge)(?:/lounge)? (?:car|carriage)|'
     r'(?:serve|sell|prepare) (?:drinks?|meals?|food) (?:to|for) (?:our )?(?:train|ferry|rail|cruise|boat) passengers'),
    ('broadcast','广播与信息播报','making announcements',
     r'(?:make|give|deliver|read|perform)(?:s|ing)? (?:[a-z-]+[, ]+){0,5}(?:pa |public address |safety )?announcements?'),
    ('welcome', '迎宾与接待', 'welcoming visitors',
     r'register(?:s|ing)? (?:guests?|visitors?|participants?)\b|(?:greet|welcom(?:e|ing)|receive|greeting|meet and greet)(?:s)? (?:and (?:welcome|assist|seat) )?(?:all |incoming |our |arriving )?(?:hotel )?(?:guests?|visitors?|customers?|patrons?|clients?)\b'),
    ('assist', '协助顾客', 'assisting customers',
     r'(?:assist|help)(?:s|ing)? (?:the |our |all )?(?:customers?|visitors?|guests?|patrons?|clients?)(?=,|$| and | as needed| when needed)'),
    ('advice', '协助选购', 'helping customers select products',
     r'(?:assist|help|advise|guide)(?:ing)? (?:with )?(?:guest|client|customer)s? (?:with |in |on )?(?:their )?(?:product |menu |gift )?(?:selections?|choos(?:e|ing)|select(?:ing)?|pick(?:ing)? out)|(?:recommend|suggest|explain|describe)(?:ing)? (?:our |the )?(?:products?|flavors?|ingredients?|menu items|options|pairings?)'),
    ('demo', '试用、试饮或产品演示', 'assisting with samples or demonstrations',
     r'(?:assist(?:ing)?|help(?:ing)?|give|offer|conduct|run|lead|host|prepare|provide|manage|organize|set up|distribute|hand out|present)\b[^.;]{0,58}\b(?:tastings?|samples?|product trials?|(?:product |equipment |food |live |cooking )demo(?:nstration)?s?)|(?:demonstrate|demonstrating|show) (?:how to use |the use of |our |the )?(?:products?|equipment|items?|devices?|appliances?)'),
    ('alcohol', '酒类供应或销售', 'serving or selling alcoholic drinks',
     r'(?:serve|pour|sell|prepare)(?:s|ing)? [^.;]{0,100}?(?<!non[- ])(?<!non)\balcoholic(?:/non-alcoholic)? (?:drinks?|beverages?)|'
     r'(?:pour|sell|dispense|serve|serving|mix|prepare|deliver)(?:ing)? (?:glasses of |bottles of |samples of |draft |craft )?(?:beer|wine|liquor|spirits|cocktails|alcohol(?:ic (?:drinks|beverages))?)\b'),
    ('complaints', '处理客诉', 'handling complaints',
     r'(?:handle|address|resolve|respond to|manage|deal with|report|escalate)(?:s|ing)?\b[^.;]{0,30}\b(?:complaints?|guest concerns|customer concerns|guest challenges|customer issues)'),
    ('shoot', '拍摄游客或活动', 'taking photos',
     r'(?:take|taking|capture|capturing|shoot(?:ing)?)\s+(?:(?:souvenir|guest|action|group|digital|event)\s+){0,2}(?:photo(?:graph)?s?|pictures?|portraits?|images?)\b|photograph(?:ing)? (?:tourists?|guests?|visitors?|families|customers?)|operate (?:a |the )?(?:camera|photography equipment)'),
    ('print', '制作或交付照片', 'preparing prints',
     r'(?:edit|print|process|download|package|prepare|retouch)(?:ing)?\b[^.;]{0,35}\b(?:photo(?:graph)?s?|images?|pictures?)\b|photo (?:preparation|printing|editing)'),
    ('sales', '推介销售', 'selling to guests',
     r'sell(?:ing)? (?:our |the |fresh |homemade )?(?:food|snacks?|drinks?|candy|candies|ice cream|chocolates?|fudge|cookies|apparel|clothing|gifts?|toys?|meals?|crafts?)|(?:sell(?:ing)?|upsell(?:ing)?|promote|offer(?:ing)?(?! information)|present)\b[^.;]{0,46}\b(?:packages?|merchandise|products?|services|photos?|pictures?|prints?|souvenirs?|tickets?|upgrades?|passes|memberships?|add-ons?|tours?)|(?:make|making|drive|meet)\s+(?:daily )?sales\b|sales (?:targets?|quotas?|goals?)|(?:no|not responsible for|do not handle|may handle) sales\b'),
    ('orders','柜台或远程接单','taking orders',
     r'(?:no|take|receive|accept|enter|process|handle|handling|record|place|manage|input|write down)(?:s|ing)? '+ORDER_TYPE+
     r'(?:(?:'+ORDER_CHANNEL+r' )+'+ORDER_TYPE+r'orders?(?: (?:'+ORDER_SUFFIX+r'))?|orders? (?:'+ORDER_SUFFIX+r'|at (?:the )?counter))'),
    ('ordercheck','核对订单','verifying orders',
     r'(?:verify|check|double[ -]?check|confirm|review|repeat(?: back)?|match|read back)(?:s|ing)? (?:the accuracy of |accuracy of )?'+ORDER_TYPE+r'(?:'+ORDER_CHANNEL+r' )?orders?(?: details?| numbers?| accuracy)?'),
    ('scan','商品扫码','scanning merchandise',
     r'scan(?:s|ning)? (?:the |all |customer )?(?:items?|merchandise|products?|purchases?|(?:item|product) bar[ -]?codes?)'),
    ('cashier', '收银与结算', 'processing payments',
     r'ring(?:s|ing)? (?:up (?:the |all )?(?:sales?|orders?|transactions?|customers?|guests?|items?|purchases?|merchandise|products?)|(?:customers?|guests?|purchases?|orders?|sales?) up)|'
     r'(?:accept|collect|process|take|handle)(?:s|ing)? (?:cash(?: (?:and|or|/) (?:credit |debit )?cards?)?|(?:credit|debit|card|contactless|mobile)(?: card)? (?:payments?|transactions?))|'
     r'check(?:s|ing)? (?:out (?:customers?|shoppers?)|(?:customers?|shoppers?) out)|'
     r'cashiering(?! (?:skills?|experience|training|background))|(?:operat(?:e|ing)|use|using|run|manage|work|balance|count)\s+(?:at |on )?(?:(?:a|the|an|our|your) )?(?:cash register|till\b|pos\b|checkout\b|point.of.sale)|cash handling|handl(?:e|ing) (?:customer )?(?:cash|payments?|transactions?)|(?:collect|accept|process|ring up|take)(?:ing)?\s+(?:customer |guest |cash |credit card |all )?(?:payments?|transactions?|fees|sales)|(?:complete|process|finalize|record|ring up) sales\b|(?:with|through|using|via) (?:the (?:use|help) of )?(?:a |the )?(?:cash register|pos system)|enter sales into pos|(?:no|not required to do) (?:cashier(?:ing)?|cash handling)'),
    ('stock', '库存管理或补货', 'stocking merchandise',
     r'(?:restock|replenish)(?:s|ing)? (?:food|beverage|paper)\b[^.;]{0,50}\bsupplies|'
     r'keep(?:ing)? (?:the )?(?:store|shop|shelves|displays|counter) (?:fully |clean and )?stocked|(?:re-?)?stock(?:ing)? (?:the )?(?:shelves|displays?|merchandise|inventory|products?)|(?:assist(?:ing)? with|help with|take|track|count|manage|monitor|replenish|update|maintain|check|organize|rotate|audit) (?:the |store |daily |product )?(?:stock|inventory)\b'),
    ('front', '前台接待与预订', 'reception and reservations',
     r'(?:(?:check(?:ing)? (?:in |out )(?:hotel )?|register(?:s|ing)? hotel )guests?|check (?:hotel )?guests? (?:in|out))\b|(?:make|book|process|handling|handle|taking|take|manage|confirm) (?:hotel |room |guest |phone )?(?:reservations?|bookings?)|check[ -]in.{0,8}check[ -]out|reconcile guest folios'),
    ('phone', '接听电话', 'handling calls',
     r'(?:answer(?:ing)?|take|transfer|handle) (?:the |incoming |guest |customer |all )?(?:telephones?|phones?)(?: calls?)?|answer(?:ing)? (?:incoming )?calls|wake[ -]?up calls'),
    ('linen', '布草与洗衣', 'laundry and linens',
     r'(?:collect|chang(?:e|ing)|clean|strip|pick(?:s|ing)? up|wash|fold|deliver|sort|dry|transport|replace|load)(?:s|ing)?\b[^.;]{0,36}\b(?:linens?|laundry|bedding|sheets?|towels?)\b|operate (?:the )?(?:washers?|dryers?|laundry machines?)'),
    ('rooms', '客房与公共区清洁', 'housekeeping',
     r'(?:clean|sanitize|service|inspect|turn over|vacuum)(?:s|ing)? (?:the |all |assigned )?(?:guest ?rooms?|rooms?|bathrooms?|public areas?|restrooms?|toilets?|cabins?)|make (?:the |guest )?beds'),
    ('clean', '工作区或设备清洁', 'cleaning the work area or equipment',
     r'(?:clean|sanitize|sweep|mop|vacuum)(?:ing)? (?:of )?(?:the |all |our |multiple areas (?:of|in) the )?(?:(?:movie )?theat(?:er|re)s?|cinemas?|lobby|lobbies|auditoriums?|screening rooms?|concession areas?|foyers?|exhibition halls?)|'
     r'(?:maintain|ensure|maintaining|ensure the|responsible for)\s+(?:a )?(?:cleanliness|clean (?:and (?:safe|sanitary|organized|tidy) )?(?:work ?(?:station|area|space)|environment|counter|appearance of the store))|(?:clean|sanitize|disinfect|wipe down|sweep|mop|scrub|tidy)(?:ing)? (?:the |all |assigned |your )?(?:floors?|equipment|tables?|counters?|shelves|displays?|store|shop|surfaces?|tools|stations?|work ?(?:areas?|stations?|spaces?)|machines?|kitchen)|(?:property|grounds|site) clean[ -]?up|(?:remove|empty|take out|clear)(?:ing)? (?:the )?(?:garbage|trash|debris|litter)|trash removal|(?:perform|handle|carry out)(?:s|ing)? (?:general |daily |routine )?cleaning (?:duties|tasks)|keep (?:the |all |your )?(?:areas?|work ?areas?|equipment|stations?|counters?|shop|store|floor) (?:stocked and )?clean'),
    ('runner','传菜送餐','running food to tables',
     r'(?:assist|help)(?:s|ing)? (?:the )?(?:food )?servers? (?:in |with )?(?:the )?delivery of (?:food|orders|meals)|'
     r'(?:deliver(?:s|ing|y)?|run|bring(?:ing)?|carry(?:ing)?) (?:the )?(?:food|orders?|meals?|plates?|drinks?) to (?:[a-z’\x27 -]{0,28})tables?'),
    ('service', '餐饮服务或收台', 'taking and serving orders',
     r'(?:serve|deliver|prepare and serve)(?:s|ing)? (?:hot and cold |cold and hot |cold |hot |fresh )?(?:food|meals?|beverages?|drinks?)\b|'
     r'(?:clear(?:ing)?|reset|pre[ -]?bus(?:s?ing)?) (?:all |dirty |the )?(?:table settings|service ware|tables)|serve guests (?:with )?(?:beverages|meals|bread|drinks)|'
     r'(?:take|taking|place|deliver|serve) (?:customer |guest |food |drink |meal )?orders(?! (?:'+ORDER_SUFFIX+r'|at (?:the )?counter))|(?:serve|serving|run|deliver|bring) (?:meals|food|drinks?|beverages|plates)|(?:clear|bus|reset)(?:sing|ing)? (?:the |used |dirty )?(?:tables|dishes|plates)|(?:serve|work) (?:at |during )?(?:weddings?|banquets?|receptions?)\b'),
    ('kitchen', '备餐与烹饪', 'food preparation',
     r'(?:prep(?:are|aring)?|cook|portion|assemble|grill|slice|chop|bake)(?:ing)? (?:the |hot |cold |fresh )?(?:food|meals?|sandwiches?|vegetables|burgers|bread|pastries|pizzas?|ingredients|menu items)|food prep(?:aration)?\b(?! (?:and dining )?(?:areas?|floors?|zones?|stations?))'),
    ('dish', '清洗餐具', 'dishwashing',
     r'(?:wash|clean|sanitize|stack)(?:ing)? (?:the )?(?:dishes|pots|pans|utensils|tableware|kitchenware)|operate (?:a |the )?dishwash(?:er|ing machine)'),
    ('barback', '吧台支援', 'supporting bartenders',
     r'(?:assist|help|support)(?:s|ing)? (?:the )?bartenders?|(?:stock|restock|replenish|clean)(?:s|ing)? (?:the )?bar(?: supplies| stations?| glassware)?(?! [a-z])|(?:work|rotate)(?:s|ing)? as (?:a )?bar[ -]?back'),
    ('cafe', '调制饮品', 'making drinks',
     r'(?:prepare|make|serve|brew)(?:s|ing)? (?:and serve )?(?:[^.;]{0,64}, )?(?:specialty )?(?:coffee|espresso)(?:/espresso)? drinks?|'
     r'(?:brew|prepare|make|mix|pour)(?:s|ing)? (?:and serve )?(?:hot and cold |cold and hot |hot |cold |specialty )?(?:coffee|espresso|drinks?|beverages|smoothies|cocktails)|operate (?:the |an )?espresso machine'),
    ('ticket', '售验票或入场', 'ticketing and admission',
     r'(?:take|taking|sell|selling|check|checking|scan|scanning) and (?:check|checking|scan|scanning|sell|selling|collect|collecting) (?:admission |entry )?tickets?|'
     r'(?:sell|scan|check|issue|take|collect|validate|verify|redeem)(?:ing)? (?:admission |guest |entry |season |ride |event )?(?:tickets?|passes|wristbands?)|(?:process|handle|manage) admissions'),
    ('ride', '游乐设施安全或乘客引导', 'ride safety and passenger assistance',
     r'(?:operate|dispatch|monitor|inspect|start|stop|test|oversee)(?:s|ing)? (?:the |a |amusement |assigned )?(?:rides?|tracks?|attractions?|roller coasters?|go[ -]?karts?|slides?|zip[ -]?lines?)\b'
     r'|(?:check|secure|fasten|inspect)(?:s|ing)? (?:the |guest |safety |rider )?(?:restraints?|seat ?belts|lap bars?)|(?:load|unload)(?:ing)? (?:ride )?passengers'
     r'|(?:assist|help|direct|guide)(?:s|ing)? (?:guests|customers|riders|passengers|visitors) (?:on(?: and off)?|off|onto|boarding|during|at|around|to board) (?:the |a |amusement )?(?:rides?|tracks?|go[ -]?karts?|attractions?)'
     r'|(?:provide|give|explain|enforce|communicate)(?:s|ing)? (?:the )?(?:safety and )?(?:track|ride|rider|go[ -]?kart|attraction) (?:safety )?(?:instructions?|rules?|procedures?|regulations?)'),
    ('incident', '异常情况响应与上报', 'incident response',
     r'report(?:s|ing)? (?:unsafe conditions|(?:employee |guest |staff ){1,2}accidents?)|'
     r'(?:respond|react|report|handle)(?:s|ing)? (?:quickly |immediately )?(?:to )?(?:any |all )?(?:unusual situations|emergencies|power failures?|equipment failures?|malfunctions?|smoke alarms?|breakdowns?|accidents?|incidents?)'),
    ('rescue', '水域安全与监护', 'water supervision and rescue',
     r'(?:enforce|monitor)(?:s|ing)?(?: and enforce)? (?:the )?(?:pool|waterpark|water park|water safety) rules|(?:monitor|watch|supervise|scan)(?:s|ing|ning)? (?:the |all )?(?:swimmers|pools?|bathing areas?|water safety|swimming areas?)|(?:perform|provide|conduct) (?:water |aquatic )?rescues|(?:rescue|rescuing) (?:swimmers|guests|patrons)'),
    ('rental', '租借与归还设备', 'equipment rentals',
     r'(?:assist|help)(?:ing)? (?:guests|customers|visitors) (?:with )?(?:renting|rent) (?:bikes?|golf carts?|bicycles?|kayaks?|boats?|canoes?|skis|equipment)|(?:rent(?:ing)?(?: out)?|issue|return|fit|check out|hand out) (?:the )?equipment|(?:rent(?:ing)?(?: out)?|issue|return|fit|distribute|check out|hand out|inspect|clean|repair) (?:rental |the |sports? )?(?:bikes?|bicycles?|kayaks?|canoes?|paddle ?boards?|rental equipment|golf carts?|helmets?|life jackets?|skis|boats?)|(?:handle|process|coordinate|manage|check in) (?:rental |[a-z]+ )?(?:rentals?|rental returns?)'),
    ('dock', '码头与船艇服务', 'dock operations',
     r'(?:launch|tie up|moor|load|unload|fuel|dock|secure)(?:ing)? (?:the |rental |guest )?(?:boats?|vessels?|canoes?|kayaks?|rafts?|pontoons?)|(?:assist|help) (?:guests|passengers|customers) (?:with |in )?(?:boarding|embarking|launching)|handle (?:dock lines?|boats?)'),
    ('guide', '导览与解说', 'giving tours',
     r'(?:lead|conduct|give|host|deliver|provide)(?:ing)? (?:daily |guided |group |walking |educational |nature |museum |cave |historic |historical )*(?:tours?|talks?|demonstrations?|presentations?)|(?:guide|escort)(?:ing)? (?:guests|visitors|groups|tourists) (?:through|on|around)|(?:explain|interpret) (?:the )?(?:exhibits?|history|displays?|artifacts?)'),
    ('recreation', '活动组织与带领', 'leading activities',
     r'(?:plan|lead|host|run|organize|supervise|coordinate|facilitate|conduct)(?:ning|ing)? (?:daily |guest |group |team |recreational |social |outdoor |family |evening |sports? )*(?:activities|games|events|crafts|tournaments|competitions|programs)|(?:set up|supervise) game booths?|supervise events?'),
    ('arcade', '游戏厅现场服务', 'arcade floor service',
     r'(?:work(?:ing)?|be stationed|be assigned) (?:at|in|to) (?:the |a |an |brand new |new |indoor |family |video |game )*arcade'),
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
    ('poolside', '毛巾与躺椅服务', 'towel and lounge chair service',
     r'(?:line up|arrange|set up|open|close|organize|reset|put away|straighten)(?:s|ing)? (?:all |the |pool |beach |deck |sun ){0,3}(?:loungers?|umbrellas?|sun ?beds?)|'
     r'(?:keep|maintain|restock) (?:the )?(?:towel (?:machine|station|hut|stand)|fresh,? clean towels? for guests?)|'
     r'(?:sweep|wash|squeegee)(?:s|ing)? (?:the )?pool deck|'
     r'(?:(?:provide|issue|distribute|collect|supply|hand out|arrange|set up|pick(?:ing)? up|return|remove)(?:s|ing)? (?:the |our )?(?:guests? with )?(?:clean |used |fresh )?'
     r'(?:(?:pool(?:side)? |beach )(?:towels?|chairs?|loungers?)|(?:deck |lounge )chairs?|towels? and (?:lounge |deck )?chairs?|chairs? and towels?))|'
     r'(?:clean|tidy|maintain|organize)(?:s|ing)? (?:the )?(?:pool deck|poolside area|pool area)'),
    ('luggage', '行李搬运与寄存', 'handling luggage',
     r'(?:help|assist)(?:s|ing)? (?:the )?(?:hotel )?(?:guests?|visitors?|customers?) with (?:their )?(?:bags?|luggage|baggage|suitcases?)|maintain (?:the )?(?:luggage|baggage) storage (?:area|room)s?|'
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
                  mopping='mop',scrubbing='scrub',applying='apply',checking='check',verifying='verify',receiving='receive',scanning='scan')
_INFLECTIONS=re.compile(r'\b(?:'+'|'.join(_INFLECTED)+r')\b')


def normalize_actions(text):
    return _INFLECTIONS.sub(lambda m:_INFLECTED[m[0]],text)


LABELS={k:(zh,en) for k,zh,en,_ in TASKS}
PATTERNS={k:re.compile(r'\b(?:'+pat+r')\b',re.I) for k,_,_,pat in TASKS}
ASSIGNMENT={'cashier':r'cashier(?:ing)?','sales':'sales','linen':'laundry','rooms':'housekeeping',
            'stock':'stocking','kitchen':r'kitchen(?! (?:staff|team|equipment|supplies|floor|utensils))','dish':r'dish ?washing|washing dishes','service':r'serve|table service|bus tables','front':r'front desk(?! (?:staff|team|manager))',
            'shoot':'photography','print':'photo prep(?:aration)?','rental':'rentals?','guide':'tour guide'}
# Nouns in an assignment list have different meaning from venue descriptions.
EVENT_CONTEXT=re.compile(r'\b(?:weddings?|special events?|banquets?|conferences?|receptions?|functions?|ceremonies|catering|festivals?|concerts?|events?)\b')
EVENT_ACTION=re.compile(r'\b(?:set[ -]?up|take[ -]?down|tear[ -]?down|break[ -]?down|clean[ -]?up)\b')
WORK_HEADER=re.compile(r'^(?:(?:job|position) (?:description|summary|overview|duties|responsibilities)|(?:main |core |daily |required |primary |essential |key |job )?(?:responsibilities|duties|functions|tasks|skills|requirements)|physical (?:requirements|demands)|english level|qualifications|work environment|skills required|we train)\s*:?',re.I)
NONWORK=re.compile(r'^(?:(?:local |area |company |host company |city |housing |cultural |community |travel |arrival |accommodation |employer )(?:amenities|description|information|attractions|activities|opportunities|instructions|benefits)|things to do|nearby attractions|employee perks|area overview|about (?:us|the (?:company|area|town|employer))|our (?:company|resort)|benefits|perks|job.specific benefits|free time|off duty|on.site amenities|types of cultural opportunities|personal recognition|local cultural offering)\s*(?::|$)',re.I)
TOURIST=re.compile(r'\b(?:in (?:your|their) (?:spare|free) time|you can (?:visit|explore|rent|go|buy|enjoy)|(?:guests|visitors|tourists|students) (?:can|may) (?:enjoy|visit|explore|rent|buy|take|go)|(?:visitors|tourists|guests) (?:take photos|enjoy|sample|can sample|rent|explore)|(?:we|the area|the park|our (?:company|resort)) (?:offer|provide|organize|host)s?|during (?:your|their) time off|off[ -]duty|free admission|days? off|our guests enjoy|things to do|nearby (?:you can|attractions))\b',re.I)


# A customer operating equipment or a colleague providing supervision is not
# an assignment to the applicant. Scope the subject to the current clause.
OTHER_ACTOR=re.compile(
    r'\b(?:guests?|customers?|visitors?|riders?|passengers?|tourists?|parents?|supervisors?|managers?|instructors?|technicians?|other (?:staff|employees)|maintenance staff|drivers?) '
    r'(?:(?:can|may|must|will|shall|should|also|alone|only|themselves|are responsible for|are required to|are allowed to|are trained to|to|who|are|can only) )*$')
CORE=re.compile(r'\b(?:primary|main|principal|core) (?:responsibilit(?:y|ies)|dut(?:y|ies)|roles?|tasks?|focus|functions?)\b|\b(?:primarily|mainly|responsible for|in charge of|majority of (?:your|the) (?:time|shift))\b')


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
    core_scope=False
    for line in work:
        # Preserve "On days off, you ..." as a single non-work clause.
        line=re.sub(r'\b(?:on (?:your )?days? off|during (?:your )?(?:free time|time off)|off[ -]duty|after work),', 'off duty',line,flags=re.I)
        # A waived talent threshold can be followed by a positive expectation.
        # Keep the action as context for an elliptical “but you must try”.
        line=re.sub(r"\b(?:do not|don['’]t) (?:need|have) to be (?:very )?good at ((?:sing(?:ing)?|danc(?:e|ing))(?: (?:and|or) (?:sing(?:ing)?|danc(?:e|ing)))?),? but (?:you )?(?:(?:are )?required to|must|need to) (?:try|participate)\b",
                    r'required to try \1',line,flags=re.I)
        if not reverse and re.fullmatch(r'(?:main|primary|core) (?:duties|tasks|responsibilities):?',line,re.I):
            core_scope=True
            continue
        if WORK_HEADER.search(line) or re.fullmatch(r'[A-Za-z ?/&-]{2,53}:',line):
            core_scope=False
        # "Fold as needed, collect ..." differs from "As needed, collect ...".
        line=re.sub(r'(?<=\w )(as needed|when required),\s+(?=(?:collects?|picks? up)\b)',r'\1; ',line,flags=re.I)
        # A trailing catch-all qualifies only the unspecified extra work.
        line=re.sub(r',\s+(?:and )?(?=(?:any )?other (?:duties|tasks|responsibilities)\b)','; ',line,flags=re.I)
        for chunk in re.split(r'[;!?]|\.(?!\d)|,\s+(?=(?:but |and )?(?:no |not |must |may |will |you ))|\s+(?:but|however|instead|while(?= (?:you|guests|visitors|supervisors|managers)\b)|and(?= (?:may|might|must|never|sometimes|occasionally|do not|will|if needed|when needed|as needed)\b))\s+',line.lower()):
            if chunk.strip() and not TOURIST.search(chunk):
                yield ('core tasks: ' if core_scope else '')+normalize_actions(chunk.strip())


def status(line,pos):
    context=line[max(0,pos-85):pos].split(',')[-1]
    context=re.sub(r'\bnot (?:limited|restricted|confined) to\b','',context)
    context=re.sub(r'\bno(?: [a-z]+){0,3} experience(?: is)?(?: needed|required|necessary)?','',context)
    if (re.match(r'^(?:(?:duties|core tasks): )?(?:no|do not|never|must not)\b',line) and ',' in line[:pos] and not re.search(r'\b(?:but|except|instead|must|will)\b',line[10:pos])
        or re.search(r'^[a-z /-]{1,48}:\s*(?:no|none|n/a)\b',line[pos:])
        or re.search(r'\b(?:no|never|not|without|exclude[sd]?|cannot|won.t|don.t|doesn.t|prohibited from|not permitted to)\b(?! only)[^.]{0,49}$',context)
        or re.search(r'^(?:no|not) |^(?:cash handling|sales|photography|[a-z ]{1,24}) (?:is |are )?(?:not (?:required|permitted|allowed)|prohibited|excluded)',line[pos:])):
        return 'excluded'
    if re.search(r'\b(?:may|might|occasionally|sometimes|possible|potentially|only if|if assigned|if trained|during peak (?:hours|periods)|on request|as backup|if needed|when needed|as needed|anywhere needed|wherever needed|when required|if required|depending on|as assigned|if requested|as necessary|as requested)\b',line):
        return 'conditional'
    return 'listed'


def affirmative(pattern,line):
    return any(status(line,m.start())!='excluded' for m in re.finditer(pattern,line))


# Retain the action and any frequency qualifier separately. An absence of
# artistic prerequisites says nothing about whether participation is expected.
LIVE_MODES={
    '唱歌或跟唱':r'sing(?:ing)?(?: along)?(?! (?:voice|ability|experience|skills?|talent|lessons?|classes?))',
    '舞蹈':r'dance(?! (?:floor|studio|hall|club|party|lessons?|classes?|experience|skills?|ability|talent))',
    '现场主持':r'(?:host|emcee|mc|present|announce)(?:s|ing)? (?:a |an |the |live |interactive |daily |stage |trivia |karaoke |talent )*(?:shows?|contests?|performances?|ceremonies|competitions?|trivia|karaoke)|(?:act|serve) as (?:an? |the )?(?:emcee|mc|host)',
    '带动观众':r'(?:engage|entertain|energize|involve|interact with|encourage|invite|lead|motivate|rally)(?:s|ing)? (?:the |our |a |an )?(?:audiences?|crowds?|spectators?)|(?:encourage|lead|invite|involve|prompt|facilitate)(?:s|ing)? (?:audience|crowd|guest|visitor) participation|(?:encourage|invite|lead|prompt|ask) (?:the |our )?(?:guests|customers|visitors) to (?:participate|join in|sing|dance|clap|cheer)|entertain (?:the |our )?(?:visitors|guests|customers)',
    '现场示范':r'(?:perform|give|lead|conduct|present|host|run) (?:a |an |the )?(?:live|interactive|on.stage) (?:[a-z]+ )?demo(?:nstration)?s?|demonstrate (?:the |a )?(?:routine|moves?|steps?|dance|tricks?)',
    '参与演出':r'(?:participate in|take part in|join|be part of|perform in|help with) (?:a |the |our |team |live |interactive |daily |stage )*(?:shows?|performances?|skits?|entertainment|routines?)',
}
LIVE_PATTERNS={label:re.compile(r'\b(?:'+pattern+r')\b') for label,pattern in LIVE_MODES.items()}
OCCASIONAL=re.compile(r'\b(?:occasional(?:ly)?|sometimes|from time to time|on occasion)\b')
WILLING=re.compile(r'\b(?:willing(?:ness)? to|comfortable (?:with )?|expected to participate|must (?:try|participate)|required to (?:try|participate)|need to (?:try|participate))\b')


def live_actions(line):
    if re.search(r'\b(?:on vacation|in your free time|after work|off hours|we are known for|our history|our founder|our company|our entertainers|our performers|we love to|you can watch|watch (?:a |the )?(?:show|performance))\b',line):
        return
    for label,rx in LIVE_PATTERNS.items():
        match=rx.search(line)
        if not match:
            continue
        before=line[:match.start()]
        if label in ('唱歌或跟唱','舞蹈') and re.search(
                r'\b(?:lights|aurora(?: borealis)?|birds|waves|shadows|flames|stars|trees) (?:can |sometimes |often |will )?$',before):
            continue
        if OTHER_ACTOR.search(before) or re.search(
            r'\b(?:guests|customers|visitors|tourists|audience|crowds?|children|fans|spectators|entertainers) (?:[^,;]{0,35})$',before
        ) and not re.search(r'\b(?:you|employees|applicants|staff) (?:must|will|may)\b',before):
            continue
        if re.search(r'\b(?:good at|talented at|experienced in|experience in|skills? in|good|great|professional|prior) (?:[a-z]+ (?:or|and) )?$',before) or re.search(
            r'\b(?:is a plus|is preferred|experience (?:is )?(?:needed|required)|is an advantage|is a bonus)\b',line):
            continue
        state=status(line,match.start())
        if state!='excluded' and (OCCASIONAL.search(line) or re.search(r'\b(?:optional|voluntary|if asked)\b',line)):
            state='conditional'
        yield label,state


def extract(pages):
    hits=defaultdict(lambda:defaultdict(set))
    core=defaultdict(set)
    modes=defaultdict(set)
    frequency=set()
    willingness=set()
    body=[]
    reverse=bool(re.search(r'(?:\n(?:State|Average Hours/Week|Pay Rate):\s*\n)', '\f'.join(pages)) and
                 re.search(r'(?:\b[A-Z]{2}\s*\nState:|USD [\d.]+\s*\nPay Rate:|\d+\s*\nAverage Hours/Week:)', '\f'.join(pages)))
    for page,text in enumerate(pages,1):
        # Carry only an unfinished negative auxiliary across a soft page break.
        if page>1 and re.search(r"\b(?:do not|must not|will not|never|don['’]t|won['’]t|not required to)\s*$",pages[page-2],re.I):
            text=re.sub(r'^\s*(?=(?:take|process|handle|ring|accept|verify|scan|collect|check|operate|greet)\b)','do not ',text,flags=re.I)
        # Physical order can change across pages of the same PDF. An inline
        # value is a stronger signal than a backwards label on another page.
        inline=re.search(r'(?im)^\s*(?:(?:company (?:arranged|recommended|provided housing)):\s*(?:yes|no)\b|estimated weekly cost:\s*(?:USD|\$))',text)
        lines=list(clauses(text,reverse and not inline))
        body.append(lines)
        for line in lines:
            for label,state in live_actions(line):
                hits['performance'][state].add(page)
                if state!='excluded':
                    modes[label].add(page)
                    if OCCASIONAL.search(line):
                        frequency.add(page)
                    if WILLING.search(line):
                        willingness.add(page)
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
                    # Carrying shopping bags is not baggage service. Deli
                    # counter orders do not establish full table service.
                    if key=='luggage' and re.search(r'\bbags?$',match[0]) and re.search(
                            r'\b(?:shopping carts?|grocery (?:items?|bags?)|groceries|bagging goods)\b',line):
                        continue
                    if key=='service' and 'order' in match[0] and re.search(
                            r'\b(?:(?:bakery|seafood|deli) counter|acc?ross (?:the )?counter|at (?:the )?counter)\b',line):
                        continue
                    if (key=='luggage' and re.search(r'\bbags?$',match[0]) and
                            re.search(r'\b(?:trash|refuse|waste|disposal|garbage|dumpsters?|recyclables?)\b',line)
                            and not re.search(r'\b(?:guests?|customers?|passengers?)\b',match[0])):
                        continue
                    # Taking a guest's picture as a courtesy is not a photo sales assignment.
                    if key in {'shoot','sales'} and re.search(
                            r"\b(?:offer(?:s|ing)? to|help (?:a |the )?(?:visitors?|guests?)|volunteer to) (?:take|snap) (?:a |their |group )?(?:pictures?|photos?)\b",line
                            ) and not re.search(r"\b(?:sell|sell(?:ing)? prints|packages?|souvenir|camera equipment|photo booth)\b",line):
                        continue
                    if OTHER_ACTOR.search(line[:match.start()]):
                        continue
                    if key=='linen' and PATTERNS['poolside'].search(match[0]):
                        continue
                    # Sales quotas and prior experience are distinct from selling or handling cash.
                    if re.match(r'(?:no )?(?:sales (?:targets?|quotas?|goals?)|sales experience|(?:cashiering|cash handling) (?:skills?|experience|training|background))\b',line[match.start():]):
                        continue
                    state=status(line,match.start())
                    hits[key][state].add(page)
                    if state=='listed' and CORE.search(line[:match.start()]):
                        core[key].add(page)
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
        if key=='orders':
            matches=[m[0] for n in evidence[state] for line in body[n-1]
                     for m in PATTERNS[key].finditer(line) if status(line,m.start())==state]
            channels=set()
            for match in matches:
                phone=re.search(r'\b(?:(?:tele)?phone|call[ -]?in)\b',match)
                pickup=re.search(r'\b(?:to[ -]?go|carry[ -]?out|take[ -]?(?:away|out)|pick[ -]?up|curbside)\b',match)
                channels.add(('电话' if phone else '')+('外带' if pickup else '') if phone or pickup else '柜台或远程')
            if channels:
                label='、'.join(sorted(channels))+'接单'
        if key=='service' and any(re.search(r'\b(?:clear(?:ing)?|bus(?:sing)?) (?:the |dirty |used )?(?:tables|dishes|plates)',line)
                                  for n in evidence[state] for line in body[n-1]):
            label='收台与清理餐具'
            if any(re.search(r'\b(?:take|taking) (?:food |customer |guest |drink )?orders\b',line) and
                   re.search(r'\b(?:bus(?:sing)?|clear(?:ing)?) (?:the |dirty |used )?(?:tables|dishes|plates)\b',line)
                   for n in evidence[state] for line in body[n-1]):
                label='点单、送餐与收台' if any(re.search(r'\bdeliver (?:food|meals|orders)\b',line)
                                    for n in evidence[state] for line in body[n-1]) else '点单与收台'
        if key=='demo' and any(re.search(r'\btastings?\b',line) and PATTERNS[key].search(line) for lines in body for line in lines):
            label='协助客人品尝产品'
        result.append(dict(code=key,label=label,pages=sorted(set().union(*evidence.values())),status=state,core_pages=sorted(core[key])))
        if key=='performance' and modes:
            result[-1].update(label='现场互动（'+'、'.join(modes)+'）',
                              modes={k:sorted(v) for k,v in modes.items()},
                              occasional_pages=sorted(frequency),willingness_pages=sorted(willingness))
    return result,body

# A title triggers questions, never an assertion about the assigned station.
SPECIALTIES = [
 ('onboard',r'(?:train|rail|ferry|boat|on[ -]?board) (?:bistro|restaurant|bar|dining|galley|food|catering|meal|beverage)|(?:bistro|dining|cafe|lounge) car (?:attendant|staff|server)|餐车',
  '列车或船上餐饮服务','分开核对上客前备货、途中供餐、停靠清洁、旅客离场后的待命与异地住宿。确认停靠地能否自由离开、返岗打卡、夜间接驳和基础宿舍是否照扣。','练习播报、路线和过敏原问答，确认谁负责售酒、核验证件及现金交接。','请给一轮脱敏打卡表。停靠等待、清洁和异地过夜怎样计薪与报销？','Could you share a redacted shift cycle and explain pay and reimbursement for layovers, cleaning and overnight stays?'),
 ('broadcast',r'announcer|广播员','信息播报与对客沟通','核对播报语言、临时变更和紧急消息的授权。','练习按稿播报和回答追问。','是否有讲稿、现场培训和应急交接？','Are scripts, onsite training and emergency handoffs provided?'),
 ('ride',r'(?:track|go[ -]?kart|race ?track|ride|attraction|roller coaster|zip[ -]?line) (?:attend[ae]nt|operator|marshal|host|staff|crew)|赛道|游乐设施',
  '游乐设施安全与游客引导','确认上下设施引导、安全口令、监护和设备操作分别由谁负责。岗位名无法确认是否需要驾驶、独立启停或维修。','准备练习解释限制、制止危险动作和向主管报告异常。请主管示范一段现场口令。','新人要做哪些安全检查？谁负责停机、疏散和复位？是否涉及驾驶，停运期间如何排班和计薪？','Which safety checks do new hires perform? Who stops the ride, evacuates guests and restarts it? Is driving involved, and how are shifts and pay handled during closures?'),
 ('facility equipment vehicle',r'facility technician|equipment technician|building maintenance|维修技工',
  '设施与设备维护','先区分例行检查、清洁和实际维修，向雇主和 Sponsor 核实操作范围。','注意听懂工单、工具说明和异常上报流程。','新人会接触哪些设备？哪些操作只由有资质人员承担，谁提供培训和防护？','Which equipment would I work with? Which tasks are restricted to qualified staff, and who provides training and protective equipment?'),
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
 ('arcade',r'arcade(?: attendant| associate| host| staff| worker| cashier| assistant)?|游戏厅',
  '游戏厅现场服务','核对协助顾客、收银与清洁分工，兑奖和设备维修需另行确认。','准备练习解释游戏规则、核对找零和向主管报告机器故障。','新人如何轮换接待、收银和清洁？谁负责退款、现金差额和机器故障？','How do new hires rotate between customer assistance, cashiering and cleaning? Who handles refunds, cash discrepancies and machine faults?'),
 ('games',r'game(?:s)? (?:attendant|operator|host|associate)|midway|prize|游戏|奖品',
  '游戏摊位与奖品兑换','核实游戏示范、推介、收款、兑奖和设备故障时的分工。','持续招呼游客和解释游戏规则较重复，争议处理更考验听力。','新人要主动招徕游客吗？是否有销售指标，谁处理兑奖争议？','Do new hires attract guests or have sales targets? Who handles disputes about prizes?'),
 ('recreation',r'recreation\w*|activity|activities|sports? attendant|event host|program leader|campground attendant|活动组织',
  '娱乐活动与场地服务','确认策划、带领、布置、清场各占多久，核对培训及责任范围。','独立主持、解释规则与器材布置的口语机会差别很大。','新人带活动还是负责布置和清场？天气变化时有什么替代任务？','Do new hires lead activities or handle setup and cleanup? How do plans change in bad weather?'),
 ('performance',r'mascot|entertainer|performer|costum\w* character|face paint\w*|henna|portrait artist|caricature artist|吉祥物|表演',
  '现场表演与创意互动','核对服装或材料、单场时长、休息安排、技能考核和额外销售任务。','无台词互动、舞台表演和面向顾客介绍服务的口语量不同。','每场持续多久？新人需要表演、与客人交流还是销售产品？','How long is each session? Do new hires perform, speak to guests or sell products?'),
 ('grounds',r'grounds\w*|landscap\w*|gardener|trail maintenance|maintenance (?:worker|assistant|staff)|场地维护|园艺',
  '场地维护与园艺','核对工作区域、体力负荷、工具授权、个人防护和坏天气安排。','任务分派和故障汇报可能多于游客对话，先问对客频率。','具体用哪些工具？谁负责安全培训，天气不佳时如何排班？','Which tools will I use, who trains me and what happens in bad weather?'),
 ('parking',r'parking|traffic attendant|停车',
  '停车与车流引导','分清引导、收费、巡查与驾驶，先向 Sponsor 确认具体职责。','现场引导常用短句，处理路线咨询和争议时需要临时应答。','需要驾驶车辆吗？路口引导、收费和清场的分工是什么？','Does the work involve driving? How are traffic directions, fee collection and closing duties assigned?'),
 ('poolside',r'(?:pool(?:side)?|beach|towel|cabana)(?: (?:/|and|&) (?:pool |beach )?deck| deck)? (?:attendant|assistant|host|server)|泳池服务',
  '泳池或休闲区服务','核实毛巾、躺椅与场地整理分工，单独确认水域安全责任。','练习解释设施规则和呼叫救生员的流程。','谁负责水域监护？是否需要救生认证，遇到恶劣天气如何排班？','Who supervises swimmers? Is lifeguard certification required, and how do weather closures affect shifts?'),
 ('luggage',r'bell(?:man|person|hop| attendant)|porter|luggage|baggage|行李',
  '行李与迎宾服务','确认行李单件上限、搬运协助、寄存交接和小费规则。','迎接、指路和介绍酒店服务能否轮到新人，应看具体分岗。','每班搬多少件，单件多重？有无推车或同事协助？','How many bags per shift, what is the weight limit and are carts or team lifts available?'),
 ('foodcraft',r'candy|chocolat\w*|fudge|ice cream|baker|bakery|donut|confection\w*|糖果|冰淇淋',
  '特色食品制作与柜台','核实制作、展示、包装、试吃推介和收尾分工，确认培训要求。','制作间偏团队协作，展示和柜台则偏口味推荐与顾客交流。','新人在制作间和柜台各做多久？需要现场展示或销售吗？','How much time is spent on production versus counter service? Are demonstrations or sales required?'),
 ('welcome complaints advice assist',r'guest services?|visitor services?|customer service|guest relations|greeter|迎宾|客服',
  '宾客接待与咨询','确认迎宾、咨询、排队引导和客诉处理的分工，在哪些情况下能请主管接手。','迎宾常用固定说法，临场解释政策和处理异议更依赖听力，先核实独立接待要求。','新人独立接待吗？哪些问题需转给主管？','Will I work with visitors independently? Which issues should be escalated to a supervisor?'),
 ('clean',r'janitor|sanitation attendant|cleaning attendant|清洁员',
  '场地与设备清洁','问清工作区、清洁流程、器材培训、用品配发和收尾交接。','看懂标签和听懂操作要求很重要，还要确认是否会轮到对客岗位。','主要清洁哪些区域或设备？谁示范操作，防护用品由谁提供？','Which areas or equipment will I clean? Who demonstrates the procedures and provides protective equipment?'),
 ('ticket',r'ticket\w*|admissions?|box office|售票|检票',
  '售验票与游客服务','核实票种、入场检票、改签退款和排队管理，确认对账责任。','解释优惠条件与处理退票的口语要求通常高于单纯扫描。','是售票还是扫码入场？谁负责退款和异常票据？','Will I sell tickets or scan them at entry? Who handles refunds and invalid tickets?'),
]
STANDARD = {'rescue':0,'front':1,'phone':1,'rooms':2,'linen':2,'service':3,'runner':3,'cafe':3,'barback':3,
            'kitchen':4,'dish':4,'ride':5,'cashier':6,'scan':6,'orders':6,'ordercheck':6,'sales':6,'stock':6}


# A role is a review focus, not an estimate of hours. Use specific actions
# before generic guest contact, admission or end-of-shift cleanup.
SAFETY=('rescue','ride')
SPECIFIC=('onboard','demo','shoot','print','dock','guide','animal','grounds','foodcraft','performance',
          'arcade','games','recreation','rental','luggage','poolside','parking','front','rooms','cafe','barback','kitchen',
          'equipment','facility','vehicle','alcohol','service','runner','linen','dish')
COUNTER=('orders','ordercheck','cashier','scan')
SUPPORT=('broadcast','ticket','sales',*COUNTER,'phone','stock','welcome','assist','advice','complaints','clean')


def profile(title, activities, defaults):
    active={t['code'] for t in activities if t['status']=='listed'}
    explicit={t['code'] for t in activities if t.get('core_pages')} & active
    disputed={t['code'] for t in activities if t['status'] in ('conflict','excluded','conditional')}
    # Keep all candidates so an incidental label ("Admissions", "Sales") does
    # not win solely because its regular expression occurred first.
    candidates=[]
    for keys,pattern,*item in SPECIALTIES:
        if keys.startswith('welcome') and re.search(r'front desk|front office|reception|concierge|night audit|hotel guest',title,re.I):
            pattern=r'(?!)'  # Do not match title. Retain as an action-based fallback.
        candidates.append((set(keys.split()),r'(?<![a-z])(?:'+pattern+r')(?![a-z])',(*item[:3],tuple(item[3:]))))
    for i,(pattern,*item) in enumerate(defaults[:-1]):
        candidates.append(({k for k,v in STANDARD.items() if v==i},pattern,tuple(item)))
    named=[(keys,item) for keys,pattern,item in candidates if re.search(pattern,title,re.I)
           and not (keys & disputed and not keys & active)]
    selected=None
    anchor=active & set(SPECIFIC)
    # Combine stations only when supported by listed actions. A slash in
    # the title alone does not prove rotation, tipped status or authority.
    joint=set()
    if 'event' in active and re.search(r'\b(?:banquet|wedding|meeting|event|conference|function)\s+(?:set[ -]*up|houseperson|porter|crew|production|attendant)|(?:布场|撤场)',title,re.I):
        joint={'event'}
        item=('宴会与活动布撤场','先核布撤场和活动支援是否不同价。按活动日、空档日、准备与撤场的实际打卡核算，临时支援不等于固定比例。','练习布置图、物资交接、客人需求及现场改动。',('布场和服务如何分班、分别计薪？整周混岗的加班如何计算？','How are event setup and service shifts assigned and paid? How is overtime calculated in a mixed workweek?'))
    elif 'onboard' in active:
        joint=active & {'onboard','service','cafe','alcohol','barback','kitchen','runner'}
        item=candidates[0][2]
    elif {'ticket','clean','cashier'} <= active and not (active & set(SPECIFIC)):
        joint={'ticket','clean','cashier'}
        item=('售验票、收银与场地清洁','分开核对售验票、收款和清洁的排班。确认散场后清扫、盘点和交接的计薪及离场时间。',
              '练习解释票种、核对付款、处理退换票，以及与同事协调清场。',
              ('每班在票务、收银和清洁各多久？谁处理退款和差账，散场后清扫到几点？',
               'How much time goes to tickets, checkout and cleaning each shift? Who handles refunds and discrepancies, and when does cleanup finish?'))
    elif {'luggage','poolside'} <= active:
        joint={'luggage','poolside'}
        station='泳池服务' if re.search(r'\bpool(?:side)?\b|泳池',title,re.I) else '休闲区服务'
        item=('行李接待与'+station,'核实行李搬运、寄存和毛巾躺椅服务的分班，分别确认小费资格和恶劣天气安排。',
              '练习解释寄存手续、引导客人和报告水边异常。',
              ('行李与休闲区各有多少班，各自有小费吗？谁负责水域监护，需要救生认证吗？',
               'How are luggage and pool or deck shifts split and tipped? Who watches swimmers, and is lifeguard certification required?'))
    elif len(active & {'service','cafe','barback'})>=2:
        joint=active & {'service','cafe','barback'}
        labels=[name for key,name in [('service','餐厅前场'),('barback','吧台支援'),('cafe','饮品制作')] if key in joint]
        item=('、'.join(labels),'分开核对各工位的时薪、实际轮岗、小费分池和培训。核实收款、补货与收台的分工。',
              '准备复述饮品要求、处理点单差错和与同事交接桌号。',
              ('新人各工位每周几班，吧台支援具体做什么？各工位的培训、时薪和小费分配有何差别？',
               'How many shifts are assigned per station? What does bar support involve, and how do training, pay and tip sharing differ?'))
    if joint and not (explicit & set(SPECIFIC) - joint - {'runner'}):
        candidates.insert(0,(joint,r'(?!)',item))
    else:
        joint=set()
    # A counter transaction is more specific than a greeting or picking up a phone.
    # Preserve explicitly assigned specialist work and safety duties above it.
    transactions=active & set(COUNTER)
    counter=transactions and (transactions & explicit or not explicit or explicit <= {'welcome','phone','assist'})
    # Do not let collecting payments eclipse directly stated table duties.
    if 'service' in active and title and re.search(r'\b(?:servers?|waiters?|waitress(?:es)?)\b|服务员',title,re.I) and not (transactions & explicit or transactions & {'orders','ordercheck'}):
        counter=False
    if counter and not joint and not (explicit & set(SPECIFIC)) and not (anchor - {'service','runner'}) and not (anchor and re.search(r'banquet|bistro|[Cc]af[ée]',title,re.I)):
        if transactions & {'orders','ordercheck'}:
            name=next((t['label'] for t in activities if t['code']=='orders' and 'orders' in transactions),'订单核对')
            if 'cashier' in transactions:
                name+='与收银'
            channel='电话' if '电话' in name else ''
            item=(name,'确认接单渠道、订单复核、交付和收款分别由谁负责。先问清错单、退款和交班流程。',
                  '练习复述品项、数量、金额及取单时间，核实听不清或订单有误时能否转给主管。',
                  ('新人需要独立'+channel+'接单、核单或收款吗？错单和退款由谁处理？',
                   'Will I take orders'+(' by phone' if channel else '')+', verify them or handle checkout independently? Who handles errors and refunds?'))
            candidates.insert(0,(transactions,r'(?!)',item))
        elif 'cashier' in transactions:
            candidates.insert(0,(transactions,r'(?!)',tuple(defaults[6][1:])))
        else:
            item=('商品扫码','确认是库存扫码、取货核对还是柜台操作。','核实条码异常时的交接流程。',
                  ('扫码后由谁核对商品与收款？','Who verifies items and handles payment after scanning?'))
            candidates.insert(0,(transactions,r'(?!)',item))
    else:
        transactions=set()
    for pool,reason,check_title in [(active & set(SAFETY),'原件列出安全或乘客引导职责',False),
                                    (joint,'按多项明确的工位动作核对分工',False),
                                    (transactions,'按订单或结账动作核对分工',False),
                                    (explicit,'岗位说明直接标注职责',False),
                                    (active,'按具体工作动作归类',True)]:
        if check_title and named:
            keys,item=next(((ks,v) for ks,v in named if ks & active),named[0])
            if not (anchor and keys <= {'ticket','welcome','assist','complaints','advice','clean'}):
                selected=(keys,item,'title','按岗位名称与已列任务核对')
                break
        key=next((k for k in SAFETY+SPECIFIC+SUPPORT+(('event',) if 'event' in joint else ()) if k in pool),None)
        if key:
            keys,item=next((ks,v) for ks,_,v in candidates if key in ks)
            selected=(keys,item,'title' if (keys,item) in named else 'duties',reason)
            break
    keys,item,basis,reason=selected or (set(),defaults[-1][1:],'unknown','')
    for t in activities:
        if t['status']!='listed':
            level=t['status']
            why={'conditional':'仅在特定条件下可能安排','excluded':'原文为否定或非必需','conflict':'不同条款互相矛盾'}[level]
        elif t['code'] in keys and not (keys & explicit and t['code'] not in explicit and t['code']=='stock'):
            level,why='primary',reason
        elif t['code'] in SAFETY or t['code']=='incident':
            level,why='safety','涉及安全责任，需单独核实'
        else:
            level,why='support','另列的工作动作，频率需核实'
        t.update(priority=level,reason=why)
    order=['primary','safety','support','conditional','conflict','excluded']
    activities.sort(key=lambda t:order.index(t['priority']))
    return (*item,basis)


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
    # A grocery posting can list mutually exclusive department descriptions.
    # Do not let one department's service language stand for the whole job.
    grocery=bool(re.search(r'\b(?:grocery(?: store)?|supermarket) (?:clerk|staff|associate|worker)s?\b',title,re.I))
    departments=[]
    if grocery:
        text=' '.join(' '.join(pages).lower().split())
        if re.search(r'\b(?:service clerk|cashier)s?\b',text):
            departments.append('收银服务')
        for pattern,label in [('deli','熟食'),('bakery','烘焙'),
                              ('produce','果蔬'),('seafood','海鲜'),('grocery','杂货'),('meat','肉类')]:
            if re.search(r'\b(?:'+pattern+r') (?:clerk|department)s?\b',text):
                departments.append(label)
        if len(departments)>1:
            for task in tasks:
                if task['code'] in ('service','cashier','stock','kitchen','orders','scan') and task['status']=='listed':
                    task['status']='conditional'
                    if task['code']=='service':
                        task['label']='柜台接单或交付'
    name,work,language,question,basis=profile(title,tasks,defaults)
    if grocery and not any(t['priority'] in ('primary','safety') and t['code'] in SAFETY for t in tasks):
        for task in tasks:
            if task['priority']=='primary' and task['code'] in ('clean','service','kitchen'):
                task.update(priority='support',reason='另列的工作动作，频率需核实')
        name,work,language,question,basis=('超市零售与部门分工',
            '确认具体部门和跨部门支援范围，核实培训、低温环境、刀具及设备的操作限制。',
            '收银、柜台接单与后台补货的英语使用量不同。问清新人通常分到哪个部门，是否有对客班次。',
            ('到岗时如何分配部门？遇到未获准的设备操作能否调整任务，最早班次何时开始？',
             'How are departments assigned on arrival? Can restricted equipment tasks be reassigned, and when does the earliest shift start?'),'title')
    listed_codes={t['code'] for t in tasks if t['status']=='listed'}
    if (re.search(r'\b(?:caf[ée] support|coffee shop support|barista)\b',title,re.I)
            and 'dish' in listed_codes and listed_codes.intersection(('clean','rooms'))
            and not listed_codes.intersection((*SAFETY,'service','barback','onboard','cafe'))):
        name,work,language,question,basis=('咖啡店清洁与后场支援',
            '正文包含洗碗和清洁。请核实垃圾搬运、补货、收尾工时与轮岗安排，不能仅凭岗位名推定独立制作咖啡。',
            '先问新人每天对客多久，清洁、后场协作与点单接待的英语使用量可能相差很大。',
            ('新人每班清洁、洗碗、对客和制作饮品各占多久？最晚何时结束收尾？',
             'How much time do new hires spend cleaning, washing dishes, helping guests and preparing drinks? When does closing work finish?'),'duties')
        for task in tasks:
            if task['code'] in ('dish','clean','rooms') and task['status']=='listed':
                task.update(priority='primary',reason='原件列明的后场任务')
        tasks.sort(key=lambda t:t['priority']!='primary')
    profile_question=question
    if basis=='duties':
        name+='（按职责推断）'
    lines=[]
    if len(departments)>1:
        lines.append('文件列出'+ '、'.join(departments)+'等分工。先确认本人分配和支援范围，不把所有任务当作同一班次的要求。')
    primary=[t for t in tasks if t['priority']=='primary']
    if basis=='title' and not primary and not departments:
        lines.append('岗位方向仅据职位名提出。原件尚无对应的明确主责，需请主管确认分工。')
    if primary:
        lines.append('优先核实 · '+'、'.join(t['label'] for t in primary)+'。'+primary[0]['reason']+'，不代表工时占比。')
        if primary[0]['code']=='ride':
            labels=[
              (r'\b(?:assist|help|direct|guide)(?:s|ing)? (?:guests|customers|riders|passengers|visitors)', '游客引导'),
              (r'\b(?:instructions?|rules?|procedures?|regulations?)\b','安全说明或规则执行'),
              (r'\b(?:monitor|oversee)(?:s|ing)?\b','运行看护'),
              (r'\b(?:restraints?|seat ?belts|lap bars?)\b','约束装置核查')]
            for page,paragraphs in enumerate(body,1):
                checks=[label for pattern,label in labels if any(re.search(pattern,line) and
                        any(status(line,m.start())=='listed' and not OTHER_ACTOR.search(line[:m.start()])
                            for m in PATTERNS['ride'].finditer(line)) for line in paragraphs)]
                if checks:
                    lines.append(f'第 {page} 页 · 设施职责涉及'+'、'.join(checks)+'。')
            if any(t['code']=='ticket' and t['status']=='listed' for t in tasks):
                lines.append('同列票务动作，核实是否只收票、是否经手现金及如何交接。')
    for state,heading in [('listed','原件任务'),('conditional','可能安排'),('excluded','否定或非必需条款'),('conflict','正反条款需复核')]:
        group=[t['label']+'（第 '+'、'.join(map(str,t['pages']))+' 页）' for t in tasks if t['status']==state]
        if group:
            lines.append(heading+' · '+'、'.join(group)+'。')
    listed=[t for t in tasks if t['status']=='listed']
    if len(listed)>=2:
        lines.append('同一材料列出多项任务，不能由条目数推断轮岗占比或确定每天都做。')
        if not primary and basis=='unknown':
            selected=listed[:4]
            question=('新人在'+'、'.join(t['label'] for t in selected)+'各花多少时间？能否发一周样例班表？',
                      'How much time do new hires spend on '+', '.join(LABELS[t['code']][1] for t in selected)+'? Could you share a sample week?')
    active={t['code'] for t in tasks if t['status'] in ('listed','conditional')}
    if 'poolside' in active and 'rescue' not in active:
        lines.append('毛巾、座椅或场地服务不能证明承担救生职责。核实监护人员、紧急呼叫和户外防护。')
    if re.search(r'\bbar[ -]?back\b|吧台支援',title,re.I) and not any(t['code']=='barback' for t in tasks):
        lines.append('岗位名提到吧台支援，原件未明确该工位的具体任务。确认是否只补货清洁，不能由此推定调酒、售酒或参加小费分池。')
    for n,paragraphs in enumerate(body,1):
        if any(re.search(r'\bmay be promoted to\b|\bpromotion (?:is )?not guaranteed\b',line) for line in paragraphs):
            lines.append(f'第 {n} 页 · 晋升有条件，不能用晋升后的工种、时薪或小费估算起始收入。')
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
    live=next((t for t in tasks if t['code']=='performance' and t.get('modes')),None)
    if live and 'performance' in active:
        if live['occasional_pages']:
            lines.append('第 '+'、'.join(map(str,live['occasional_pages']))+' 页 · 至少一项互动写明偶尔参与，不能据此推断每班次数或可以自行拒绝。')
        if live['willingness_pages']:
            lines.append('第 '+'、'.join(map(str,live['willingness_pages']))+' 页 · 材料提到参与意愿或尝试要求。才艺水平和是否需要参与应分开确认。')
        language+=' 建议模拟边工作边用英语招呼顾客、邀请互动及应对冷场，确认是否有固定台词。'
        if name.startswith('零售'):
            name='零售销售与现场互动' if live['status']=='listed' else '零售销售（可能参与现场互动）'
            work='区分推介销售、现场互动、补货清洁与收银权限。确认培训、练习和闭店收尾如何计时。'
        if not active & {'ride','rescue','alcohol'} and question==profile_question:
            question=('新人必须参加哪些现场互动？是团队配合还是独立上场，每班几次？能否举例说明台词、培训和排练如何计薪？',
                      'Which live activities are required for new hires? Are they solo or with the team, and how often per shift? Could you share a sample script and explain pay for training and rehearsals?')
    if 'ride' in active and not any(t['priority']=='primary' and t['code']=='ride' for t in tasks):
        lines.append('若参与设施引导，单独确认安全培训、停机权限及异常交接流程。')
    if 'incident' in active:
        lines.append('如需参与异常响应，先确认谁有权停止作业、通知主管和组织疏散。提到故障不等于要亲自维修。')
    if primary and primary[0]['code'] in SAFETY:
        # A general rota, admissions, beverage or sales question must not
        # displace a safety question even when several departments are listed.
        question=profile_question
        if primary[0]['code']=='ride' and re.search(r'\b(?:track|go[ -]?kart|race ?track)\b|赛道',title,re.I):
            name='赛道及'+name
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
