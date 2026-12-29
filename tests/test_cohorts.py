import io
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1] / "swt-fieldbook"
sys.path.insert(0, str(ROOT/"scripts"))
import cohorts as c

DATA = (ROOT/"examples/cohorts-demo.csv").read_text(encoding="utf-8")
HEAD, *ROWS = DATA.splitlines()
Q = dict(state="md", city="  Example  Bay ", store="SHOP_a", season="2026-summer", role="CASHIER")


def run(rows, **overrides):
    return c.evaluate(io.StringIO("\n".join([HEAD, *rows])), dict(Q, **overrides), True)


class ComparisonTest(unittest.TestCase):
    def test_example(self):
        result = run(ROWS)
        self.assertIn("虚构", result["用途"])
        ranges = result["观察区间"]
        self.assertEqual(len(ranges), 2)
        self.assertEqual(ranges["每周实际工时（小时）"], {
            "独立来源组数": 5, "实际最小值": "28.00", "实际最大值": "35.00"})
        self.assertEqual(ranges["每周个人住宿费（美元）"]["实际最小值"], "0.00")
        self.assertNotIn("单程通勤（分钟）", ranges)
        self.assertNotIn("SHOP_A", json.dumps(result,ensure_ascii=False))
        self.assertNotIn("P1", json.dumps(result,ensure_ascii=False))

    def test_chain_dedup_independent_of_order(self):
        self.assertEqual(run(ROWS), run(reversed(ROWS)))
        self.assertEqual(run(ROWS * 2), run(ROWS))
        self.assertFalse(run(ROWS[:6])["观察区间"])

    def test_conflict_taints_whole_group(self):
        self.assertFalse(run(ROWS[:7]+[ROWS[2].replace("verified","conflict")])["观察区间"])
        self.assertFalse(run(ROWS[:7]+[ROWS[2].replace(",12",",17")])["观察区间"])
        self.assertFalse(run(ROWS[:7]+[ROWS[2].replace("SHOP_A","SHOP_B")])["观察区间"])

    def test_other_season_and_role(self):
        r = run(ROWS, season="2027-summer")
        self.assertFalse(r["观察区间"])
        self.assertTrue(r["逐层匹配"]["同门店"])
        self.assertFalse(r["逐层匹配"]["同季"])
        self.assertIn("季别", r["待核实"][0])
        self.assertFalse(run(ROWS, role="host")["观察区间"])

    def test_no_sample(self):
        for f in (None, io.StringIO(""), io.StringIO(HEAD)):
            self.assertFalse(c.evaluate(f,Q)["观察区间"])
        self.assertFalse(run(ROWS,city="Other Bay")["逐层匹配"]["同门店"])

    def test_permission(self):
        for old,new in [("yes,yes","no,yes"),("yes,yes","yes,no"),("verified","unverified")]:
            self.assertFalse(run([x.replace(old,new) for x in ROWS])["观察区间"])

    def test_mixed_or_invalid(self):
        with self.assertRaises(ValueError):
            c.evaluate(io.StringIO(DATA), Q)
        for old,new in [("demo","actual"),("P1",""),(",28,",",-5,"),(",28,",",NaN,"),
                        ("2026-summer","summer"),("SHOP_A","???")]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                run([ROWS[0].replace(old,new)])

    def test_small_no_statistics(self):
        result = run(ROWS[:1])
        self.assertFalse(result["观察区间"])
        self.assertNotIn("28", json.dumps(result,ensure_ascii=False))
        self.assertNotIn("独立来源组数", json.dumps(result,ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
