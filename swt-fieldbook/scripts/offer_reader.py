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

REF = Path(__file__).resolve().parents[1] / "references"
KEYS = """state city employer role year rate hours hoursLow hoursHigh weekly rent trainingHours
trainingWeeks tips deposit rentTiming payPeriod english guaranteed previousHours trainingRate
uniform airportLow airportHigh commute commuteLow commuteHigh noticeDays start end earliestStart
latestStart earliestEnd latestEnd""".split()
MONEY = r"(?:USD\s*)?\$?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\b(?![.,]\d)"
RANGE = r"(\d+(?:\.\d+)?)\s*(?:[-–—]|to)\s*\$?(\d+(?:\.\d+)?)"
PER_WEEK = r"(?:/|per |a |each )\s*(?:week|wk)\b"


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

    if unread:
        warn("unreadable_pages", "未读出页面，请查看原件或使用视觉识别。文字 PDF 可安装 PyMuPDF、pypdf 或 pdftotext。", unread)
    if status == "unreadable":
        return result

    # Some exports serialize each value before its label.
    reverse = bool(re.search(r"\b(?:[A-Z]{2}\s*\nState:|\d+\s*\nAverage Hours/Week:|USD [\d.]+\s*\nPay Rate:)", text))
    for p, raw in enumerate(parts, 1):
        clean = re.sub(r"[\ue000-\uf8ff\u200b]", "", unicodedata.normalize("NFKC", raw))
        lines = [" ".join(line.split()) for line in re.split(r"[\r\n]|;\s*(?=[a-zA-Z /]{2,35}:)", clean) if line.strip()]
        flat = " ".join(lines)
        for m in re.finditer(r"swim(?:ming)?\s+(?:at least )?(\d+)\s*(yards?|meters?|metres?|yds?|m)\b", flat, re.I):
            swimmers.setdefault((int(m[1]), m[2][0].lower()), set()).add(p)
        if re.search(r"(?i)(?:pick[s]? up|deliver\w*|collect\w*|chang\w*|carry\w*|wash\w*)[^.]{0,60}linen|(?:clean|sanitize)\w* (?:guest rooms|bathrooms)|trash removal", flat):
            chores.append(p)
        for m in re.finditer(r"(?i)(?:necessities|meals|expenses|money) for (\d+) days", flat):
            put("noticeDays", int(m[1]), p)
        if re.search(r"(?i)\b(?:rent|housing(?: fees?)?) (?:will be |is |are )?deducted[^.]{0,30}pay", flat):
            put("rentTiming", "payroll", p)
        if re.search(r"(?i)\$\s*"+RANGE+r"\s*"+PER_WEEK, flat) and re.search("(?i)housing|rent", flat):
            warn("rent_range", "住宿正文可能存在价格区间，请核对房型及实际周租。", [p])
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
            if label in ("cost per week", "estimated weekly cost", "weekly rent", "housing cost per week", "rent per week", "weekly housing cost", "housing", "housing cost", "rent", "housing (weekly)", "rent (weekly)"):
                if not re.search(r"(?i)month|daily|night|/day", value):
                    if re.search(RANGE, value):
                        warn("rent_range", "租金有区间，需确认实际房型。", [p])
                    elif "week" in label or re.search(PER_WEEK, value, re.I):
                        put("rent", amount, p)
                    elif re.fullmatch(r"(?i)free|provided free|no charge", value):
                        put("rent", 0, p)
            elif re.match(r"(?i)^(?:housing|rent|accommodation)(?: costs?| is| will be)\s+", line):
                rent = re.search(r"(?i)(?:USD\s*|\$)\s*(\d+(?:\.\d+)?)\s*"+PER_WEEK, line)
                if rent and not re.search("(?i)up to|from|"+RANGE, line):
                    put("rent", float(rent[1]), p)
            if label == "housing cost deducted from paychecks" and value.lower() in ("yes", "no"):
                if value.lower() == "yes":
                    put("rentTiming", "payroll", p)
            if re.search(r"(?i)\brent (?:is |must be )?(?:payable|paid|due) (?:weekly|each week)", line):
                put("rentTiming", "weekly", p)
            if label in ("deposit", "housing deposit", "security deposit", "housing deposit amount", "amount of deposit") or (
                    label == "cost" and i > 0 and lines[i-1].lower() == "housing deposit: yes"):
                put("deposit", 0 if value.lower() in ("no", "none") else amount, p)
            if label in ("uniform cost", "cost of uniform"):
                put("uniform", amount, p)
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
            if label in ("hours per week during training period", "training hours per week", "training hours/week"):
                put("trainingHours", amount, p)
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
            wage = label in ("hourly wage", "hourly rate", "pay rate", "rate", "pay", "wage", "salary", "hourly pay", "base pay", "base wage", "base rate", "base hourly rate", "base hourly wage", "wage per hour")
            base = re.search(r"(?i)(?:\bbase (?:pay|rate|wage)[ :]*|^|\s)(?:USD\s*|\$)\s*(\d+(?:\.\d+)?)\s*(?:/|per |an )\s*(?:h|hr|hour)\b", line)
            context = line if value in line else line+" "+value
            if base and re.search("(?i)e-learning|orientation|onboarding", line):
                warn("orientation_pay", "另列入职学习费率，请单独核对计薪时长及金额。", [p])
            elif wage or base and not re.search("(?i)training|overtime|tip credit", line):
                if re.search(r"(?i)incl(?:udes?|uding)?\.?\s+(?:\w+ ){0,2}(?:tips|gratuities)|with tips|tips?[- ]incl|up to|"+RANGE, context):
                    warn("uncertain_rate", "含小费、区间或上限不能当作固定底薪，需核对保证时薪。", [p])
                    if re.search("(?i)tips?|gratuities", context):
                        put("tips", True, p)
                elif base or re.search(r"(?i)(?:/|per )\s*(?:h|hr|hour)\b", value) or (label not in ("salary", "pay") and not re.search(r"(?i)week|month|annual|year|/day|/mo", value)):
                    put("rate", float(base[1]) if base else amount, p)
                if re.search(r"(?i)(?:\+|plus)\s*tips", context):
                    put("tips", True, p)
            if "last year" in label and "hours" in label:
                put("previousHours", amount, p)
            elif "training" not in line.lower():
                hours = re.match(r"(?i)^(?:estimated )?(?:(minimum|maximum|average|expected|guaranteed|min|max) )?(?:number of )?(?:weekly )?hours(?: per week|/week|/wk)?$", label)
                if hours:
                    kind = hours[1] or ""
                    span = re.search(RANGE, value)
                    if span:
                        put("hoursLow", float(span[1]), p)
                        put("hoursHigh", float(span[2]), p)
                    elif "day" not in value.lower():
                        key = {"minimum":"hoursLow", "min":"hoursLow", "maximum":"hoursHigh", "max":"hoursHigh", "guaranteed":"guaranteed"}.get(kind, "hours")
                        if key == "guaranteed" and "estimated" in label:
                            key = "hoursLow"
                        put(key, amount, p)
                elif re.search(r"(?i)^(?:guaranteed|we guarantee|you are guaranteed)\s+\d+", line):
                    g = re.search(r"(?i)(\d+)\s+hours?\s*"+PER_WEEK, line)
                    if g:
                        put("guaranteed", int(g[1]), p)
                else:
                    estimate = re.match(r"(?i)^(?:(?:you (?:can expect to|will) work|we expect|average|expected|estimated|approximately) )?(\d{1,3})(?:\s*(?:to|[-–])\s*(\d{1,3}))?\s*(?:hrs?|hours?)\s*"+PER_WEEK, line)
                    if estimate and re.match(r"(?i)\s*(?:in |during |mid-|from |through |for |until |before |after )", line[estimate.end():]):
                        if not any(issue["code"] == "seasonal_hours" for issue in problems):
                            warn("seasonal_hours", "分月工时可能偏离平均值，需按到离岗时间核对淡旺季安排。", [p])
                    elif estimate:
                        if estimate[2]:
                            put("hoursLow", int(estimate[1]), p)
                            put("hoursHigh", int(estimate[2]), p)
                        else:
                            put("hours", int(estimate[1]), p)

    for key, vals in candidates.items():
        if key == "trainingSame":
            continue
        evidence[key] = sorted(set().union(*vals.values()))
        if key in ("commuteLow","commuteHigh"):
            fields[key] = min(vals) if key.endswith("Low") else max(vals)
        elif len(vals) == 1:
            fields[key] = next(iter(vals))
        else:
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
    missing = [k for k in ("employer","role","city","state","rate","hours","rent") if fields[k] is None]
    if missing:
        warn("missing_fields", "未确认字段（不可补零）：" + "、".join(missing), [])
    return result
