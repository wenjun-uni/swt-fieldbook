"""Fictional fixtures. No student documents, downloads or external services."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "swt-fieldbook" / "scripts"))
import offer_reader as reader


def issues(report):
    return {item["code"]: item["pages"] for item in report["issues"]}


class OfferReaderTest(unittest.TestCase):
    def test_forward_layout_and_cross_page_conflicts(self):
        result = reader.read_text(
            "WORK & TRAVEL USA\nExample Lodge - Swim Instructor\n"
            "Site of Activity: Example Lodge\nHost Address: 20 Main Street San Diego, California, 92101\n"
            "\fHourly Wage: $17.25\nEligible for Tips: No\nEstimated weekly wages including tips: $495\n"
            "Estimated average number of hours per week: 30\nEstimated minimum number of hours per week: 20\n"
            "Estimated maximum number of hours per week: 40\n"
            "Average number of hours per week reached by last year's seasonal employees: 28\n"
            "\fMust swim 300 yards (274 meters)\nEnglish Level required:\nAdvanced\n"
            "Length of job training:\nOne week\nHours per week during training period: 22\n"
            "\fDifferent wage during training period: No\nSwim 300 meters\nCost per Week: $102\n"
            "Housing Cost Deducted from Paychecks: Yes\nHousing Deposit: Yes\nCost: $180\n"
            "\fWage Payment Schedule:\nPaid bi-weekly. Allow for meals for 20 days.")
        fields = result["fields"]
        expected = dict(role="Swim Instructor", employer="Example Lodge", state="CA", city="San Diego",
                        rate=17.25, trainingRate=17.25, trainingHours=22, trainingWeeks=1, hours=30,
                        hoursLow=20, hoursHigh=40, previousHours=28, guaranteed=None, weekly=495,
                        tips=False, rent=102, deposit=180, rentTiming="payroll", payPeriod=2, noticeDays=20)
        self.assertEqual({k:fields[k] for k in expected}, expected)
        self.assertEqual(result["pages"], 5)
        self.assertEqual(result["evidence"]["trainingRate"], [2, 4])
        self.assertEqual(issues(result), {"weekly_mismatch":[2], "swim_distance":[3,4]})

    def test_reverse_layout(self):
        report = reader.read_text(
            "Job Title: Receptionist\n36\nAverage Hours/Week:\n5/28/2028\nLatest Start Date:\n"
            "6/1/2028\nEarliest End Date:\nWA\nState:\nSeattle\nCity:\nTest Lodge\nHost Company Name:\n"
            "\fUSD 18.50\nPay Rate:\nBi-Weekly\nPay Frequency:\nNo\nTipped Position?\n"
            "Clean guest rooms and collect linens.\fUSD 92.00\nEstimated Weekly Cost:\n"
            "Rent will be deducted from paycheck.")
        f = report["fields"]
        self.assertEqual((f["year"],f["start"],f["latestStart"]), (2028,None,"2028-05-28"))
        self.assertEqual((f["rate"], f["hours"], f["rent"], f["payPeriod"], f["tips"]), (18.5,36,92,2,False))
        self.assertEqual(issues(report), {"mixed_duties":[1,2]})
        self.assertEqual(report["evidence"]["rent"], [3])

    def test_plain_english(self):
        report = reader.read_text("Employer: Meadow Market\nPosition: Busser\nLocation: Portland, OR\n"
            "Pay: $14.50/hr + tips\nHours: 28-35 per week\nRent: $110/week\nStart Date: 2027-05-01\n"
            "End Date: 8/1/2027\nGuaranteed hours per week: 20\nDeposit: $50\n")
        f = report["fields"]
        self.assertEqual((f["rate"], f["tips"], f["hoursLow"], f["hoursHigh"], f["hours"], f["guaranteed"]), (14.5,True,28,35,None,20))
        self.assertEqual((f["rent"],f["state"],f["deposit"],f["end"]), (110,"OR",50,"2027-08-01"))

    def test_uncertain_rates_and_missing_pages(self):
        for value in ("$19/hr including tips", "up to $23", "$13-$20", "$19 with tips"):
            result = reader.read_text("Pay rate: "+value+"\f\fRent: $430/month\nEstimated hours/week: 32")
            self.assertEqual(result["status"], "partial")
            self.assertEqual(issues(result)["unreadable_pages"], [2])
            self.assertIn("uncertain_rate", issues(result))
            for key in ("rate", "rent", "guaranteed"):
                self.assertIsNone(result["fields"][key])

    def test_conflict_kept_unresolved(self):
        report = reader.read_text("Hourly wage: $15\n\fHourly wage: $18")
        self.assertIsNone(report["fields"]["rate"])
        self.assertEqual(issues(report)["conflict_rate"], [1,2])

    def test_plain_sentences_and_non_weekly_payment(self):
        result = reader.read_text("Employer: Example; Job Title: Clerk; Location: Newark, NJ\n"
            "You will work 34 hours per week. Hours are not guaranteed.\n"
            "You will earn $15.75 per hour.\nHousing costs $113 per week.\n"
            "Housing Cost Deducted from Paychecks: No\nDeposit: $1,000.00")
        f = result["fields"]
        self.assertEqual((f["role"], f["state"], f["hours"], f["rate"], f["rent"], f["deposit"]), ("Clerk","NJ",34,15.75,113,1000))
        self.assertIsNone(f["guaranteed"])
        self.assertIsNone(f["rentTiming"])

    def test_tipped_quote_wrapped_onto_next_line(self):
        result = reader.read_text("Pay Rate:\n$19.00 including estimated tips")
        self.assertIsNone(result["fields"]["rate"])
        self.assertIn("uncertain_rate",issues(result))

    def test_orientation_does_not_overwrite_wage(self):
        result = reader.read_text("Hourly wage: $18\n\fOnboarding e-learning will be paid at $8/hour.")
        self.assertEqual(result["fields"]["rate"], 18)
        self.assertIn("orientation_pay", issues(result))

    def test_txt_and_unsupported(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/"offer.txt"
            text = "Hourly wage: $19\n\fPosition: Clerk"
            file.write_text(text,encoding="utf8")
            self.assertEqual(reader.read_offer(file),reader.read_text(text))
            self.assertEqual(reader.read_offer(file.with_suffix(".docx"))["status"],"unreadable")

    def test_unavailable_ocr(self):
        with patch("offer_reader.shutil.which",return_value=None):
            report = reader.read_offer("scan.png")
        self.assertEqual(report["status"], "unreadable")
        self.assertIn("scan", issues(report))
        self.assertIsNone(report["fields"]["rent"])

    def test_pdf_if_local_library_present(self):
        try:
            import pymupdf
        except ImportError:
            self.skipTest("optional PyMuPDF")
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/"demo.pdf"
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((40,50), "Hourly Wage: $11")
                pdf.new_page().insert_text((40,50), "Weekly Rent: $70")
                pdf.save(str(file))
            result = reader.read_offer(file)
            self.assertEqual(result["pages"], 2)
            self.assertEqual(result["evidence"]["rent"], [2])


if __name__ == "__main__":
    unittest.main()
