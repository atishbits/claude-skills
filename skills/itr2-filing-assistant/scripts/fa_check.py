#!/usr/bin/env python3
"""Foreign-asset checks for an ITR-2, run in every resident's filing.

Reads a JSON file describing what the return says and what the statements say,
and prints the contradictions. It checks internal consistency only: it cannot
know about an account nobody listed.

    python3 fa_check.py --ay 2026-27 --in <working folder>/fa_check.json
    python3 fa_check.py --w8ben-signed 2023-05-01
    python3 fa_check.py --revise-ay 2026-27 --total-income 900000

Input (keep it in the assessee's working folder, never in the skills repo).
Amounts are rupees; leave out what is not known and it is reported as PENDING:

    {
      "fai_years_checked": [2022, 2023, 2024, 2025],
      "fa_question": "yes",
      "rows": [{"table": "A3", "name": "Example Corp", "acquired": "2025-02-03",
                "initial": 100000, "peak": 150000, "closing": 140000,
                "income": 500, "proceeds": 0}],
      "foreign_income_fy": 500,
      "fsi_income": 500,
      "shares": [{"name": "Example Corp", "opening": 10, "received": 20,
                  "closing": 25, "declared_sold": 5}],
      "w8ben": [{"account": "Broker A", "signed": "2024-05-01"}]
    }

"fa_question" is the answer to "Do you at any time during the previous year hold
any asset outside India". "foreign_income_fy" is foreign dividends + interest on
the financial year, before foreign tax. "received" is shares credited, after any
the employer withheld.

Exit status: 0 nothing to fix, 1 something to fix or pending, 2 bad input.

Not tax advice.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys

# Value of non-property foreign assets up to which the flat penalty for a missed
# or wrong Schedule FA does not apply (since 1 Oct 2024).
RELIEF_LIMIT = 2_000_000
FIRST_FAI_YEAR = 2022
SHARE_TOLERANCE = 0.001

# Section 139(5) and 234-I, Income-tax Act 1961, as proposed in the Finance Bill
# 2026: AY -> (last day without a fee, last day to revise). Add an AY only after
# reading the law for it.
REVISION_DATES = {"2026-27": (dt.date(2026, 12, 31), dt.date(2027, 3, 31))}
REVISION_FEE_INCOME_LIMIT = 500_000
REVISION_FEE_LOW, REVISION_FEE_HIGH = 1_000, 5_000


def fa_year(ay: str) -> int:
    """Calendar year that Schedule FA covers: AY 2026-27 -> 2025."""
    m = re.fullmatch(r"(\d{4})-(\d{2})", ay)
    if not m or (int(m.group(1)) + 1) % 100 != int(m.group(2)):
        raise ValueError(f"AY must look like 2026-27, got {ay!r}")
    return int(m.group(1)) - 1


def w8ben_expiry(signed: dt.date) -> dt.date:
    """Last day of the third calendar year after the year of signing."""
    return dt.date(signed.year + 3, 12, 31)


def revision_status(ay: str, today: dt.date, total_income: int | None = None) -> str:
    """Whether a filed return can still be revised, by when, and for what fee."""
    fa_year(ay)
    if ay not in REVISION_DATES:
        return (f"AY {ay}: revision dates are not in this script; "
                "confirm them on the portal")
    free, last = REVISION_DATES[ay]
    if today > last:
        return f"AY {ay}: the time to revise ended on {last}"
    if total_income is None:
        fee = (f"Rs {REVISION_FEE_LOW:,} (total income up to Rs "
               f"{REVISION_FEE_INCOME_LIMIT:,}) or Rs {REVISION_FEE_HIGH:,}")
    elif total_income <= REVISION_FEE_INCOME_LIMIT:
        fee = f"Rs {REVISION_FEE_LOW:,}"
    else:
        fee = f"Rs {REVISION_FEE_HIGH:,}"
    if today <= free:
        return (f"AY {ay}: revise by {free} for no fee; after that a fee of {fee} "
                f"applies until {last}, the last day")
    return f"AY {ay}: revise by {last}, with a fee of {fee}"


def _rows(data, cy):
    fix, pending = [], []
    rows = data.get("rows", [])
    for r in rows:
        label = f"{r.get('table', '?')} {r.get('name', '?')}"
        peak, closing = r.get("peak"), r.get("closing")
        initial, proceeds = r.get("initial"), r.get("proceeds")
        for key in ("peak", "closing"):
            if r.get(key) is None:
                pending.append(f"{label}: {key} value missing")
        if peak == 0 and closing == 0 and not proceeds:
            fix.append(f"{label}: peak and closing are both 0")
        if peak is not None and closing is not None and peak < closing:
            fix.append(f"{label}: peak is below closing")
        if proceeds and proceeds == closing:
            fix.append(f"{label}: sale proceeds equal the closing value; "
                       "shares sold cannot also still be held")
        if r.get("table") == "A3" and initial == 0:
            fix.append(f"{label}: initial value is 0")
        if r.get("acquired") and dt.date.fromisoformat(r["acquired"]).year > cy:
            fix.append(f"{label}: acquired after 31 Dec {cy}; belongs to a later AY")
    seen = {}
    for r in rows:
        if r.get("table") != "A3" or not r.get("closing"):
            continue
        other = seen.setdefault(r["closing"], r.get("name"))
        if other != r.get("name"):
            fix.append(f"A3 {r.get('name')}: closing value is the same as "
                       f"{other}'s; likely copied from the wrong row")
    return fix, pending


def check(data: dict, ay: str, today: dt.date) -> dict:
    cy = fa_year(ay)
    fix, pending, notes = [], [], []
    rows = data.get("rows", [])
    question = data.get("fa_question")

    missing = [y for y in range(FIRST_FAI_YEAR, cy + 1)
               if y not in data.get("fai_years_checked", [])]
    if missing:
        pending.append("Foreign Assets Information report not checked for "
                       + ", ".join(map(str, missing)))

    if question is None:
        pending.append("answer to the 'any asset outside India' question not recorded")
    elif question not in ("yes", "no"):
        raise ValueError("fa_question must be 'yes' or 'no'")
    elif question == "no" and (rows or data.get("foreign_income_fy")):
        fix.append("the 'any asset outside India' question says NO, but there are "
                   "foreign assets or income")
    elif question == "yes" and not rows:
        pending.append("the question says YES but no Schedule FA row is listed")

    f, p = _rows(data, cy)
    fix += f
    pending += p

    income, fsi = data.get("foreign_income_fy"), data.get("fsi_income")
    if rows and income is None:
        pending.append("foreign dividends and interest for the financial year not worked out")
    if income and fsi is None:
        pending.append("Schedule FSI income not recorded")
    elif income and fsi != income:
        fix.append(f"foreign income is {income:,} but Schedule FSI shows {fsi:,}")

    for s in data.get("shares", []):
        gone = s["opening"] + s["received"] - s["closing"]
        sold = s.get("declared_sold", 0)
        if abs(gone - sold) > SHARE_TOLERANCE:
            fix.append(f"{s['name']}: {gone:g} shares left the account but "
                       f"{sold:g} are declared as sold")

    for w in data.get("w8ben", []):
        if not w.get("signed"):
            pending.append(f"{w['account']}: W-8BEN signing date not known")
            continue
        end = w8ben_expiry(dt.date.fromisoformat(w["signed"]))
        if end < today:
            fix.append(f"{w['account']}: W-8BEN expired on {end}")
        elif (end - today).days <= 90:
            fix.append(f"{w['account']}: W-8BEN runs out on {end}; renew it")

    # A2 is left out: some brokers put the shares' value there as well as in A3.
    known = [r["peak"] for r in rows if r.get("table") != "A2" and r.get("peak")]
    total = sum(known)
    if total > RELIEF_LIMIT:
        notes.append(f"assets listed outside A2 peak at {total:,}, above {RELIEF_LIMIT:,}: "
                     "the small-holding relief does not cover a mistake")
    return {"calendar_year": cy, "fix": fix, "pending": pending, "notes": notes}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Foreign-asset checks for an ITR-2.")
    ap.add_argument("--ay")
    ap.add_argument("--in", dest="path")
    ap.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    ap.add_argument("--w8ben-signed", type=dt.date.fromisoformat)
    ap.add_argument("--revise-ay", help="show the last dates and fee for revising")
    ap.add_argument("--total-income", type=int)
    a = ap.parse_args(argv)
    if a.w8ben_signed:
        print(f"W-8BEN signed {a.w8ben_signed} runs out on {w8ben_expiry(a.w8ben_signed)}")
        return 0
    if a.revise_ay:
        try:
            print(revision_status(a.revise_ay, a.today, a.total_income))
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        return 0
    if not (a.ay and a.path):
        ap.error("--ay and --in are both needed")
    try:
        with open(a.path, encoding="utf-8") as fh:
            result = check(json.load(fh), a.ay, a.today)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"error: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    print(f"Schedule FA period: 1 Jan - 31 Dec {result['calendar_year']}")
    for key, head in (("fix", "FIX"), ("pending", "PENDING"), ("notes", "NOTE")):
        for line in result[key]:
            print(f"{head}: {line}")
    if result["fix"]:
        print("IF ALREADY FILED: " + revision_status(a.ay, a.today, a.total_income))
    if not (result["fix"] or result["pending"]):
        print("OK: nothing contradicts. This does not prove every account was listed.")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
