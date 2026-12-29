"""Invented figures and locations only."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "swt-fieldbook" / "scripts"))
from offer_reader import read_text


class TermsTest(unittest.TestCase):
    def term(self, obj, key):
        return next(t for t in obj["terms"] if t["key"] == key)

    def test_bound_is_not_a_point(self):
        for value, op in [("≥ 30",">="), ("30+",">="), ("<31","<"), ("up to 33","<="), ("about 30","~"),
                          ("no more than 36","<="), ("at least 30",">="), ("more than 30",">")]:
            with self.subTest(value=value):
                obj = read_text("Estimated Hours/Week: "+value)
                self.assertEqual(self.term(obj,"hours")["op"], op)
                self.assertIsNone(obj["fields"]["hours"])
                self.assertIsNone(obj["fields"]["guaranteed"])

    def test_reverse(self):
        obj = read_text(">27\nAverage Hours/Week:\n\fUSD 17.25\nPay Rate:\nUSD 91\nEstimated Weekly Cost:")
        t = self.term(obj,"hours")
        self.assertEqual((t["value"],t["op"],t["page"],t["basis"]), (27,">",1,"average"))
        self.assertEqual(obj["fields"]["rate"],17.25)
        self.assertEqual(obj["fields"]["rent"],91)

    def test_pay_and_equipment(self):
        obj = read_text("Base pay is $16.25/hour plus tips and up to $1.25 per hour performance bonus.\n"
                        "Pay with full bonus is $17.50 an hour.\n"
                        "A uniform shirt and jacket will cost $77.\nSupplies Cost: USD 77.00")
        self.assertEqual(obj["fields"]["rate"],16.25)
        self.assertEqual(obj["fields"]["uniform"],77)
        self.assertTrue(obj["fields"]["tips"])
        self.assertEqual([t["value"] for t in obj["terms"] if t["key"]=="bonus"],[1.25])
        self.assertEqual(self.term(obj,"bonus")["op"],"<=")
        self.assertNotIn("uncertain_rate",[v["code"] for v in obj["issues"]])

    def test_mixed_charges(self):
        obj = read_text("Deposit of $250 plus a $25 cleaning fee. Rent is $121 per week per person.\n"
                        "Uniform deposit: $50\nDirect deposit of $400\nDistance to work: 2.25")
        self.assertEqual(obj["fields"]["deposit"],250)
        self.assertEqual(obj["fields"]["rent"],121)
        self.assertEqual(self.term(obj,"rent")["basis"],"person")
        self.assertEqual(self.term(obj,"distance")["unit"],"unknown")

    def test_non_personal_or_non_weekly_rent(self):
        for rent in ("$800/month","$27 per day","$250/week per room","$120-$190/week","up to $100/week"):
            with self.subTest(rent=rent):
                obj = read_text("Housing cost: "+rent)
                self.assertIsNone(obj["fields"]["rent"])
                self.assertIn("unit",self.term(obj,"rent"))

    def test_qualified_hours(self):
        obj = read_text("Hours: 25–38 hrs/week\nGuaranteed hours: at least 21\nTraining hours/week: < 20")
        f = obj["fields"]
        self.assertEqual((f["hours"],f["hoursLow"],f["hoursHigh"],f["guaranteed"],f["trainingHours"]),(None,25,38,21,None))

    def test_multiline(self):
        obj = read_text("Hourly wage:\n$21 per hour\nincluding tips\nAverage hours/week:\n≥ 29\n"
                        "Housing deposit:\n$325\nRent:\n$329/week\nper room")
        for k in ("rate","hours","rent"):
            self.assertIsNone(obj["fields"][k],k)
        self.assertEqual(obj["fields"]["deposit"],325)
        self.assertEqual(self.term(obj,"hours")["op"],">=")

    def test_charges_with_qualifiers(self):
        obj = read_text("Cost per Week: $120\nUtilities Costs: Yes\nCost per Week: $12\n"
                        "Housing Deposit: Yes\nCost: $300\nThe deposit is $300 = $270 USD security deposit (refundable) + $30 USD fees (non-refundable).\n"
                        "The $270 security deposit will be refunded upon inspection.")
        self.assertEqual(obj["fields"]["deposit"],300)
        self.assertEqual(obj["fields"]["rent"],120)
        self.assertEqual(self.term(obj,"utilities")["value"],12)
        self.assertEqual(self.term(obj,"fees")["basis"],"included_fee")
        self.assertIn("partial",[t["basis"] for t in obj["terms"] if t["key"]=="deposit"])

    def test_bonus_line(self):
        obj = read_text("Hourly wage: $17\nBonus: Yes\n$1/hr worked through the end of the season.")
        self.assertEqual(obj["fields"]["rate"],17)
        self.assertEqual(self.term(obj,"bonus")["value"],1)

    def test_other_formats(self):
        obj = read_text("USD 89.00\nEstimated Weekly Cost:\nRent is $89 / week / room\n"
                        "Pay rate: $18/hr including tips ($11.50 base pay)\nHours: 34 or fewer")
        self.assertEqual(obj["fields"]["rate"],11.5)
        self.assertIsNone(obj["fields"]["rent"])
        self.assertIsNone(obj["fields"]["hours"])
        self.assertEqual(self.term(obj,"hours")["op"],"<=")
        self.assertEqual(read_text("USD 89.00\nEstimated Weekly Cost:")["fields"]["rent"],89)

    def test_forward_after_inline_wage(self):
        obj = read_text("Hourly wage: $15\nAverage Hours/Week:\n29\nTraining wage:\n$11/hr\n"
                        "Training hours/week:\n18 hours per week\nEstimated Cost: $0")
        f = obj["fields"]
        self.assertEqual((f["hours"],f["trainingHours"],f["trainingRate"],f["rate"]),(29,18,11,15))
        self.assertNotIn("rent",[t["key"] for t in obj["terms"]])

    def test_training_labels_are_not_continuations(self):
        obj = read_text("Length of job training:\n2 weeks\nHours per week during training period: 31")
        f = obj["fields"]
        self.assertEqual((f["trainingWeeks"],f["trainingHours"]),(2,31))
