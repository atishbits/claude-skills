#!/usr/bin/env python3
"""Recurring dated events (sales, holidays, closures, clock changes) that fall
inside a date window in a given country. Rules live in references/events.json.

    python3 scripts/events.py COUNTRY START END     # dates as YYYY-MM-DD

Rule kinds ("when"):
  {"fixed": "MM-DD"}                         same date every year
  {"nth_weekday": [month, weekday, n]}       weekday 0=Mon; n=-1 is the last
  {"easter": offset_days}                    Western Easter Sunday + offset
  {"after": "rule-id", "days": n}            another rule's date + n days
Optional "length_days" makes an event span several days (default 1).
"countries" lists ISO 3166 alpha-2 codes, or ["*"] for everywhere.
"""
import datetime as dt
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common  # noqa: E402

RULES_FILE = os.path.join(common.REFERENCES, "events.json")


def easter(year):
    """Western (Gregorian) Easter Sunday: the anonymous Gregorian algorithm."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return dt.date(year, month, day + 1)


def nth_weekday(year, month, weekday, n):
    if n > 0:
        first = dt.date(year, month, 1)
        return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    last = nxt - dt.timedelta(days=1)
    return last - dt.timedelta(days=(last.weekday() - weekday) % 7)


def load_rules(path=RULES_FILE):
    with open(path, encoding="utf-8") as f:
        return {r["id"]: r for r in json.load(f)["events"]}


def date_of(rule_id, year, rules, _seen=None):
    seen = _seen or set()
    if rule_id in seen:
        raise ValueError(f"rule cycle at {rule_id}")
    seen.add(rule_id)
    w = rules[rule_id]["when"]
    if "fixed" in w:
        m, d = map(int, w["fixed"].split("-"))
        return dt.date(year, m, d)
    if "nth_weekday" in w:
        return nth_weekday(year, *w["nth_weekday"])
    if "easter" in w:
        return easter(year) + dt.timedelta(days=w["easter"])
    if "after" in w:
        return date_of(w["after"], year, rules, seen) + dt.timedelta(days=w["days"])
    raise ValueError(f"unknown rule in {rule_id}: {w}")


def applies(rule, country):
    cs = rule.get("countries", ["*"])
    return "*" in cs or country.upper() in cs


def in_window(country, start, end, rules=None):
    """Every event in country overlapping [start, end] inclusive, sorted."""
    rules = rules or load_rules()
    out = []
    for rid, r in rules.items():
        if not applies(r, country):
            continue
        for year in range(start.year - 1, end.year + 1):
            s = date_of(rid, year, rules)
            e = s + dt.timedelta(days=r.get("length_days", 1) - 1)
            if s <= end and e >= start:
                out.append({"id": rid, "name": r["name"], "kind": r["kind"],
                            "start": s.isoformat(), "end": e.isoformat(),
                            "tip": r.get("tip", "")})
    return sorted(out, key=lambda x: (x["start"], x["id"]))


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) != 3:
        sys.exit(__doc__)
    country, s, e = argv
    print(json.dumps(in_window(country, dt.date.fromisoformat(s), dt.date.fromisoformat(e)),
                     indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
