#!/usr/bin/env python3
"""Everything with one right answer about a trip file (format: trip-template.json).

    python3 scripts/trip.py summary TRIP.json [--today YYYY-MM-DD]

Prints JSON with:
  timeline     legs and stays in date order
  issues       nights with no stay, tight or overnight connections, stays that
               overlap, legs out of order
  dates        first departure, return, trip length, days until departure,
               the date the passport must stay valid until (return + 6 months)
  events       recurring events overlapping each stay (references/events.json)
  weather      flags per stay from the low/high/rain the model filled in
  clothing     outfits per kind of day (work, formal, stadium, hike, ...) from
               the trip's activities and references/dress.json; days with no
               work are counted as casual
  prep         the before-you-leave checklist with a due date per item and
               whether it is overdue

Leg times are local to their airport or station, as booking emails give them,
so a connection is next departure minus previous arrival at the same place.
"""
import argparse
import datetime as dt
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common  # noqa: E402
import events  # noqa: E402

MIN_CONNECTION_MIN = {"international": 120, "domestic": 60}
OVERNIGHT_CONNECTION_MIN = 6 * 60   # a layover this long or more needs a plan
STOPOVER_MIN = 24 * 60              # beyond this it is a stop, judged by its nights

DRESS_FILE = os.path.join(common.REFERENCES, "dress.json")

# (days before first departure, item, condition). Conditions: always,
# international, child, elder, sale, cold, rain, hot, medicines, activities.
PREP = [
    (90, "Check every passport is valid until {passport_valid_until} and has blank pages", "international"),
    (60, "Visa, eVisa or travel authorisation for each traveller and each transit country", "international"),
    (45, "Travel insurance covering every traveller and the whole trip", "international"),
    (45, "Vaccines or health certificates the destination asks for", "international"),
    (30, "Forex card or cash, and a card with no foreign-transaction fee", "international"),
    (30, "eSIM or roaming plan for each phone", "international"),
    (30, "Tell banks and card issuers the travel dates", "international"),
    (30, "Cover at home: house help, pets, plants, mail, bills due while away", "always"),
    (21, "Child's documents (consent letter if travelling with one parent), seat and meal requests", "child"),
    (14, "Shopping list with target prices for sales during the trip; check voltage and warranty", "sale"),
    (14, "Medicine stock for the whole trip plus a few days, with prescriptions or a doctor's note", "medicines"),
    (14, "Warm layers, thermals, gloves and a hat for cold legs", "cold"),
    (10, "Dress codes for planned events and work days; buy or borrow anything missing", "activities"),
    (10, "Wheelchair or assistance request with the airline, and seat choice near the aisle", "elder"),
    (7, "Re-check the forecast for each stop and finalise the packing list", "always"),
    (7, "Download offline maps, tickets and entertainment (kids' shows and games if a child travels)", "always"),
    (7, "Airport transfers both ends; confirm every stay and its check-in time", "always"),
    (3, "Rain gear: compact umbrella or rain jacket, quick-dry shoes", "rain"),
    (3, "Sun protection: sunscreen, hat, sunglasses, water bottle", "hot"),
    (2, "Web check-in and seat selection as soon as it opens", "always"),
    (2, "Offline copies of passports, visas, bookings and insurance on every phone", "always"),
    (1, "Pack, weigh bags against the allowance, charge power banks", "always"),
    (0, "Carry-on: documents, medicines, chargers, a change of clothes, snacks", "always"),
]


def _d(s):
    return dt.date.fromisoformat(s[:10])


def _t(s):
    return dt.datetime.fromisoformat(s[:16])


def _add_months(d, months):
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    for day in (d.day, 30, 29, 28):
        try:
            return dt.date(y, m, day)
        except ValueError:
            continue


def check(trip):
    legs = sorted(trip.get("legs", []), key=lambda l: l["depart"])
    stays = sorted(trip.get("stays", []), key=lambda s: s["check_in"])
    issues = []

    for a, b in zip(legs, legs[1:]):
        if a["to"] == b["from"]:
            gap = (_t(b["depart"]) - _t(a["arrive"])).total_seconds() / 60
            intl = a.get("international") or b.get("international")
            need = MIN_CONNECTION_MIN["international" if intl else "domestic"]
            arr, dep = _d(a["arrive"]), _d(b["depart"])
            if gap < 0:
                issues.append({"type": "legs_out_of_order", "at": a["to"], "minutes": int(gap)})
            elif gap < need:
                issues.append({"type": "tight_connection", "at": a["to"], "minutes": int(gap),
                               "minimum": need})
            elif OVERNIGHT_CONNECTION_MIN <= gap < STOPOVER_MIN and not _covered_by_stay(arr, dep, stays):
                issues.append({"type": "long_layover_no_stay", "at": a["to"],
                               "minutes": int(gap)})

    for a, b in zip(stays, stays[1:]):
        if _d(b["check_in"]) < _d(a["check_out"]):
            issues.append({"type": "stays_overlap", "a": a.get("city"), "b": b.get("city"),
                           "from": b["check_in"], "to": a["check_out"]})

    if legs:
        start, end = _d(legs[0]["depart"]), _d(legs[-1]["depart"])
        night = start
        while night < end:
            if not _night_covered(night, stays, legs):
                issues.append({"type": "night_without_stay", "night_of": night.isoformat()})
            night += dt.timedelta(days=1)

    return legs, stays, issues


