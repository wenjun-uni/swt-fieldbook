import io
import json
import subprocess
import sys
import unittest
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "swt-fieldbook"
sys.path.insert(0, str(ROOT / "scripts"))
import money


class MoneyTest(unittest.TestCase):
    def setUp(self):
        with (ROOT / "examples/offers.json").open() as f:
            self.a, self.b = money.read_plan(f)

    def test_low_cash_shortfall_after_first_pay(self):
        low = money.forecast(self.a, "low")
        self.assertEqual(low["首薪前缺口"], 330)
        self.assertEqual(low["全程缺口"], D("412.08"))
        self.assertIsNone(low["持续回本日"])

    def test_partial_refund_not_salary(self):
        mid = money.forecast(self.a, "mid")
        self.assertEqual(mid["到手工资"], D("4055.04"))
        self.assertEqual(mid["最终净结余"], D("85.04"))
        self.assertEqual(mid["持续回本日"], 80)
        self.assertEqual(mid["首笔工资到账日"], 18)
        self.assertEqual(mid["回本所需周工时"], D("31.33"))

    def test_deferred_first_payment(self):
        self.a["unpaid_weeks"] = [1, 2]
        mid = money.forecast(self.a, "mid")
        self.assertEqual(mid["首笔工资到账日"], 32)
        self.assertEqual(mid["首薪前需备现金"], 2750)

    def test_zero_hours(self):
        self.a["hours"][0] = 0
        low = money.forecast(self.a, "low")
        self.assertIsNone(low["首笔工资到账日"])
        self.assertEqual(low["全程需备现金"], 4150)
        self.assertEqual(low["首薪前需备现金"], 4150)

    def test_odd_final_cycle(self):
        self.a.update(weeks=9)
        row = money.forecast(self.a, "high")
        self.assertEqual(row["到手工资"], D("4505.60"))
        self.assertEqual(row["有薪周数"], 8)

    def test_reversal(self):
        output = money.compare([self.a, self.b])
        self.assertEqual(list(output["中"]), ["B", "A"])
        self.assertEqual(list(output["高"]), ["A", "B"])
        self.assertEqual(output["中"]["A"]["追平对方所需周工时"], D("32.43"))
        for h, sign in [("32.42", -1), ("32.43", 1)]:
            self.a["hours"][1] = D(h)
            self.assertGreater(money.compare([self.a, self.b])["中"]["A"]["净结余差"] * sign, 0)

    def test_reject_bad_plan(self):
        for field, bad in [("withhold_pct", 100), ("hours", [10, 9, 30]),
                           ("unpaid_weeks", [2, 2]), ("first_pay_day", 12),
                           ("refund", 201), ("rent", True), ("food", None),
                           ("food", -2), ("transport", D("0.001")), ("foo", 10)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                money.validate(dict(self.a, **{field: bad}), 1)
        self.a.pop("withhold_pct")
        with self.assertRaisesRegex(ValueError, "withhold_pct"):
            money.validate(self.a, 1)

    def test_ledger_known(self):
        with (ROOT / "examples/ledger.csv").open() as f:
            result = money.ledger(f, money.forecast(self.a, "mid"))
        self.assertEqual(result["最终净结余"]["实际"], D("-59.50"))
        self.assertEqual(result["最终净结余"]["实际减预估"], D("-144.54"))

    def test_unknown_vs_zero(self):
        data = "stage,direction,amount\nwork,income,1\nwork,income,\nwork,expense,0\n"
        r = money.ledger(io.StringIO(data), money.forecast(self.a, "mid"))
        self.assertEqual(r["工作收入"]["已知小计"], 1)
        self.assertEqual(r["工作收入"]["金额缺失笔数"], 1)
        self.assertIsNone(r["工作收入"]["实际"])
        self.assertEqual(r["工作支出"]["实际"], 0)
        self.assertIsNone(r["旅行收入"]["实际"])
        self.assertIsNone(r["最终净结余"]["实际减预估"])

    def test_reject_bad_ledger(self):
        for bad in ["work,expense,-1", "x,income,5", "work,income,NaN",
                    "travel,expense,20.031", "work,income", "work,income,20,0"]:
            with self.subTest(row=bad), self.assertRaisesRegex(ValueError, "第 2 行"):
                money.ledger(io.StringIO("stage,direction,amount\n" + bad))

    def test_commands(self):
        for args in [["plan", "examples/offers.json"], ["ledger", "examples/ledger.csv"],
                     ["ledger", "examples/ledger.csv", "--plan", "examples/offers.json",
                      "--offer", "A", "--scenario", "mid"]]:
            run = subprocess.run([sys.executable, "-B", "scripts/money.py", *args],
                                 cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertTrue(json.loads(run.stdout))


if __name__ == "__main__":
    unittest.main()
