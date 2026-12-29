"""Offline controls for the 2020–2024 county-rent snapshot."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / "swt-fieldbook"
sys.path.insert(0, str(ROOT / "scripts"))
import costs

DB = json.loads((ROOT / "references" / "costs.json").read_text(encoding="utf-8"))


class CountyRents(unittest.TestCase):
    def test_geography(self):
        self.assertEqual(set(DB["states"]), costs.STATES)
        self.assertEqual(DB["year"], "2020–2024")
        rows = [r for rows in DB["states"].values() for r in rows]
        self.assertEqual(len(rows), 3144)
        self.assertEqual(len({c[0] for c in rows}), 3144)
        self.assertEqual([sum(r[i] is not None for r in rows) for i in (2,4,6)], [3137,2920,3084])
        for row in rows:
            self.assertRegex(row[0], r"^[0-9]{5}$")
            self.assertEqual(len(row), len(DB["fields"]))
            for est, moe in zip(row[2::2], row[3::2]):
                self.assertTrue((est is None and moe is None) or (est > 0 and moe >= 0))

    def test_actual_examples_do_not_require_network(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("offline")):
            for fips, st, stats in [("02110", "AK", [1444,58,1304,59,1636,100]),
                                    ("24047", "MD", [1159,85,835,137,991,94])]:
                item = costs.lookup(DB, fips)
                self.assertEqual(item["state"],st)
                self.assertEqual(list(item["data"].values())[2:],stats)
                self.assertTrue(item["url"].endswith("US"+fips))
                self.assertEqual(item["unit"], "USD / month / rental unit")

    def test_missing_median_is_not_a_zero_or_another_room_size(self):
        row = costs.lookup(DB, "06003")["data"]
        self.assertIsNone(row["median"])
        self.assertIsNone(row["moe90"])
        self.assertEqual(row["oneBR"], 2125)

    def test_invalid_and_out_of_scope_fips(self):
        for code in ("2110", "00000","Juneau", "02110a", "72001"):
            with self.assertRaises(ValueError):
                costs.lookup(DB, code)

    def test_hidden_bound_and_duplicate_controls(self):
        head = b"GEO_ID|B25031_E001|B25031_M001|B25031_E003|B25031_M003|B25031_E004|B25031_M004\n"
        row = b"0500000US02110|1450|35|3501|-333333333|-666666666|-222222222\n"
        county = {"02110": ("AK", "Juneau City and Borough")}
        self.assertEqual(costs.extract(head + row, county)["AK"][0][2:], [1450,35,None,None,None,None])
        for bad in (head, head+row+row, b"wrong header\n"+row):
            with self.assertRaises(ValueError):
                costs.extract(bad, county)


if __name__ == "__main__":
    unittest.main()
