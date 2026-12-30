"""Unit tests for fa_check.py. Run from scripts/:

    python3 -m unittest discover -s tests -p 'test_*.py'

Every name and number here is invented.
"""
import contextlib
import copy
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fa_check  # noqa: E402

TODAY = dt.date(2026, 7, 1)
CLEAN = {
    "fai_years_checked": [2022, 2023, 2024, 2025],
    "fa_question": "yes",
    "rows": [{"table": "A3", "name": "Example Corp", "acquired": "2025-02-03",
              "initial": 100000, "peak": 150000, "closing": 140000,
              "income": 500, "proceeds": 0}],
    "foreign_income_fy": 500,
    "fsi_income": 500,
    "shares": [{"name": "Example Corp", "opening": 10, "received": 20,
                "closing": 25, "declared_sold": 5}],
    "w8ben": [{"account": "Broker A", "signed": "2024-05-01"}],
}


class FaCheckTest(unittest.TestCase):
    def run_with(self, **changes):
        data = copy.deepcopy(CLEAN)
        row = changes.pop("row", None)
        data.update(changes)
        if row:
            data["rows"][0].update(row)
        return fa_check.check(data, "2026-27", TODAY)

    def assertFix(self, result, text):
        self.assertTrue(any(text in f for f in result["fix"]), result)

    def assertPending(self, result, text):
        self.assertTrue(any(text in f for f in result["pending"]), result)

    def test_clean_return(self):
        r = self.run_with()
        self.assertEqual((r["fix"], r["pending"], r["notes"]), ([], [], []))
        self.assertEqual(r["calendar_year"], 2025)

    def test_revision_status(self):
        day, status = dt.date, fa_check.revision_status
        free = status("2026-27", day(2026, 12, 31), 900000)
        self.assertIn("by 2026-12-31 for no fee", free)
        self.assertIn("Rs 5,000", free)
        self.assertIn("2027-03-31", free)
        late = status("2026-27", day(2027, 1, 1), 500001)
        self.assertNotIn("no fee", late)
        self.assertIn("Rs 5,000", late)
        self.assertIn("Rs 1,000", status("2026-27", day(2027, 3, 31), 500000))
        both = status("2026-27", day(2027, 1, 1))
        self.assertIn("Rs 1,000", both)
        self.assertIn("Rs 5,000", both)
        self.assertIn("ended", status("2026-27", day(2027, 4, 1), 900000))
        self.assertIn("confirm", status("2030-31", day(2027, 1, 1)))
        with self.assertRaises(ValueError):
            status("2026", day(2027, 1, 1))

    def test_revision_line_only_when_something_to_fix(self):
        for question, shown in (("yes", False), ("no", True)):
            data = dict(copy.deepcopy(CLEAN), fa_question=question)
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, "in.json")
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(data, fh)
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    fa_check.main(["--ay", "2026-27", "--in", path,
                                   "--today", "2026-08-01"])
            self.assertEqual("IF ALREADY FILED" in out.getvalue(), shown)

    def test_bad_ay(self):
        for ay in ("2026", "2026-28", "26-27"):
            with self.assertRaises(ValueError):
                fa_check.fa_year(ay)
        self.assertEqual(fa_check.fa_year("2099-00"), 2098)

    def test_question_no_with_assets(self):
        self.assertFix(self.run_with(fa_question="no"), "says NO")

    def test_question_no_with_income_only(self):
        self.assertFix(self.run_with(fa_question="no", rows=[]), "says NO")

    def test_question_yes_without_rows(self):
        self.assertPending(self.run_with(rows=[]), "no Schedule FA row")

    def test_no_foreign_assets_still_needs_the_report(self):
        r = fa_check.check({"fa_question": "no"}, "2026-27", TODAY)
        self.assertEqual(r["fix"], [])
        self.assertPending(r, "2022, 2023, 2024, 2025")

    def test_proceeds_equal_closing(self):
        self.assertFix(self.run_with(row={"proceeds": 140000}), "cannot also")

    def test_peak_below_closing(self):
        self.assertFix(self.run_with(row={"peak": 1000}), "peak is below")

    def test_zero_values(self):
        r = self.run_with(row={"peak": 0, "closing": 0, "initial": 0})
        self.assertFix(r, "both 0")
        self.assertFix(r, "initial value is 0")

    def test_missing_value_is_pending(self):
        self.assertPending(self.run_with(row={"peak": None}), "peak value missing")

    def test_acquired_after_period(self):
        self.assertFix(self.run_with(row={"acquired": "2026-01-02"}), "later AY")

    def test_closing_copied_between_companies(self):
        rows = CLEAN["rows"] + [dict(CLEAN["rows"][0], name="Other Inc")]
        self.assertFix(self.run_with(rows=rows), "wrong row")

    def test_account_and_its_only_share_may_match(self):
        rows = CLEAN["rows"] + [dict(CLEAN["rows"][0], table="A2", name="Broker A")]
        self.assertEqual(self.run_with(rows=rows)["fix"], [])

    def test_income_missing_from_fsi(self):
        self.assertFix(self.run_with(fsi_income=0), "Schedule FSI")

    def test_income_not_worked_out(self):
        self.assertPending(self.run_with(foreign_income_fy=None), "not worked out")

    def test_shares_that_left_undeclared(self):
        shares = [{"name": "Example Corp", "opening": 10, "received": 20, "closing": 25}]
        self.assertFix(self.run_with(shares=shares), "5 shares left")

    def test_fractional_shares_tolerated(self):
        shares = [{"name": "X", "opening": 0.1, "received": 0.2, "closing": 0.3}]
        self.assertEqual(self.run_with(shares=shares)["fix"], [])

    def test_relief_limit_is_inclusive_and_skips_a2(self):
        self.assertEqual(self.run_with(row={"peak": 2000000})["notes"], [])
        self.assertEqual(len(self.run_with(row={"peak": 2000001})["notes"]), 1)
        self.assertEqual(self.run_with(row={"table": "A2", "peak": 9000000})["notes"], [])

    def test_w8ben(self):
        self.assertEqual(fa_check.w8ben_expiry(dt.date(2023, 1, 1)), dt.date(2026, 12, 31))
        self.assertEqual(fa_check.w8ben_expiry(dt.date(2023, 12, 31)), dt.date(2026, 12, 31))
        old = self.run_with(w8ben=[{"account": "B", "signed": "2022-05-01"}])
        self.assertFix(old, "expired")
        soon = fa_check.check(dict(CLEAN, w8ben=[{"account": "B", "signed": "2023-05-01"}]),
                              "2026-27", dt.date(2026, 12, 1))
        self.assertFix(soon, "renew it")
        self.assertPending(self.run_with(w8ben=[{"account": "B"}]), "not known")

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "fa.json")
            for data, code in ((CLEAN, 0), (dict(CLEAN, fa_question="no"), 1),
                               (dict(CLEAN, fa_question="maybe"), 2)):
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(data, fh)
                with contextlib.redirect_stdout(io.StringIO()), \
                        contextlib.redirect_stderr(io.StringIO()):
                    got = fa_check.main(["--ay", "2026-27", "--in", path,
                                         "--today", "2026-07-01"])
                self.assertEqual(got, code)


if __name__ == "__main__":
    unittest.main()
