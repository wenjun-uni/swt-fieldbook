"""Unit-aware facts. Only fixed labels and numbers can reach a public report."""
import re

OPS = {">=": (">=", "≥", "at least", "no less than", "minimum of", "minimum", "min"),
       "<=": ("<=", "≤", "at most", "no more than", "up to", "maximum of", "maximum", "max"),
       ">": (">", "more than", "over", "above"), "<": ("<", "less than", "under", "below"),
       "~": ("~", "≈", "around", "about", "approximately", "approx.", "roughly", "estimated")}
OP = {word: op for op, words in OPS.items() for word in words}
NUM = r"(?:\d{1,3},\d{3}|\d{1,6})(?:\.\d+)?(?!\d|[.,]\d)"
CUR = r"(?:usd\s*\$?|\$)\s*"
QUOTE = re.compile(r"(?:(%s)\s*)?(?:%s)?(%s)(?:\s*(?:-|–|—|to\b)\s*(?:%s)?(%s)|\s*(\+)(?!\s*[a-z$]))?" %
                   ("|".join(re.escape(x) for x in OP), CUR, NUM, CUR, NUM))
HOUR = r"(?:(?:/|per |an )\s*(?:h|hr|hour)|hour)\b"
WEEK = r"(?:/|per |a |each )\s*(?:week|wk)\b|weekly\b"
HOURS = re.compile(r"(?:(?:estimated|minimum|maximum|guaranteed|expected|average|avg\.?|min|max|typical) )*(?:number of )?(?:weekly )?(?:hours|hrs)(?:\s*(?:per |/)\s*(?:week|wk))?")
RENT = re.compile(r"(?:(?:estimated|weekly|monthly|daily|housing|accommodation) )*(?:rent|cost|housing|accommodation|housing fee)(?: per (?:week|month|day)| \(weekly\)|/(?:week|wk|month))?")
WAGES = re.compile(r"(?:(?:base|hourly) )*(?:pay rate|pay|wage|rate|salary)(?: per hour)?")
LABELS = dict(hours=(2,"周工时"), rate=(2,"工资报价"), bonus=(9,"附条件奖金"), uniform=(4,"制服费"),
              gear=(4,"用品或装备费"), rent=(6,"住宿报价"), deposit=(6,"押金"), distance=(7,"通勤距离"),
              fees=(6,"其他费用"), utilities=(6,"水电等费用"), trainingHours=(4,"培训周工时"), previousHours=(2,"往年周工时"))
BASIS = dict(average="平均", estimated="预计", guaranteed="书面保障", person="按人", room="整房",
             unknown="", conditional="不计入固定收入", base="基础", included="含浮动收入",
             partial="缴款总额含费用，核实实际可退金额", component="总额中的押金部分，核实退还条件",
             included_fee="包含在缴款总额中，勿重复扣除", refundable="标注可退，需核实条件", nonrefundable="不可退", seasonal="分时段", separate="单独核实")
UNITS = {"h/week":" 小时", "USD/week":" 美元/周", "USD/month":" 美元/月", "USD/day":" 美元/天",
         "USD/hour":" 美元/小时", "USD":" 美元", "mi":" 英里", "km":" 公里", "unknown":"（单位待核）"}


def waived(line):
    """Only an explicit waiver in the deposit clause. A refund is a separate question."""
    return bool(re.search(r'\b(?:no (?:security |housing |rental )?deposit (?:is )?required|'
                          r'(?:security |housing |rental )?deposit(?: of)?(?: (?:usd\s*|\$)\s*[\d.,]+)? '
                          r'(?:(?:is|will be) )?(?:not required|waived)|'
                          r'(?:usd\s*|\$)\s*[\d.,]+ (?:security |housing |rental )?deposit (?:is |will be )?(?:not required|waived))\b',line))


def quote(s):
    m = QUOTE.match(s.strip())
    if not m:
        return None
    convert = lambda t: float(t.replace(",", ""))
    op = "range" if m[3] else ">=" if m[4] else OP.get(m[1], "=")
    if op == "=":
        suffix = s.strip()[m.end():]
        if re.match(r"\s*(?:or (?:less|fewer)|maximum|max\b)",suffix):
            op = "<="
        elif re.match(r"\s*(?:or more|minimum|min\b)",suffix):
            op = ">="
    return op, convert(m[2]), convert(m[3]) if m[3] else None


