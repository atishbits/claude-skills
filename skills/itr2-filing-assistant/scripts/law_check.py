#!/usr/bin/env python3
"""Is the tax law this skill holds still current? Run in every filing.

This script does not go online. It lists what the skill assumes, the model looks
each item up in official sources, and the script judges the answers.

    python3 law_check.py --ay 2026-27
    python3 law_check.py --ay 2026-27 --in <working folder>/law_check.json

Input: one finding per item listed by the first command, plus anything the skill
does not mention at all.

    {
      "findings": [{"id": "cess", "status": "same", "source": "https://..."},
                   {"id": "due_date", "status": "changed", "found": "31 August",
                    "source": "https://..."}],
      "new": [{"what": "New fee for ...", "applies": true, "source": "https://..."}]
    }

"status" is same, changed or unverified. "applies" is whether a new rule affects
the year being filed; use null when that is not clear.

Exit status: 0 the skill is current, 1 it is not or something is unverified,
2 bad input. Not tax advice.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

import fa_check
import tax_calc

# When a maintainer last compared the skill with the sources in
# references/12_law_updates.md. Change it only after doing that.
LAST_REVIEWED = dt.date(2026, 12, 30)
STATUSES = ("same", "changed", "unverified")


def _bands(bands, unit=100_000) -> str:
    out, lower = [], 0
    for upper, rate in bands:
        span = f"above {lower / unit:g}L" if upper == tax_calc.INF else f"to {upper / unit:g}L"
        out.append(f"{span} {rate * 100:g}%")
        lower = upper
    return ", ".join(out)


def items(ay: str) -> list[tuple[str, str]]:
    """What the skill assumes for this AY, taken from the scripts that use it."""
    fa_check.fa_year(ay)
    if ay not in tax_calc.RATES:
        return []
    r = tax_calc.RATES[ay]
    new, old, sp = r["new"], r["old"], r["special"]
    out = [
        ("new_slabs", "New regime slabs: " + _bands(new["slabs"])),
        ("new_rebate", f"New regime rebate 87A: up to Rs {new['rebate_87a']['max']:,}, "
                       f"income to Rs {new['rebate_87a']['income_limit']:,}"),
        ("new_std_deduction", f"New regime standard deduction: Rs {new['std_deduction_salary']:,}"),
        ("old_regime", f"Old regime: exemption Rs {old['basic_exemption']['default']:,}, "
                       f"standard deduction Rs {old['std_deduction_salary']:,}, "
                       f"rebate Rs {old['rebate_87a']['max']:,}"),
        ("surcharge", "Surcharge, new regime: " + _bands(new["surcharge"])
         + f"; capped at {r['surcharge_cap_special'] * 100:g}% on 111A/112/112A/dividend"),
        ("cess", f"Cess: {r['cess'] * 100:g}%"),
        ("capital_gains", f"Capital gains: 111A {sp['stcg_111a'] * 100:g}%, 112A "
                          f"{sp['ltcg_112a'] * 100:g}% above Rs {sp['ltcg_112a_exemption']:,}, "
                          f"112 {sp['ltcg_other'] * 100:g}%"),
        ("due_date", "ITR-2 due date: 31 July of the AY, unless extended; belated: 31 December"),
        ("schedule_al", "Schedule AL: total income above Rs 1,00,00,000"),
        ("fa_relief", "Black Money Act penalty relief: non-property foreign assets up to "
                      f"Rs {fa_check.RELIEF_LIMIT:,}"),
        ("form_changes", "ITR-2 form, schema and validation rules: no new schedule or question "
                         "the worksheet lacks"),
        ("disclosure_scheme", "Any open disclosure or amnesty scheme, and its last date"),
    ]
    if ay in fa_check.REVISION_DATES:
        free, last = fa_check.REVISION_DATES[ay]
        out.append(("revision", f"Revised return: free to {free}, then a fee of Rs "
                                f"{fa_check.REVISION_FEE_LOW:,} or Rs "
                                f"{fa_check.REVISION_FEE_HIGH:,} to {last}"))
    return out


def judge(data: dict, ay: str) -> dict:
    """Sort the findings; every listed item must be answered with a source."""
    known = dict(items(ay))
    update, unverified, later = [], [], []
    answered = set()
    for f in data.get("findings", []):
        if f["id"] not in known:
            raise ValueError(f"unknown item {f['id']!r}")
        if f["status"] not in STATUSES:
            raise ValueError(f"{f['id']}: status must be one of {', '.join(STATUSES)}")
        answered.add(f["id"])
        if f["status"] == "unverified" or not f.get("source"):
            unverified.append(f"{f['id']}: {known[f['id']]}")
        elif f["status"] == "changed":
            if not f.get("found"):
                raise ValueError(f"{f['id']}: 'found' is needed when status is changed")
            update.append(f"{f['id']}: skill has [{known[f['id']]}]; "
                          f"source says [{f['found']}] {f['source']}")
    unverified += [f"{k}: {v}" for k, v in known.items() if k not in answered]
    for n in data.get("new", []):
        line = f"{n['what']} {n.get('source') or '(no source)'}"
        if n.get("applies") is None or not n.get("source"):
            unverified.append("new rule: " + line)
        elif n["applies"]:
            update.append("not in the skill: " + line)
        else:
            later.append(line)
    return {"update": update, "unverified": unverified, "later": later}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check that the skill's tax law is current.")
    ap.add_argument("--ay", required=True)
    ap.add_argument("--in", dest="path")
    ap.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    a = ap.parse_args(argv)
    try:
        listed = items(a.ay)
        if not listed:
            print(f"UPDATE NEEDED: the skill holds no rates for AY {a.ay}. Do not compute "
                  "tax until they are added and confirmed.")
            return 1
        if not a.path:
            print(f"Skill last reviewed {LAST_REVIEWED} ({(a.today - LAST_REVIEWED).days} days ago)."
                  f" Look up each item for AY {a.ay}:")
            for key, text in listed:
                print(f"  {key}: {text}")
            return 0
        with open(a.path, encoding="utf-8") as fh:
            result = judge(json.load(fh), a.ay)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"error: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    for key, head in (("update", "UPDATE NEEDED"), ("unverified", "UNVERIFIED"),
                      ("later", "LATER YEAR")):
        for line in result[key]:
            print(f"{head}: {line}")
    if result["update"] or result["unverified"]:
        return 1
    print(f"OK: every listed rule for AY {a.ay} matches its source.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
