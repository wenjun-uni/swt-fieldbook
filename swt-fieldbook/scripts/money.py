#!/usr/bin/env python3
"""离线 SWT 预算和流水核对。金额单位为美元，详见 references/money.md。"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

D = Decimal
CENT = D("0.01")
SCENARIOS = {"low": "低", "mid": "中", "high": "高"}
STAGES = {"work": "工作", "travel": "旅行"}
FLOWS = {"income": "收入", "expense": "支出"}
FIELDS = set("""name weeks unpaid_weeks hours hourly_rate withhold_pct
upfront deposit refund rent food transport other travel opening_cash
first_pay_day pay_every_weeks""".split())


def check(ok, message):
    if not ok:
        raise ValueError(message)


def distinct(pairs):
    obj = {}
    for key, value in pairs:
        check(key not in obj, f"JSON 存在重复字段 {key}")
        obj[key] = value
    return obj


def number(value, label, limit=10000000):
    check(type(value) in (int, D), f"{label} 应为数字，未知值请先核实，不能自动算作 0")
    n = D(value)
    check(n.is_finite() and 0 <= n <= limit and n == n.quantize(CENT),
          f"{label} 应在 0 到 {limit} 之间，最多两位小数")
    return n


def integer(value, label, high):
    check(type(value) is int and 1 <= value <= high, f"{label} 应为 1 到 {high} 的整数")
    return value


def validate(raw, index):
    prefix = f"第 {index} 份 Offer "
    check(isinstance(raw, dict), prefix + "应为对象")
    missing = FIELDS - raw.keys()
    check(not missing, prefix + "缺少 " + ", ".join(sorted(missing)))
    extra = raw.keys() - FIELDS - {"refund_day", "rent_timing", "prepaid_weeks", "min_rent_weeks",
                                    "tips", "premium", "deltas", "side_pay", "exchange"}
    check(not extra, prefix + "未知字段 " + ", ".join(sorted(extra)))
    o = raw.copy()
    name = o["name"]
    check(isinstance(name, str) and name.strip() == name and name, prefix + "name 需要非空且首尾无空格")
    for key in ("hourly_rate", "upfront", "deposit", "refund", "rent", "food",
                "transport", "other", "travel", "opening_cash"):
        o[key] = number(o[key], prefix + key)
    check(o["hourly_rate"] > 0, prefix + "hourly_rate 应大于 0")
    o["withhold_pct"] = number(o["withhold_pct"], prefix + "withhold_pct", 100)
    check(o["withhold_pct"] < 100, prefix + "withhold_pct 应小于 100")
    weeks = integer(o["weeks"], prefix + "weeks", 52)
    off = o["unpaid_weeks"]
    check(isinstance(off, list), prefix + "unpaid_weeks 应为周次列表，例如 [1, 5]")
    for week in off:
        integer(week, prefix + "无薪周次", weeks)
    check(len(set(off)) == len(off) < weeks, prefix + "无薪周次不能重复，且至少保留一周工作")
    hours = o["hours"]
    check(isinstance(hours, list) and len(hours) == 3, prefix + "hours 应为 [低,中,高] 三个数字")
    o["hours"] = [number(h, prefix + "hours", 168) for h in hours]
    check(o["hours"] == sorted(o["hours"]), prefix + "hours 应从低到高排列")
    period = integer(o["pay_every_weeks"], prefix + "pay_every_weeks", 52)
    day = integer(o["first_pay_day"], prefix + "first_pay_day", 730)
    check(day >= min(weeks, period)*7, prefix + "首个发薪日早于首个计薪周期结束")
    check(o["refund"] <= o["deposit"], prefix + "refund 不能超过 deposit")
    if o["refund"] or "refund_day" in o:
        integer(o.get("refund_day"), prefix + "refund_day", 1460)
    o.setdefault('rent_timing','weekly')
    check(o['rent_timing'] in ('weekly','payroll'), prefix+'rent_timing 应为 weekly 或 payroll')
    n = o.setdefault('prepaid_weeks',0)
    check(type(n) is int and 0 <= n <= weeks, prefix+'预付周数有误')
    integer(o.setdefault('min_rent_weeks',weeks),prefix+'最低计租周数',52)
    for k in ('tips','premium'):
        o[k] = number(o.get(k,0),prefix+k,100000)
    if 'exchange' in o:
        check(number(o['exchange'],prefix+'exchange',100)>0,prefix+'汇率应为正数')
    deltas = o.get('deltas')
    if deltas is not None:
        check(isinstance(deltas,list) and len(deltas)==weeks,prefix+'逐周工时调整项数应等于周数')
        for w, delta in enumerate(deltas,1):
            check(type(delta) in (D,int),prefix+'偏移量需要数字')
            number(abs(delta),prefix+'偏移量',168)
            check((w not in off or delta==0) and 0 <= min(o['hours'])+delta <= max(o['hours'])+delta <=168,
                  prefix+'逐周工时超界或无薪周偏移不为 0')
    elif 'deltas' in o:
        raise ValueError(prefix+'deltas 请传列表')
    if o['tips']+o['premium'] > 0:
        check(all(o['hours'][0]+d>0 for w,d in enumerate(o.get('deltas',[0]*weeks),1) if w not in off),
              prefix+'工时为零时不能计入小费或溢价，请拆分情景或标为无薪周')
    side=o.get('side_pay',[])
    check(isinstance(side,list) and len(side)<=100, prefix+'二工净额需是至多 100 笔的列表')
    for item in side:
        check(isinstance(item,list) and len(item)==2,prefix+'二工需要 [到账日,已扣成本的净额]')
        integer(item[0],prefix+'二工到账日',1460)
        number(item[1],prefix+'二工净额',100000)
    return o


def read_plan(handle):
    raw = json.load(handle, parse_float=D, object_pairs_hook=distinct)
    check(isinstance(raw, dict) and set(raw) == {"offers"} and
          isinstance(raw["offers"], list) and raw["offers"], '根对象应为 {"offers":[一份或多份 Offer]}')
    offers = [validate(obj, i) for i, obj in enumerate(raw["offers"], 1)]
    check(len({o["name"] for o in offers}) == len(offers), "Offer 名称重复")
    return offers


def cents(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def need_hours(target, hourly_net):
    return (max(D(0), target-D("0.005")) / hourly_net).quantize(CENT, rounding=ROUND_CEILING)


def forecast(o, scenario):
    hours = o["hours"][list(SCENARIOS).index(scenario)]
    weeks, period = o["weeks"], o["pay_every_weeks"]
    weekly = sum(o[k] for k in ("food", "transport", "other"))
    billed = max(weeks, o.get('min_rent_weeks', weeks))
    advance = o.get('prepaid_weeks', 0)
    payroll = o.get('rent_timing') == 'payroll'
    work_cost = o["upfront"] + o["deposit"] + weeks * weekly + billed * o['rent']
    side = sum((D(amount) for _,amount in o.get('side_pay',[])),D(0))
    net_cost = work_cost + o["travel"] - o["refund"] - side
    outflow, inflow = defaultdict(Decimal), defaultdict(Decimal)
    outflow[0] = o["upfront"] + o["deposit"] + advance * o['rent']
    outflow[7*weeks + 1] = o["travel"] + (billed-weeks)*o['rent']
    for day, amount in o.get('side_pay',[]):
        inflow[day] += amount
    if o["refund"]:
        inflow[o["refund_day"]] += o["refund"]
    first = None
    paid = 0
    wage = gross = hold = total_hours = D(0)
    share = 1 - o["withhold_pct"]/100
    rate = o["hourly_rate"] * share
    extra = o.get('tips',0) + o.get('premium',0)
    shifts = o.get('deltas',[0]*weeks)
    for week in range(1, weeks + 1):
        start = 7*(week-1)+1
        outflow[start] += weekly
        if week > advance:
            if payroll:
                hold += o['rent']
            else:
                outflow[start] += o['rent']
        if week not in o["unpaid_weeks"]:
            paid += 1
            total_hours += hours + shifts[week-1]
        if week % period == 0 or week == weeks:
            payday = o["first_pay_day"] + ((week-1)//period)*7*period
            gross = o['hourly_rate']*total_hours + extra*paid
            cumulative = cents(gross * share)
            deposit = cumulative - wage - hold
            if deposit > 0 and first is None:
                first = payday
            inflow[payday] += max(0,deposit)
            outflow[payday] += max(0,-deposit)
            wage, hold = cumulative, D(0)
    balance = peak = prepay = D(0)
    recovered = 0
    for day in sorted(outflow.keys() | inflow.keys()):
        balance -= outflow[day]
        peak = max(peak, -balance)
        if first is None or day <= first:
            prepay = max(prepay, -balance)
        if balance < 0:
            recovered = None
        balance += inflow[day]
        if balance >= 0 and recovered is None:
            recovered = day
    assert balance == wage - net_cost
    return {
        "每周工时": cents(total_hours/paid), "基准工时":hours, "总工时":total_hours,
        "有薪周数": paid, "计租周数":billed, "税前工资": cents(gross), "二工净增":side,
        "预扣后附加假设":cents(extra*paid*share), "按假设折人民币":cents(balance*o['exchange']) if 'exchange' in o else None,
        "主岗不含小费和溢价的结余":cents(total_hours*rate)-work_cost-o['travel']+o['refund'],
        "到手工资": wage, "工作收入": wage+o["refund"]+side, "工作支出": work_cost,
        "旅行收入": D(0), "旅行支出": o["travel"], "最终净结余": balance,
        "首笔工资到账日": first, "首薪前需备现金": prepay,
        "首薪前缺口": max(D(0), prepay-o["opening_cash"]),
        "全程需备现金": peak, "全程缺口": max(D(0), peak-o["opening_cash"]),
        "持续回本日": recovered, "回本所需周工时": need_hours(net_cost-extra*paid*share, rate*paid)
    }


def compare(offers):
    result = {}
    for scenario, label in SCENARIOS.items():
        rows = {o["name"]: forecast(o, scenario) for o in offers}
        ranked = sorted(rows, key=lambda name: rows[name]["最终净结余"], reverse=True)
        if len(offers) > 1:
            for o in offers:
                name = o["name"]
                ref = ranked[0] if ranked[0] != name else ranked[1]
                row = rows[name]
                diff = row["最终净结余"] - rows[ref]["最终净结余"]
                unit = row["有薪周数"] * o["hourly_rate"] * (1-o["withhold_pct"]/100)
                row.update({"比较对象": ref, "净结余差": diff,
                            "追平对方所需周工时": need_hours(row["工作支出"]+row["旅行支出"]-o["refund"]-row["二工净增"]+rows[ref]["最终净结余"]-(o.get("tips",0)+o.get("premium",0))*row["有薪周数"]*(1-o["withhold_pct"]/100), unit)})
        result[label] = {name: rows[name] for name in ranked}
    return result


def ledger(handle, expected=None):
    reader = csv.DictReader(handle, strict=True)
    columns = reader.fieldnames or []
    check(len(columns) == len(set(columns)) and {"stage","direction","amount"} <= set(columns),
          "CSV 需要 stage,direction,amount 三列，表头不可重复")
    totals = {}
    for stage in STAGES.values():
        for flow in FLOWS.values():
            totals[stage+flow] = {"有效笔数": 0, "金额缺失笔数": 0, "已知小计": D(0)}
    for entry in reader:
        at = f"CSV 第 {reader.line_num} 行"
        check(None not in entry and None not in entry.values(), at + "列数与表头不一致")
        stage, flow, amount = (entry[k].strip() for k in ("stage","direction","amount"))
        check(stage in STAGES and flow in FLOWS, at + "仅支持 work/travel 和 income/expense")
        bucket = totals[STAGES[stage]+FLOWS[flow]]
        if not amount:
            bucket["金额缺失笔数"] += 1
            continue
        try:
            value = D(amount)
        except ArithmeticError:
            raise ValueError(at + "金额应为美元数字，缺失请留空") from None
        bucket["已知小计"] += number(value, at + " amount")
        bucket["有效笔数"] += 1
    def finish(key, actual, estimate):
        row = totals.setdefault(key, {})
        row["实际"] = actual
        if expected is not None:
            row["预估"] = estimate
            row["实际减预估"] = None if actual is None else actual - estimate
    for key, item in totals.items():
        complete = item["有效笔数"] and not item["金额缺失笔数"]
        finish(key, item["已知小计"] if complete else None, expected[key] if expected else None)
    for stage in [*STAGES.values(), ""]:
        if stage:
            left, right, key, sign = stage+"收入", stage+"支出", stage+"净结余", -1
        else:
            left, right, key, sign = "工作净结余", "旅行净结余", "最终净结余", 1
        def combine(field):
            a, b = totals[left][field], totals[right][field]
            return None if a is None or b is None else a + sign*b
        finish(key, combine("实际"), combine("预估") if expected else None)
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan", help="比较预算").add_argument("file")
    book = commands.add_parser("ledger", help="按阶段汇总流水，可选与预算核对")
    book.add_argument("file")
    book.add_argument("--plan")
    book.add_argument("--offer")
    book.add_argument("--scenario", choices=SCENARIOS, default=None)
    args = parser.parse_args()
    try:
        with open(args.file, encoding="utf-8-sig", newline="") as f:
            if args.command == "plan":
                result = compare(read_plan(f))
            else:
                expected = None
                result = {}
                if args.plan or args.offer or args.scenario:
                    check(args.plan and args.offer and args.scenario, "核对时须同时给 --plan、--offer 和 --scenario")
                    with open(args.plan, encoding="utf-8-sig") as source:
                        offers = read_plan(source)
                    target = next((o for o in offers if o["name"] == args.offer), None)
                    check(target is not None, "未找到指定 Offer，请核对名称")
                    expected = forecast(target, args.scenario)
                    result.update({"方案": args.offer, "情景": SCENARIOS[args.scenario]})
                result["账本"] = ledger(f, expected)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=lambda n: format(n, ".2f")))
    except (OSError, ValueError, ArithmeticError, csv.Error) as exc:
        print("输入错误，请核对文件、编码和字段。", exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
