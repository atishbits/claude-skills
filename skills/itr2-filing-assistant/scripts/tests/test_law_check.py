"""Unit tests for law_check.py. Run from scripts/:

    python3 -m unittest discover -s tests -p 'test_*.py'
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import law_check  # noqa: E402

AY = "2026-27"
SRC = "https://example.gov.in/act"


def same():
    return [{"id": k, "status": "same", "source": SRC} for k, _ in law_check.items(AY)]


class LawCheckTest(unittest.TestCase):
    def run_main(self, args, data=None):
        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as d:
            if data is not None:
                path = os.path.join(d, "law.json")
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(data, fh)
                args = args + ["--in", path]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = law_check.main(args)
        return code, out.getvalue()

    def test_values_come_from_the_calculator(self):
        text = dict(law_check.items(AY))
        self.assertIn("above 24L 30%", text["new_slabs"])
        self.assertEqual(text["cess"], "Cess: 4%")
        self.assertIn("2026-12-31", text["revision"])

    def test_all_same_is_current(self):
        code, out = self.run_main(["--ay", AY], {"findings": same()})
        self.assertEqual(code, 0)
        self.assertIn("OK", out)

    def test_changed_item_needs_an_update(self):
        f = same()
        f[0].update(status="changed", found="new slabs")
        r = law_check.judge({"findings": f}, AY)
        self.assertEqual(len(r["update"]), 1)
        self.assertIn("new slabs", r["update"][0])

    def test_unanswered_or_unsourced_is_unverified(self):
        f = same()
        f[0].pop("source")
        r = law_check.judge({"findings": f[:-1]}, AY)
        self.assertEqual(len(r["unverified"]), 2)
        self.assertEqual(self.run_main(["--ay", AY], {"findings": f})[0], 1)

    def test_new_rules_are_sorted(self):
        new = [{"what": "A", "applies": True, "source": SRC},
               {"what": "B", "applies": False, "source": SRC},
               {"what": "C", "applies": None, "source": SRC},
               {"what": "D", "applies": True}]
        r = law_check.judge({"findings": same(), "new": new}, AY)
        self.assertEqual([len(r[k]) for k in ("update", "later", "unverified")], [1, 1, 2])

    def test_unknown_year_stops(self):
        code, out = self.run_main(["--ay", "2030-31"])
        self.assertEqual(code, 1)
        self.assertIn("no rates", out)

    def test_bad_input(self):
        self.assertEqual(self.run_main(["--ay", "2026"])[0], 2)
        for bad in ({"id": "nope", "status": "same"}, {"id": "cess", "status": "maybe"},
                    {"id": "cess", "status": "changed", "source": SRC}):
            self.assertEqual(self.run_main(["--ay", AY], {"findings": [bad]})[0], 2)


if __name__ == "__main__":
    unittest.main()