def join_wrapped(lines):
    """Join continuations before pairing values and labels on the same page."""
    out = []
    for line in lines:
        if out and ":" not in line and (
            re.search(r"(?i)(?:[$<>≥≤~]|^usd|deposit of|(?:at least|up to)|base pay is)$",out[-1]) and re.match(r"(?:=?\s*[$.\d]|USD)",line)
            or re.search(r"\d",out[-1]) and re.match(r"(?i)^(?:per (?:person|room|week|day|month|hour|unit|student|bed|employee|apartment)|(?:not )?(?:including|inclusive of|with|includes?) (?:\w+ ){0,2}(?:tips?|gratuity|gratuities|bonus|commissions?|service charges?)|(?:tips?|gratuities|bonus|commissions?|service charges?) (?:are |is )?included|plus tips|\+ tips|hours? per week)\b",line)
        ):
            out[-1] += " "+line
        else:
            out.append(line)
    return out


class Terms:
    def __init__(self, put, warn):
        self.items = []
        self.put, self.warn = put, warn

    def add(self, key, q, unit, basis, page):
        op, value, high = q
        section, title = LABELS[key]
        text = f"{value:g}–{high:g}" if high is not None else ("" if op == "=" else op)+f"{value:g}"
        note = BASIS[basis]
        if key == "rent" and not note:
            note = "核对每人应付额"
        if key == "hours" and basis != "guaranteed":
            note = (note+"，" if note else "")+"未据此认定保底"
        message = title+" "+text+UNITS[unit]+("（"+note+"）" if note else "")
        item = dict(key=key, op=op, value=value, unit=unit, basis=basis, page=page, section=section, message=message)
        if high is not None:
            item["high"] = high
        if item not in self.items:
            self.items.append(item)

    def hours(self, label, value, line, p):
        if "last year" in label and "hours" in label:
            key = "previousHours"
        elif label in ("hours per week during training period", "training hours per week", "training hours/week"):
            key = "trainingHours"
        elif HOURS.fullmatch(label):
            key = "hours"
        else:
            m = re.match(r"(?:(you (?:can expect to|will) work|we expect|average|expected|estimated|guaranteed|we guarantee|you are guaranteed) )?(.+?)\s*(?:hrs?|hours?)\s*(?:"+WEEK+r")(.*)", line)
            if not m or not QUOTE.fullmatch(m[2].strip()):
                return
            label, value, key = m[1] or "", m[2], "hours"
            if re.match(r"\s*(?:in |during |mid-|from |through |for |until |before |after )", m[3]):
                self.warn("seasonal_hours","分时段工时需按实际到离岗日期核实。",[p])
                self.add(key,quote(value),"h/week","seasonal",p)
                return
        q = quote(value)
        if not q or re.search(r"day|/mo|month|shift|\d:\d|bi-?weekly|\$|usd",value):
            return
        op, n, high = q
        if max(n, high or 0) > 168 or high is not None and high < n:
            self.warn("invalid_hours","周工时数字异常，需核对原件。",[p])
            return
        kind = label+" "+value.split(". ")[0]
        guarantee = "guarantee" in kind and not re.search(r"estim|not |no |never |non-|cannot ",kind)
        basis = "guaranteed" if guarantee else "average" if re.search(r"average|avg",kind) else "estimated"
        if op == "=" and re.search(r"\b(?:min(?:imum)?|max(?:imum)?)\b",kind):
            op = ">=" if "min" in kind else "<="
        self.add(key,(op,n,high),"h/week",basis,p)
        if key != "hours":
            if op == "=":
                self.put(key,n,p)
        elif guarantee:
            if op in ("=",">=","range"):
                self.put("guaranteed",n,p)
        elif op == "range":
            self.put("hoursLow",n,p)
            self.put("hoursHigh",high,p)
        elif op in (">=","<="):
            self.put("hoursLow" if op == ">=" else "hoursHigh",n,p)
        elif op == "=":
            self.put("hours",n,p)

    def costs(self, label, value, line, p):
        if RENT.fullmatch(label) and re.search(r"rent|housing|accommodation|per week|estimated weekly",label):
            rent = value
        else:
            m = re.search(r"\b(?:rent|housing|accommodation)(?: costs?| is| will (?:be|cost))\s+((?:(?:up to|approximately|about|around|estimated) )?(?:usd|\$).*)",line)
            rent = m[1] if m else ""
        q = quote(rent)
        if rent in ("free","provided free","no charge"):
            self.put("rent",0,p)
        elif q:
            s = (label if RENT.fullmatch(label) else "")+" "+re.split(r"[,;] | and | plus | \+ ",rent)[0]
            s = re.sub(r"/\s+","/",s)
            unit = "USD/month" if re.search(r"month|/mo\b",s) else "USD/day" if re.search(r"daily|night|/day|per day",s) else "USD/week" if re.search(WEEK,s) else "USD"
            basis = "room" if re.search(r"(?:per |/|each )(?:room|unit|apartment|house)\b",s) else "person" if re.search(r"(?:per |/|each )(?:person|bed|student|participant|employee)\b",s) else "unknown"
            self.add("rent",q,unit,basis,p)
            if basis == "room":
                self.warn("per_room","整房报价未作为个人周租。请确认每人应付额。",[p])
            elif q[0] == "range":
                self.warn("rent_range","住宿价格有区间，需确认房型及实际周租。",[p])

        deposit = re.search(r"\bdeposit(?: amount)?(?: of| is(?: required)?| will be(?: required)?| required)?\s*[:=-]?\s*(.*)",line)
        if label in ("deposit","housing deposit","security deposit","housing deposit amount","amount of deposit"):
            d = value
        elif deposit and not re.search(r"\b(?:direct|key|uniform|equipment|bike|bicycle|cash|damage to equipment) deposit",line):
            d = deposit[1]
        else:
            d = ""
        q = quote(d)
        if not q:
            pre = re.search(r"("+CUR+NUM+r") (?:non[- ]?)?(?:refundable )?(?:housing |security )?deposit\b",line)
            # A stated return ("refund the $... security deposit") is a
            # refund amount, not another deposit to collect from the tenant.
            if pre and re.search(r"\b(?:return|refund|repay|release) (?:the |your |a )?$",line[:pre.start()]):
                pre = None
            q = quote(pre[1]) if pre else None
        if waived(line) and not re.search(r"\b(?:key|uniform|equipment|bike|direct) deposit",line):
            self.put("deposit",0,p)
            q = None
        if d in ("no","none"):
            self.put("deposit",0,p)
        if q and not re.match(r"\d+(?: *(?:-|–|—|to|or) *\d+)? (?:days?|weeks?|months?)\b",d):
            # A gross upfront amount may include a non-refundable fee.
            basis = "nonrefundable" if re.search("non[- ]?refundable|not refundable",line) else "refundable" if "refundable" in line else "unknown"
            if re.search(r"\b(?:of which|includes?|including|partially)\b| = ",line) and re.search(r"refundable|fee",line):
                basis = "partial"
                charge = re.search(r"("+CUR+NUM+r")(?: usd)? (?:\w+ )?(?:fees?\b|(?:is )?non[- ]?refundable)",line)
                part = re.search(r"("+CUR+NUM+r")(?: usd)? (?:security |housing )?deposit\b",line)
                if charge and quote(charge[1])[1] < q[1]:
                    self.add("fees",quote(charge[1]),"USD","included_fee",p)
                if part and quote(part[1])[1] < q[1]:
                    self.add("deposit",quote(part[1]),"USD","component",p)
            elif len(re.findall(CUR+NUM,line)) > 1:
                basis = "unknown"
            self.add("deposit",q,"USD",basis,p)

        for fee in re.finditer(r"("+CUR+NUM+r") (?:non[- ]?refundable )?(?:cleaning|admin(?:istrative)?|housing|application|processing|move-in) fee\b",line):
            if not any(t["key"]=="fees" and t["basis"]=="included_fee" and t["page"]==p and t["value"]==quote(fee[1])[1] for t in self.items):
                self.add("fees",quote(fee[1]),"USD","separate",p)
        if label in ("estimated distance to company","distance to work","commute distance","distance to worksite") and quote(value):
            unit = "mi" if re.search(r"\bmi(?:les?)?\b",value) else "km" if re.search("km|kilomet",value) else "unknown"
            self.add("distance",quote(value),unit,"unknown",p)
        if label in ("uniform cost","cost of uniform","uniform","equipment cost","gear cost","supplies cost","additional weekly cost"):
            key = "uniform" if "uniform" in label else "fees" if "weekly" in label else "gear"
            q = quote(value)
        else:
            m = re.search(r"\b(uniforms?|supplies|equipment|gear)\b.{0,70}?\bcosts? (.*)",line)
            key = "uniform" if m and "uniform" in m[1] else "gear"
            q = quote(m[2]) if m else None
        if q:
            self.add(key,q,"USD/week" if key=="fees" else "USD","unknown",p)
            if key == "uniform" and q[0] == "=":
                self.put("uniform",q[1],p)

    def wages(self, label, value, line, p):
        context = label+" "+value if WAGES.fullmatch(label) else line
        bonus = re.search(r"((?:up to )?"+CUR+NUM+r")([^.$]{0,60})\bbonus\b",context)
        if bonus and re.search(r"\b(?:including|with|plus|excludes?|includes?|and)\b|\+",bonus[2]):
            bonus = None
        if not bonus and not re.search(r"(?:with|including) (?:full )?bonus",context):
            bonus = re.search(r"\bbonus(?: of| is)?[ :]+((?:up to )?"+CUR+NUM+r")(.*)",context)
        if not bonus and label == "bonus":
            bonus = re.match(r"((?:up to )?"+CUR+NUM+r")(.*)",value)
        if bonus:
            self.add("bonus",quote(bonus[1]),"USD/hour" if re.search(HOUR,bonus[2]) else "USD","conditional",p)
        m = re.search(r"\bbase (?:hourly )?(?:pay|wage|rate)(?: is| of)?[ :]+(.+)",context)
        after = re.search(r"("+CUR+NUM+r")(?:\s*"+HOUR+r")? base (?:pay|rate|wage)\b",context)
        if after:
            value = after[1]
            if "tips" in context:
                self.put("tips",True,p)
        elif m:
            value = m[1]
        elif not WAGES.fullmatch(label):
            if not re.search(CUR+NUM+r"\s*"+HOUR,line):
                return
            if re.search("e-learning|orientation|onboarding",line):
                self.warn("orientation_pay","另列入职学习费率，请核对计薪时长及金额。",[p])
                return
            if re.search("training|overtime|tip credit|bonus",line):
                return
            value = re.sub(r"^(?:you will earn|you will be paid|pay is|wage is|earn) ","",line)
        if re.search(r"(?:\+|plus)\s*(?:\w+ )?tips",value):
            self.put("tips",True,p)
        q = quote(value)
        if q and re.search(r"\b(?:per|a|each)\s+(?:shift|day|event|room|piece|delivery|tour|night|trip|game|passenger|table)s?\b|/\s*(?:day|shift|room|night|event|piece|trip|tour|game|table)\b",value.split(" plus ")[0].split(" + ")[0]):
            self.warn("not_hourly","单班、按件或按日金额不能当作时薪，先确认计薪单位。",[p])
            return
        if not q or re.search(r"week|month|annual|year|/day|/mo",value.split(" plus ")[0]):
            return
        if label in ("pay","salary") and not re.search(HOUR,value):
            return
        extras = r"(?:tips?|gratuity|gratuities|bonuses|bonus|commissions?|service charges?)"
        positive = re.sub(r"\b(?:does not|not|never|doesn't|without) (?:include[sd]?|including|inclusive of|with)\b", "excluded", value)
        included = re.search(r"\b(?:incl(?:udes?|uding)?\.?|inclusive of|with)\s+(?:\w+ ){0,2}"+extras+r"\b|\b"+extras+r"[- ](?:is |are )?incl(?:uded)?\b",positive)
        if included or q[0] != "=" or re.search(r"\b(?:or|to)\s*\$\d",value.split(" plus ")[0].split(" + ")[0]):
            self.warn("uncertain_rate","含浮动收入、区间或上限不能当作固定底薪，需核对保证时薪。",[p])
            self.add("rate",q,"USD/hour","included" if included else "unknown",p)
            if re.search("tips?|gratuities",value):
                self.put("tips",True,p)
        else:
            self.put("rate",q[1],p)
            self.add("rate",q,"USD/hour","base",p)

    def finish(self):
        rooms = {t["value"] for t in self.items if t["key"]=="rent" and t["basis"]=="room"}
        parts = {t["value"] for t in self.items if t["basis"]=="component"}
        for t in self.items:
            key, n, p = t["key"], t["value"], t["page"]
            if t["op"] != "=":
                continue
            if key=="rent" and t["unit"]=="USD/week" and n not in rooms:
                self.put("rent",n,p)
            elif key=="deposit" and n not in parts:
                self.put("deposit",n,p)
        # A supplies summary and its uniform detail may describe the same charge.
        uniforms = {(t["value"],t["page"]) for t in self.items if t["key"] == "uniform"}
        for t in self.items:
            if t["key"] == "gear" and (t["value"],t["page"]) in uniforms:
                t["message"] += "，与制服费同额，先核对是否同一笔"

    def line(self, label, value, line, page):
        value, line = value.lower(), line.lower()
        if label == "weekly utilities" and quote(value):
            self.add("utilities",quote(value),"USD/week","separate",page)
            return
        self.hours(label,value,line,page)
        self.costs(label,value,line,page)
        self.wages(label,value,line,page)
