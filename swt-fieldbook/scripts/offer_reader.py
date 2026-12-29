"""Offline reader. The private field 'text' must never be logged or exported."""
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import unicodedata
from functools import lru_cache
from pathlib import Path
import conditions
import contract_facts
import lease
from terms import Terms, join_wrapped

REF = Path(__file__).resolve().parents[1] / "references"
KEYS = """state city employer role year rate hours hoursLow hoursHigh weekly rent trainingHours
trainingWeeks tips deposit rentTiming payPeriod english guaranteed previousHours trainingRate
uniform airportLow airportHigh commute commuteLow commuteHigh noticeDays start end earliestStart
latestStart earliestEnd latestEnd minimumAge seasonAverageMinimum overtimeRate overtimeAvailable
arrivalDate firstPayDay minRentWeeks""".split()
MONEY = r"(?:USD\s*)?\$?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\b(?![.,]\d)"


@lru_cache(None)
def _data(name):
    try:
        return json.loads((REF / (name + ".json")).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _state(s):
    for code, row in _data("regions").items():
        if s.strip().lower() in (code.lower(), row["en"].lower()):
            return code


@lru_cache(None)
def _towns(st):
    counties = _data("places").get("counties", {})
    names = {town for fips, *_ in _data("costs").get("states", {}).get(st, [])
             for town in counties.get(str(fips), "").split("|") if town}
    names.update(row["city"] for row in _data("employers") if row.get("city") and row.get("state") == st)
    return sorted(names, key=lambda name: (-len(name), name))


def _date(value):
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue


def _pages(file):
    def ocr(src, data=None):
        if shutil.which("tesseract"):
            try:
                result = subprocess.run(["tesseract", src, "stdout", "-l", "eng"], input=data,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        timeout=35, check=True)
                return result.stdout.decode("utf-8", "replace")
            except (OSError, subprocess.SubprocessError):
                pass
        return ""

    ext = file.suffix.lower()
    if ext in {".txt", ".md", ".text"}:
        return file.read_text(encoding="utf-8-sig").split("\f"), []
    if ext in {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}:
        return [ocr(str(file))], [1]
    if ext != ".pdf":
        return [""], []
    try:
        import pymupdf
        out, scans = [], []
        with pymupdf.open(str(file)) as doc:
            for number, page in enumerate(doc, 1):
                text = page.get_text()
                if len(text.strip()) < 20 and page.get_images():
                    scans.append(number)
                    if max(page.rect.width, page.rect.height) <= 2000 and shutil.which("tesseract"):
                        text = ocr("stdin", page.get_pixmap(dpi=160).tobytes("png")) or text
                    elif len(text.strip()) < 8:
                        text = ""
                out.append(text)
        return out, scans
    except Exception:
        pass
    try:
        from pypdf import PdfReader
        return [page.extract_text() or "" for page in PdfReader(file).pages], []
    except Exception:
        result = subprocess.run(["pdftotext", str(file), "-"], stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=40, check=True)
        return result.stdout.decode("utf-8", "replace").removesuffix("\f").split("\f"), []


def read_offer(path):
    file = Path(path).resolve()
    try:
        parts, scans = _pages(file)
    except (OSError, ValueError, subprocess.SubprocessError):
        parts, scans = [""], []
    result = read_text("\f".join(parts))
    import housing_scope
    selection=housing_scope.scope(file,parts,result['fields'])
    if selection:
        if selection['filtered']:
            result=read_text(selection.pop('text'))
        result['housingScope']=selection
        result['issues'].append(dict(code='housing_seasons',pages=selection['pages'],message=selection['message']))
    if scans:
        result["issues"].append(dict(code="scan", message="图片需视觉核对。缺少本地 tesseract 时请在对话中读取。", pages=scans))
        if result["status"] == "ok":
            result["status"] = "partial"
    if result["status"] != "unreadable" and file.suffix.lower() == ".pdf":
        digest = hashlib.sha256(file.read_bytes()).hexdigest()
        hits = [r for r in _data("employers") if digest in (r.get("sha256"), (r.get("alternate") or {}).get("sha256")) and r.get("year")]
        if len(hits)==1:
            result["catalogueId"]=hits[0]["id"]
            result["alternate"]=hits[0].get("sha256")!=digest
        if hits and len({r["year"] for r in hits}) == 1 and "year" not in result["evidence"]:
            result["fields"]["year"] = hits[0]["year"]
            result["evidence"]["year"] = []
            result["yearBasis"] = "相同 SHA-256 的收录文件，" + str(hits[0].get("yearBasis") or "档案年份，未在正文确认")
    return result


def read_text(text):
    parts = text.split("\f")
    fields = dict.fromkeys(KEYS)
    evidence, problems, candidates = {}, [], {}
    swimmers, chores = {}, []
    unread = [n for n, part in enumerate(parts, 1) if not part.strip()]
    status = "unreadable" if len(unread) == len(parts) else "partial" if unread else "ok"
    result = dict(fields=fields, issues=problems, evidence=evidence, pages=len(parts),
                  status=status, text=text, yearBasis=None)

    def warn(code, message, pages):
        problems.append(dict(code=code, message=message, pages=sorted(set(pages))))

    def put(key, value, page):
        if value is not None and value != "":
            candidates.setdefault(key, {}).setdefault(value, set()).add(page)

    terms = Terms(put, warn)
    result["terms"] = terms.items
    if unread:
        warn("unreadable_pages", "未读出页面，请查看原件或使用视觉识别。文字 PDF 可安装 PyMuPDF、pypdf 或 pdftotext。", unread)
    if status == "unreadable":
        return result

    # Some exports serialize each value before its label.
    reverse = False
    for p, raw in enumerate(parts, 1):
        clean = re.sub(r"[\ue000-\uf8ff\u200b]", "", unicodedata.normalize("NFKC", raw))
        clean = "\n".join(contract_facts.form_lines(clean))
        lines = [" ".join(line.split()) for line in re.split(r"[\r\n]|;\s*(?=[a-zA-Z /]{2,35}:)", clean) if line.strip()]
        # On value-before-label forms an empty price box at the top of a
        # page must not consume the preceding “2/6” page counter as $2.
        # Restrict the short numeric form to a margin to preserve dates.
        counter = re.compile(rf"(?i)(?:page *)?0*{p} *(?:/|of) *[1-9]\d{{0,2}}")
        lines = [line for i,line in enumerate(lines)
                 if not ((i < 2 or i == len(lines)-1) and counter.fullmatch(line))]
        lines = join_wrapped(lines)
        for i, label_line in enumerate(lines):
            if label_line.lower()=="state:" and i and re.fullmatch("[A-Z]{2}",lines[i-1]):
                reverse = True
                break
            if re.fullmatch(r"(?i)(?:average hours/week|pay rate|estimated weekly cost|supplies cost|housing deposit):",label_line):
                numeric = r"(?i)(?:[<>≥≤]=?\s*)?(?:USD\s*|\$)?\d+(?:\.\d+)?(?:\+|[-–]\d+)?"
                before = i > 0 and re.fullmatch(numeric,lines[i-1])
                after = i+1 < len(lines) and re.fullmatch(numeric,lines[i+1])
                if bool(before) != bool(after):
                    reverse = bool(before)
                    break
        conditions.observe(lines,p,put)
        flat = " ".join(lines)
        for m in re.finditer(r"swim(?:ming)?\s+(?:at least )?(\d+)\s*(yards?|meters?|metres?|yds?|m)\b", flat, re.I):
            swimmers.setdefault((int(m[1]), m[2][0].lower()), set()).add(p)
        if re.search(r"(?i)(?:pick[s]? up|deliver\w*|collect\w*|chang\w*|carry\w*|wash\w*)[^.]{0,60}linen|(?:clean|sanitize)\w* (?:guest rooms|bathrooms)|trash removal", flat):
            chores.append(p)
        for m in re.finditer(r"(?i)(?:necessities|meals|expenses|money) for (\d+) days", flat):
            put("noticeDays", int(m[1]), p)
        # A price, including decimals or a second equivalent unit, may separate rent
        # from its payment method. Do not inherit payroll terms from a deposit or option.
        for rent_line in re.split(r"(?<!\d)\.|\.(?!\d)|[;!?]",flat.lower()):
            if re.search(r"\b(?:no|not|never|may|might|can|optional|some|certain|depending|unless)\b.{0,85}deduct",rent_line):
                continue
            if re.search(r"\b(?:rent|housing(?: (?:costs?|fees?))?)\b(?:(?!\b(?:deposits?|uniforms?|equipment|meals?|utilities|fees?|first|advance|plus|if|except)\b).){0,98}?"
                         r"\bdeducted (?:directly |automatically |weekly |bi-?weekly )*(?:from |out of )?(?:your |each |the )?(?:pay(?: ?checks?|roll)?|wages?)\b(?![ :]*no\b)",rent_line):
                put("rentTiming","payroll",p)
        for i, line in enumerate(lines):
            label, sep, value = line.partition(":")
            label = label.rstrip(" ?").lower()
            value = value.strip()
            if not sep and line.endswith("?"):
                sep = "?"
            if sep and not value:
                j = i - 1 if reverse else i + 1
                if 0 <= j < len(lines) and ":" not in lines[j]:
                    value = lines[j]
                elif not reverse and i and re.fullmatch(r"(?i)(?:[<>≥≤]=?\s*)?(?:USD\s*|\$)?\d+(?:\.\d+)?",lines[i-1]) and re.search("hours|pay rate|cost|rent|deposit",label):
                    if i < 2 or not lines[i-2].endswith(":"):
                        value = lines[i-1]
            conditions.field(label,value,p,put)
            contract_facts.work_dates(label,value,p,put)
            if label in ("site of activity", "host company name", "employer", "company", "employer name", "host employer", "company name"):
                if 1 < len(value) < 100:
                    put("employer", value, p)
            if label in ("job title", "position", "position title", "job", "role", "job position"):
                if 1 < len(value) < 100:
                    put("role", value, p)
            if i and re.fullmatch(r"work (?:&|and) travel usa", lines[i-1], re.I) and " - " in line:
                name, role = line.split(" - ", 1)
                put("role", role, p)
                if "site of activity:" not in flat.lower():
                    put("employer", name, p)
            if label == "state":
                put("state", _state(value), p)
            if label == "city":
                put("city", value, p)
            if label in ("location", "job location", "work location", "city, state", "worksite", "work site", "host address", "worksite address"):
                chunks = [s.strip() for s in value.split(",")]
                for idx in range(1, len(chunks)):
                    st = _state(re.sub(r"\s+\d{5}.*", "", chunks[idx]))
                    if st:
                        put("state", st, p)
                        city = chunks[idx-1]
                        if re.search(r"\d", city):
                            city = next((t for t in _towns(st) if (" "+city.lower()).endswith(" "+t.lower())), None)
                        put("city", city, p)
                        break
            if label in ("english", "english level", "english level required", "english proficiency"):
                if re.fullmatch(r"[\w /+-]{2,40}", value):
                    put("english", value, p)
            if label in ("eligible for tips", "tipped position", "tips", "tipped"):
                if re.match(r"(?i)^(yes|no)\b", value):
                    put("tips", value.lower().startswith("yes"), p)
            if re.fullmatch(r"(?:(earliest|latest) )?(?:start|end) date", label):
                key = label[:-5].title().replace(" ", "")
                put(key[0].lower()+key[1:], _date(value), p)
            if label in ("season", "year", "program year", "program", "season year", "summer season") or i < 4 and re.search(r"(?i)summer \d{4}", line):
                y = re.search(r"\b20\d\d\b", line)
                if y:
                    put("year", int(y[0]), p)

            money = re.match(MONEY, value, re.I)
            amount = float(money[1].replace(",", "")) if money else None
            if label in ("estimated weekly wages including tips", "weekly wages", "weekly pay", "estimated weekly pay", "weekly wage", "estimated weekly wages"):
                put("weekly", amount, p)
            prior = lines[i-1].lower() if i else ""
            adjacent = lines[i+1].lower() if reverse and i+1<len(lines) else "" if reverse else prior
            if re.fullmatch(r"(?:training wage|training rate|different wage during training period|different training period wage|overtime rate|hours per week during training period|training hours per week|training hours/week):",adjacent) and ":" not in line:
                pass  # The label already handles this training or overtime figure.
            elif label == "cost per week" and re.match(r"utilit(?:y|ies) costs?:",prior):
                terms.line("weekly utilities",value,line,p)
            elif prior in ("bonus: yes","bonus:","bonus details:") and re.match(r"(?i)^(?:up to )?(?:usd|\$)",line):
                terms.line("bonus",line,"bonus: "+line,p)
            else:
                terms.line(label, value, line, p)
            if label == "housing cost deducted from paychecks" and value.lower() in ("yes", "no"):
                if value.lower() == "yes":
                    put("rentTiming", "payroll", p)
            if re.search(r"(?i)\brent (?:is |must be )?(?:payable|paid|due) (?:weekly|each week)", line):
                put("rentTiming", "weekly", p)
            if label == "cost" and i > 0 and lines[i-1].lower() == "housing deposit: yes":
                terms.line("housing deposit",value,"Housing Deposit: "+value,p)
            if label == "commute cost":
                put("commute", amount, p)
            if label in ("estimated commute time", "estimated cost of transportation to worksite from suggested airports"):
                nums = re.findall(r"\d+(?:\.\d+)?", value)
                if nums and "hour" not in value.lower():
                    key = "commute" if "commute" in label else "airport"
                    if not re.match("(?i)under|less than|up to", value):
                        put(key+"Low", float(nums[0]), p)
                    if not re.match("(?i)over|more than", value):
                        put(key+"High", float(nums[-1]), p)
            if label in ("pay frequency", "wage payment schedule", "pay schedule", "payroll frequency", "pay period", "paid") or re.match("(?i)^(pay provided|paid) ", line):
                period = re.search(r"(?i)\b(bi[- ]?weekly|every (?:two|2) weeks|weekly)\b", value or line)
                if period:
                    put("payPeriod", 1 if period[1].lower()=="weekly" else 2, p)
            if label in ("length of job training", "training length", "training period"):
                m = re.match(r"(?i)(\d+(?:\.\d+)?|one|two|three|four)\s*weeks?\b", value)
                if m:
                    n = m[1].lower()
                    put("trainingWeeks", float(n) if n[0].isdigit() else ("one","two","three","four").index(n)+1, p)
            if label in ("training wage", "training rate", "different wage during training period", "different training period wage"):
                if value.lower() == "no":
                    put("trainingSame", True, p)
                else:
                    put("trainingRate", amount, p)

    terms.finish()
    contract_facts.observe(parts, candidates, put, warn, result)
    conditions.conflicts(candidates,warn)
    for key, vals in candidates.items():
        if key == "trainingSame":
            continue
        evidence[key] = sorted(set().union(*vals.values()))
        if key in ("commuteLow","commuteHigh"):
            fields[key] = min(vals) if key.endswith("Low") else max(vals)
        elif len(vals) == 1:
            fields[key] = next(iter(vals))
        elif not any(w["code"]=="conflict_"+key for w in problems):
            warn("conflict_"+key, "同一字段 "+key+" 有多个值，需查看原文后再采用。", evidence[key])

    def refs(*keys):
        return sorted({p for key in keys for p in evidence.get(key, [])})

    if "year" not in evidence:
        dates = [k for k in ("start","earliestStart","latestStart") if fields[k]]
        years = {int(fields[k][:4]) for k in dates}
        if len(years) == 1:
            fields["year"] = years.pop()
            evidence["year"] = refs(*dates)
            result["yearBasis"] = "由开工日期推得"
    if "trainingSame" in candidates and fields["rate"] and "trainingRate" not in candidates:
        fields["trainingRate"] = fields["rate"]
        evidence["trainingRate"] = sorted(set(refs("rate")) | candidates["trainingSame"][True])
    if fields["rate"] and fields["hours"] and fields["weekly"] is not None:
        expected = round(fields["rate"] * fields["hours"], 2)
        diff = round(fields["weekly"] - expected, 2)
        if diff < -0.01 or (fields["tips"] is False and diff > 0.01):
            warn("weekly_mismatch", f"时薪 × 预计工时为 {expected:g} 美元，文件列 {fields['weekly']:g} 美元，相差 {abs(diff):g} 美元。确认是否同一工时口径。", refs("hours","rate","weekly"))
    for n, unit in swimmers:
        if unit == "y" and (n, "m") in swimmers:
            warn("swim_distance", f"泳测同时写 {n} 码（约 {n*0.9144:.1f} 米）与 {n} 米，请核对泳池单位及分岗要求。", swimmers[n,"m"] | swimmers[n,"y"])
    if chores and re.search(r"(?i)reception|front desk|guest service|front office", fields["role"] or ""):
        warn("mixed_duties", "前台岗位还涉及布草、清洁或清运，请确认实际部门和轮岗比例。", refs("role")+chores)
    housing = result["lease"] = lease.parse(text, fields, terms.items)
    result["issues"].extend(housing["issues"])
    if (not housing["options"] and housing["deposit"] and housing["depositDue"]=="unknown"
            and result["contractFacts"].get("depositPrior") and not any(x["code"]=="lease_deposit_due" for x in housing["issues"])):
        housing["depositDue"]="prior"
    expected = result["contractFacts"].get("paymentCount")
    if expected and len(housing["options"]) == 1:
        option = housing["options"][0]
        if option["complete"] and expected != len(option["payments"]):
            option["complete"] = False
            details = dict(code="lease_count", message="标注付款期数与明细笔数不同，核实缺失或重复的期次。",
                           pages=sorted(set(option["pages"]) | set(evidence["paymentCount"])))
            housing["issues"].append(details)
            problems.append(details)
    if housing["suppressWeekly"]:
        fields["minRentWeeks"] = None
    cycle=housing.get("cycle")
    if cycle and cycle["payroll"]:
        fields["rentTiming"]="payroll"
        evidence["rentTiming"]=cycle["pages"]
    if fields.get("deposit") is None and not housing["options"] and not evidence.get("deposit"):
        for n,body in enumerate(text.lower().split("\f"),1):
            flat=' '.join(body.split())
            if (re.search(r'\b(?:rent|housing|lodging)\b',flat)
                    and re.search(r'\bno (?:housing |security )?deposit (?:is |will be )?(?:required|collected|charged)\b',flat)
                    and len(re.findall(r'\bdeposit\b',text.lower()))==1):
                fields["deposit"]=housing["deposit"]=0
                evidence["deposit"]=[n]

    if housing["suppressWeekly"]:
        fields["rent"] = fields["rentTiming"] = None
        # A weekly template label can actually contain a season total. Keep the
        # discrepancy in lease.issues, never pass the number to weekly budgets.
        if housing["total"] is not None:
            terms.items[:] = [t for t in terms.items if t["key"] != "rent" or t["unit"] != "USD/week"]
            evidence["seasonRent"] = housing["pages"]
        if housing["deposit"] is not None:
            if fields["deposit"] not in (None,housing["deposit"]) or "conflict_deposit" in {i["code"] for i in problems}:
                warn("lease_deposit", "表格与正文的押金金额不一致，请先核实本人应付金额。", housing["pages"])
                fields["deposit"] = housing["deposit"] = None
            else:
                fields["deposit"] = housing["deposit"]
                evidence["deposit"] = housing["pages"]
        elif any(i["code"]=="lease_deposit" for i in problems) or any(o["deposit"] is not None for o in housing["options"]):
            fields["deposit"] = None
    missing = [k for k in ("employer","role","city","state","rate","hours","rent") if fields[k] is None and not (k=="rent" and housing["total"] is not None)]
    if missing:
        warn("missing_fields", "未确认字段（不可补零）：" + "、".join(missing), [])
    return result
