"""Offline regression tests. All journal files are fictional and temporary."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1] / "swt-fieldbook"
sys.path.insert(0, str(ROOT / "scripts"))
import calendar_check
import commute
import journal


def command(script, *arguments, payload=None, cwd=ROOT):
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", ROOT / "scripts" / script, *arguments],
        cwd=cwd, capture_output=True, encoding="utf-8",
        input=json.dumps(payload, ensure_ascii=False) if payload is not None else "",
        timeout=15,
    )


class CommuteTest(unittest.TestCase):
    def test_overnight_short_of_target_but_before_bus(self):
        run = command("commute.py", "--end", "2027-07-02 23:30", "--last",
                      "2027-07-03 00:10", "--close", "15", "--walk", "12",
                      "--buffer", "5", "--late", "10")
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["正常距发车_分钟"], 13)
        self.assertEqual(result["正常扣除缓冲后_分钟"], 8)
        self.assertEqual(result["保持候车目标最多可多留_分钟"], 8)
        self.assertEqual(result["延时距发车_分钟"], 3)
        self.assertEqual(result["延时扣除缓冲后_分钟"], -2)
        self.assertIn("未达到", result["延时判断"])

    def test_boundaries(self):
        for late, remaining, text in [(0, 5, "达到提前"), (1, 4, "未达到"),
                                      (5, 0, "恰逢"), (6, -1, "已过")]:
            with self.subTest(late=late):
                result = commute.check("2027-12-31 23:50", "2028-01-01 00:05",
                                       4, 6, 5, late)
                self.assertEqual(result["保持候车目标最多可多留_分钟"], 0)
                self.assertEqual(result["延时距发车_分钟"], remaining)
                self.assertIn(text, result["延时判断"])

    def test_past_departure_and_no_buffer(self):
        result = commute.check("2027-06-01 19:10", "2027-06-01 19:05", 0, 0, 0, 0)
        self.assertEqual(result["正常距发车_分钟"], -5)
        self.assertIsNone(result["保持候车目标最多可多留_分钟"])
        self.assertIn("已过", result["正常判断"])
        result = commute.check("2027-06-01 19:10", "2027-06-01 19:15", 0, 5, 0, 0)
        self.assertIn("恰逢", result["正常判断"])

    def test_reject_bad_minutes_or_dates(self):
        for value in [True, -1, 721, 5.5, "5", None]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                commute.check("2027-07-02 23:30", "2027-07-03 00:10", 0, value, 0, 0)
        for last in ["00:10", "2027-02-29 12:00", "2027-07-03 24:00",
                     "2027-07-03 23:30", "2027-07-01 23:30"]:
            with self.subTest(last=last), self.assertRaises(ValueError):
                commute.check("2027-07-02 23:30", last, 0, 0, 0, 0)


class CalendarTest(unittest.TestCase):
    def test_example_missing_program(self):
        run = command("calendar_check.py", "examples/calendar.json")
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["待确认"], ["DS-2019 项目期"])
        self.assertEqual(result["日历交集"], ["2027-06-26", "2027-08-30"])
        self.assertEqual(result["交集日历天数"], 66)
        self.assertEqual(result["岗位范围内未覆盖的日历天数"], 6)

    def test_single_day_and_ties(self):
        inputs = {k: ["2028-02-28", "2028-02-29"] for k in calendar_check.SOURCES}
        inputs["offer"] = inputs["program"] = ["2028-02-29", "2028-03-01"]
        result = calendar_check.compare(inputs)
        self.assertEqual(result["待确认"], [])
        self.assertEqual(result["日历交集"], ["2028-02-29"] * 2)
        self.assertEqual(result["交集日历天数"], 1)
        self.assertEqual(result["岗位范围内未覆盖的日历天数"], 1)
        self.assertCountEqual(result["最晚开始约束"], ["岗位期间", "DS-2019 项目期"])
        self.assertCountEqual(result["最早结束约束"], ["正式校假", "当季适用日期表", "本人可在岗日期"])

    def test_disjoint(self):
        result = calendar_check.compare({"offer": ["2027-06-01", "2027-06-07"],
                                         "onsite": ["2027-06-08", "2027-06-14"]})
        self.assertIsNone(result["日历交集"])
        self.assertEqual(result["交集日历天数"], 0)
        self.assertEqual(result["岗位范围内未覆盖的日历天数"], 7)

    def test_cross_year_without_offer(self):
        result = calendar_check.compare({"season": ["2027-12-31", "2028-01-02"]})
        self.assertEqual(result["交集日历天数"], 3)
        self.assertEqual(len(result["待确认"]), 4)
        self.assertNotIn("岗位范围内未覆盖的日历天数", result)

    def test_reject_invalid_intervals(self):
        for obj in [{}, None, [], {"visa": ["2027-05-01", "2027-06-01"]},
                    {"season": None}, {"offer": ["2027-05-01"]},
                    {"program": [0, 1]}, {"onsite": ["2027-12-31", "2027-01-01"]},
                    {"break": ["2027-02-29", "2027-03-01"]},
                    {"offer": ["2027-6-1", "2027-08-01"]}]:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                calendar_check.compare(obj)

    def test_missing_file(self):
        with TemporaryDirectory() as folder:
            run = command("calendar_check.py", "missing.json", cwd=folder)
        self.assertNotEqual(run.returncode, 0)
        self.assertNotIn("Traceback", run.stderr)
        self.assertFalse(run.stdout)


class JournalTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.book = self.folder / "练习 数据" / "demo.sqlite"
        self.dest = self.folder / "review.json"
        self.row = dict(id="note-1", case="fictional", year=2024, when="第二周",
                        topic="排班", kind="实绩", source="虚构考勤记录", place="虚构镇",
                        text="第二周的打卡记录合计二十三小时。")
        self.edit = dict(self.row, id="note-2", replaces="note-1", text="更正后为二十四小时。")
        self.review = dict(id="note-1", summary="本次练习记录了实际工时。",
                           question="怎样确认下周的班次？", approved=True)

    def cli(self, *args, payload=None, fail=False):
        run = command("journal.py", "--book", self.book, *args, payload=payload, cwd=self.folder)
        if fail:
            self.assertNotEqual(run.returncode, 0, run.stdout)
            self.assertNotIn("Traceback", run.stderr)
            self.assertFalse(run.stdout)
            return run.stderr
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_missing_book_does_not_create_it(self):
        self.assertEqual(self.cli("find")["记录"], [])
        self.cli("forget", "fictional", "--confirm-case", "fictional", fail=True)
        self.assertFalse(self.book.exists())

    def test_demo_import_idempotent_search_and_permissions(self):
        demo = ROOT / "examples/shift-demo.json"
        self.assertEqual(self.cli("add", demo)["新增"], 4)
        self.assertEqual(self.cli("add", demo), {"新增": 0, "重复跳过": 4})
        if os.name == "posix":
            self.assertEqual(self.book.stat().st_mode & 0o077, 0)
        result = self.cli("find", "ＨＯＵＲＳ 23", "--year", "2024")
        self.assertEqual(result["事件数"], 1)
        self.assertEqual([r["id"] for r in result["记录"]], ["d3"])
        self.assertEqual(self.cli("find", "--case", "demo-shifts")["记录数"], 4)
        self.assertEqual(self.cli("find", "--year", "2023")["记录数"], 0)

    def test_invalid_batch_and_conflicting_duplicate_rollback(self):
        self.cli("add", "-", payload=self.row)
        for invalid in [dict(self.row, text="同名冲突"), dict(self.row, id="broken", year=None)]:
            with self.subTest(row=invalid):
                self.cli("add", "-", payload=[self.edit, invalid], fail=True)
                records = self.cli("find", "--history")["记录"]
                self.assertEqual(records, [dict(self.row, flags=[])])

    def test_corrections_preserve_history_and_reject_forks(self):
        self.cli("add", "-", payload=self.row)
        for invalid in [dict(self.edit, case="other"), dict(self.edit, replaces="missing")]:
            self.cli("add", "-", payload=invalid, fail=True)
        self.cli("add", "-", payload=self.edit)
        self.cli("add", "-", payload=dict(self.edit, id="note-3"), fail=True)
        self.assertEqual(self.cli("find")["记录"], [dict(self.edit, flags=[])])
        history = self.cli("find", "--history")["记录"]
        self.assertEqual(len(history), 2)
        self.assertIn("已被更正", next(r["flags"] for r in history if r["id"] == "note-1"))
        self.cli("draft", "-", self.dest, payload=[self.review], fail=True)
        self.assertFalse(self.dest.exists())

    def test_official_expiration_and_validation(self):
        for change in [dict(kind="官方"), dict(review_by="2027-02-29"),
                       dict(review_by="20270105"), dict(review_by="2027-W05-1"),
                       dict(year=True), dict(source=" "), dict(kind="未知"), dict(extra="多余")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                journal.validate(dict(self.row, **change))
        self.cli("add", "-", payload=dict(self.row, kind="官方", review_by="2000-01-01"))
        self.assertIn("到期需复核", self.cli("find")["记录"][0]["flags"])

    def test_sensitive_data_rejected(self):
        for change in [dict(text="demo@example.invalid"), dict(text="demo＠example.invalid"),
                       dict(source="https://example.invalid"), dict(place="555-010-2222"),
                       dict(topic="SSN: 123456789"), dict(when="/tmp/secret")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                journal.validate(dict(self.row, **change))

    def test_disallow_package_paths(self):
        for path in [ROOT, ROOT / "data.sqlite", ROOT / "examples" / ".." / "draft.json"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                journal.external(path)

    def test_draft_only_exports_reviewed_fields_and_never_overwrites(self):
        self.cli("add", "-", payload=self.row)
        response = self.cli("draft", "-", self.dest, payload=[self.review])
        self.assertIs(response["已发布"], False)
        before = self.dest.read_text(encoding="utf-8")
        self.assertEqual(json.loads(before)["案例"], [
            {"编号": "C01", "年份": 2024, "依据": "实绩", "概要": self.review["summary"],
             "读者可追问": self.review["question"]}])
        for key in ("case", "id", "source", "place", "text"):
            self.assertNotIn(self.row[key], before)
        self.cli("draft", "-", self.dest, payload=[dict(self.review, summary="另一份稿子。")], fail=True)
        self.assertEqual(self.dest.read_text(encoding="utf-8"), before)

    def test_no_partial_draft_on_bad_approval_or_sensitive_data(self):
        self.cli("add", "-", payload=[self.row, dict(self.row, id="next"),
                                      dict(self.row, id="other", kind="他述"),
                                      dict(self.row, id="policy", kind="官方", review_by="2030-01-01")])
        for edit in [dict(approved=False), dict(approved=1), dict(id="note-1"), dict(id="other"),
                     dict(id="policy"), dict(id="missing"), dict(summary=self.row["text"]),
                     dict(summary="编者按「" + self.row["text"] + "」见上文。"),
                     dict(question=self.row["source"]), dict(summary="demo＠example.invalid")]:
            with self.subTest(edit=edit):
                other = dict(self.review, id="next")
                other.update(edit)
                self.cli("draft", "-", self.dest, payload=[self.review, other], fail=True)
                self.assertFalse(self.dest.exists())

    def test_forget_requires_confirmation_and_removes_only_selected_history(self):
        keep = dict(self.row, id="keep", case="other")
        self.cli("add", "-", payload=[self.row, keep, self.edit])
        self.cli("forget", "fictional", "--confirm-case", "other", fail=True)
        self.assertEqual(self.cli("find", "--history")["记录数"], 3)
        result = self.cli("forget", "fictional", "--confirm-case", "fictional")
        self.assertEqual(result["删除事件记录数"], 2)
        self.assertEqual(self.cli("find", "--history")["记录"], [dict(keep, flags=[])])


if __name__ == "__main__":
    unittest.main()
