"""Role prompts describe due diligence. Only evidence found in the offer is a fact."""
import re

# Title, review, language, questions (Chinese / English)
ROLES = [
 (r'lifeguard|life guard|aquatic|救生员', '救生员与水上设施',
  '核实深浅水分岗、距离单位、限时、复训与未通过的处理。若还要求药检、笔试或体能测试，先确认补考、转岗与床位是否保留。',
  '高频重复指令与紧急沟通的要求差异很大。请主管给一段典型安全广播和一个需制止游客的场景，评估能否听懂并及时回应。',
  ('请书面确认水试的距离、单位和深浅水标准。未通过能否补考或转岗，工资及住宿会怎样变化？',
   'What are the exact swim distances, units and test standards for my assignment? If I fail, is a retest or reassignment possible, and what happens to my pay and housing?')),
 (r'front desk|front office|reception|guest service|concierge|night audit|前台', '酒店前台与宾客服务',
  '分清接待、账务、电话、夜审与客房支援。分段班会增加往返次数，最晚离场以交接结束为准。若需独立处理投诉，核对谁负责支援。',
  '电话预订、入住和投诉各需要不同的听力与表达。先问培训后能否独立接电话，实际每班有多少时间在前台。',
  ('新人一周在前台、客房和洗衣房各排多久？最晚一班何时结束，有无分段班？',
   'How many hours do new hires spend at the front desk, in housekeeping and in laundry? When does the latest shift end, and are there split shifts?')),
 (r'housekeep|room attendant|laundry|cleaner|custodi|客房|保洁|洗衣', '客房与清洁',
  '核实按小时或按件计酬、每日房间量、返工与等候时间、搬运要求、清洁用品培训和防护。入住率变化可能改变班次。',
  '以领班分工、房态交接和客人临时需求为主的可能性较高，需确认是否有对客轮岗。',
  ('按小时还是按房间付薪？淡季通常排几间房，返工和等候如何记录？',
   'Is pay hourly or per room? How many rooms are typical in slow weeks, and how are rework and waiting time recorded?')),
 (r'server|waiter|waitress|bartend|busser|bus person|barista|服务员', '餐厅前场',
  '先分开基础时薪、预估小费、服务费与分摊。看是否轮到高峰桌区，开店准备、收尾、培训及制服扣费都要问。',
  '点单与处理过敏、投诉或账单争议需要不同程度的交流。核实新人是否先从传菜、收台开始。',
  ('不含小费的基础时薪是多少？如何分配桌区、小费、培训和收尾班？',
   'What is the base wage before tips, and how are sections, tip sharing, training and closing shifts assigned?')),
 (r'cook|kitchen|dishwash|food|culinary|pizza|餐饮|厨房|洗碗', '餐饮与后厨',
  '核对备餐、洗碗和收尾的占比，是否供餐或扣餐费，核实刀具、热源岗位的培训及夜间离场安排。',
  '忙时短口令与长对话机会不同。问是否有轮岗到点单、出餐或对客区域的机会。',
  ('新人会被分到哪个工位？收尾时间如何计薪，工作餐是否扣款？',
   'Which station will I start at, how is closing time paid, and are meals deducted from pay?')),
 (r'ride|attraction|exhibit|admission|park attendant|游乐|设施|检票', '乐园与设施运营',
  '确认停运或天气影响时是否安排替代任务、哪些检查需要认证、收尾和闭园后员工车时间。',
  '反复说明安全规则、核对入场与处理游客异议的机会取决于分配的具体设施。',
  ('遇到天气停运或客流少时会有哪些带薪替代工作？',
   'What paid duties are available during weather closures or low-attendance periods?')),
 (r'cashier|retail|sales|merchandis|store|收银|零售', '零售与收银',
  '查收银、补货和仓储的排班比例，培训、盘点、错账处理以及末班车。',
  '销售问答、退换货与后台理货的对话量相差很大，问清每周分别有多少班。',
  ('新人会被分配到收银还是补货？关店盘点通常几点结束？',
   'Will I handle checkout or stock work, and when does inventory usually finish on closing shifts?')),
 (r'.*','一般岗位','确认主要职责、临时调岗、培训是否计薪、体力要求、最晚离场和交通。',
  '把岗位名换成一个真实班次来判断。分别问与顾客、同事和主管交流的时间。',
  ('能否提供新人一个典型班次的职责、培训安排和实际离场时间？',
   'Could you describe a typical shift for a new hire, including training, duties and actual finish time?'))
]