def _covered_by_stay(first, last, stays):
    return all(any(_d(s["check_in"]) <= n < _d(s["check_out"]) for s in stays)
               for n in _dates(first, last))


def _dates(first, last):
    n = first
    while n < last:
        yield n
        n += dt.timedelta(days=1)


def _night_covered(night, stays, legs):
    if any(_d(s["check_in"]) <= night < _d(s["check_out"]) for s in stays):
        return True
    # On a plane or train through the night.
    return any(_d(l["depart"]) <= night < _d(l["arrive"]) for l in legs)


def weather_flags(stay):
    w = stay.get("weather") or {}
    flags = []
    low, high = w.get("low_c"), w.get("high_c")
    if low is not None and low <= 0:
        flags.append("freezing")
    if low is not None and low < 10:
        flags.append("cold")
    if high is not None and high >= 32:
        flags.append("hot")
    if w.get("rain"):
        flags.append("rain")
    if w.get("snow"):
        flags.append("snow")
    return flags


def load_dress(path=DRESS_FILE):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["kinds"]


def clothing(trip, legs, dress=None):
    """Outfits per kind of day. Every day from first departure to return is
    a day to dress for; a day with a work activity is a work day, every other
    day is casual. Other activities add their outfits on top."""
    dress = dress or load_dress()
    first, last = _d(legs[0]["depart"]), _d(legs[-1]["arrive"])
    days = [d.isoformat() for d in _dates(first, last + dt.timedelta(days=1))]
    by_kind, unknown = {}, []
    for a in trip.get("activities", []):
        kind = a.get("kind")
        if kind not in dress:
            unknown.append({"kind": kind, "date": a.get("date"), "name": a.get("name")})
            continue
        by_kind.setdefault(kind, {"dates": set(), "names": []})
        by_kind[kind]["dates"].add(a["date"][:10])
        if a.get("name"):
            by_kind[kind]["names"].append(a["name"])
    work_dates = by_kind.get("work", {}).get("dates", set())
    by_kind["casual"] = {"dates": {d for d in days if d not in work_dates}, "names": []}
    if not by_kind["casual"]["dates"]:
        del by_kind["casual"]

    out = []
    for kind, info in by_kind.items():
        n = len(info["dates"])
        spec = dress[kind]
        out.append({"kind": kind, "label": spec["label"], "days": n,
                    "dates": sorted(info["dates"]), "for": info["names"],
                    "per_day": [{"item": i, "count": n} for i in spec.get("per_day", [])],
                    "once": spec.get("once", [])})
    order = list(dress)
    out.sort(key=lambda k: order.index(k["kind"]))
    res = {"trip_days": len(days), "kinds": out}
    if unknown:
        res["unknown_kinds"] = unknown
    return res


def summary(trip, today):
    legs, stays, issues = check(trip)
    out = {"name": trip.get("name"), "timeline": {"legs": legs, "stays": stays}, "issues": issues}
    if not legs:
        out["issues"].append({"type": "no_legs"})
        return out

    first, last = _d(legs[0]["depart"]), _d(legs[-1]["arrive"])
    international = any(l.get("international") for l in legs)
    valid_until = _add_months(last, 6)
    out["dates"] = {"first_departure": first.isoformat(), "return": last.isoformat(),
                    "nights": (last - first).days, "days_to_departure": (first - today).days,
                    "passport_valid_until": valid_until.isoformat() if international else None}

    out["events"] = []
    for s in stays:
        for e in events.in_window(s["country"], _d(s["check_in"]), _d(s["check_out"])):
            out["events"].append({**e, "city": s.get("city"), "country": s["country"]})

    out["weather"] = [{"city": s.get("city"), "flags": weather_flags(s)} for s in stays]
    out["clothing"] = clothing(trip, legs)
    if trip.get("purpose") in ("work", "mixed") and not any(
            a.get("kind") == "work" for a in trip.get("activities", [])):
        out["issues"].append({"type": "work_trip_without_work_days"})
    for u in out["clothing"].get("unknown_kinds", []):
        out["issues"].append({"type": "unknown_activity_kind", **u})

    trav = trip.get("travellers", [])
    flags = {"always"}
    if international:
        flags.add("international")
    if any(t.get("group") == "child" for t in trav):
        flags.add("child")
    if any(t.get("group") == "elder" for t in trav):
        flags.add("elder")
    if any(t.get("medicines") for t in trav):
        flags.add("medicines")
    if trip.get("activities"):
        flags.add("activities")
    if any(e["kind"] == "sale" for e in out["events"]):
        flags.add("sale")
    for w in out["weather"]:
        flags.update(w["flags"])
    if "freezing" in flags or "snow" in flags:
        flags.add("cold")

    prep = []
    for days, item, cond in PREP:
        if cond not in flags:
            continue
        due = first - dt.timedelta(days=days)
        prep.append({"due": due.isoformat(), "item": item.format(passport_valid_until=valid_until),
                     "overdue": due < today, "for": cond})
    out["prep"] = prep
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Trip checks, events and prep dates.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("summary")
    s.add_argument("trip")
    s.add_argument("--today", default=dt.date.today().isoformat())
    a = ap.parse_args(argv)
    trip = common.load_json(a.trip)
    if trip is None:
        sys.exit(f"no trip file at {a.trip}")
    print(json.dumps(summary(trip, dt.date.fromisoformat(a.today)), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