# Never quote private document text into a report. These are targeted leads, not new contract terms.
SIGNALS = [
 (4,r'pre[- ]employment drug (?:screen|test)|drug test required:\s*yes','入职药检条款，确认时间、费用和等待期间的排班。'),
 (4,r'written (?:and|&) (?:swim|practical)|practical and written','笔试与实操考核，核实补考次数及培训失败后的去向。'),
 (4,r'CPR|first aid','涉及急救或 CPR，请区分必备证书、到岗培训与加分项。'),
 (4,r'split shifts?', '涉及分段班，核实中间空档及一天往返次数。'),
 (4,r'work(?:ing)? outdoors|direct sunlight','涉及户外工作，核实轮换、休息和天气变化时的安排。'),
 (4,r'phone calls?|answer (?:the )?(?:telephone|phone)|wake up calls?', '有电话相关任务，核实是否独立接听与支援流程。'),
 (5,r'(?:schedules?|hours|shifts|work)[^.]{0,100}?(?:weather|attendance|occupancy rate)|weather (?:closures|may affect)','天气、客流或入住率相关条款需要与淡季排班交叉核对。'),
 (6,r'shared kitchen|communal kitchen|common kitchen','出现共用厨房说明，核实开放时段、储物空间和可否做饭。'),
 (6,r'housing.*?deduct|rent.*?deduct|deducted from (?:the )?(?:associate|paycheck|pay check)','检查扣租周期，避免先预付又从工资重复扣除。'),
 (7,r'employee shuttle|employer.provided transportation|bus provides|transportation to work','查员工交通的运营日期、乘车资格、上下车地点与闭店末班。'),
 (8,r'meal plan:\s*not available','没有统一餐食计划，需自理餐费。'),
 (11,r'second job availability:\s*no','材料对二工持否定或不乐观态度，避免用它填补主岗缺口。'),
 (12,r'picnics|associate.only|bus trips|movie nights','文件提到员工活动，需确认当季日程、交通和额外费用。')
]


def evaluate(fields,text):
    title=fields.get('role') or ''
    _,name,work,language,question=next(r for r in ROLES if re.search(r[0],title,re.I))
    pages=re.split(r'\f',text or '')
    signals={}
    for section,pattern,check in SIGNALS:
        for idx,page in enumerate(pages,1):
            if re.search(pattern,' '.join(page.split()),re.I):
                signals.setdefault(section,[]).append(('第 %d 页 · '%idx if len(pages)>1 else '原文线索 · ')+check)
                break
    details=[
      (4,r'out of pocket expense of (?:roughly |about )?\$([\d.]+\d)', '个人装备估计另付 ${0}。与制服费分开，按实际采购价核算。'),
      (4,r'(?<!not )standing for (?:the )?entire shift', '有全班站立的要求，核实休息、轮换与体力限制。'),
      (4,r'lifting requirement:\s*(\d+)\s*lbs?', '搬抬栏标注 {0} 磅，具体任务与协助条件要分别核实。'),
      (4,r'tread water for (\d+) min(?:utes?)? without using your (?:hands|arms)', '材料提到不用手臂踩水 {0} 分钟，核实连续游、潜水取物与出水要求。'),
      (4,r'minimum of (\d+) days with their home department prior to the request','申请转部门前需在原部门至少 {0} 天，还要核实审批和替代岗位。'),
      (5,r'([a-z]+)[-–]([a-z]+): Locations are open (\d+) days a week with varying hours between (\d+ [ap]m) and (midnight|\d+ [ap]m)', '{0} 至 {1} 场所每周营业 {2} 天，时段 {3} 至 {4}。营业时间不能当作个人排班。'),
      (5,r'Beginning (\w+): [^.]{1,65}waterpark is closed', '材料写从 {0} 起水上乐园关闭，核实秋季改岗、周末班与住宿。'),
      (6,r'Suggested Occupancy Per Room:\s*(\d+)\s*[-–]\s*(\d+)', '建议每间 {0}–{1} 人，分房与室友选择需另核。'),
      (6,r'(\d+) hours to depart [^.]{1,80}housing after their last day of work', '最后一个工作日后 {0} 小时内搬离。安排旅行、失岗或提前离开时都要考虑备用住宿。'),
      (6,r'laundry machines are available and free for resident use','住宿区列明洗衣机免费使用，核实洗涤用品由谁承担。'),
      (7,r'employer-provided transportation is free of charge','文件列员工通勤车免费。不要据此推定机场接送或公共交通也免费。'),
      (7,r'with a valid [^.]{1,55}associate ID[^.]{1,100}transit system free of charge','当地公交优惠与有效员工证有关，确认当季适用线路及拿证前的费用。'),
      (11,r'extra hours.{1,200}late august and early september','文件提到 8 月下旬至 9 月上旬部分部门或有额外班次，需核准本人项目日期。')
    ]
    for section,pattern,template in details:
        for idx,page in enumerate(pages,1):
            found=re.search(pattern,' '.join(page.split()),re.I)
            if found:
                signals.setdefault(section,[]).append(('第 %d 页 · '%idx if len(pages)>1 else '原文线索 · ')+template.format(*found.groups()))
                break
    return dict(name=name,work=work,language=language,question=question,signals=signals)
