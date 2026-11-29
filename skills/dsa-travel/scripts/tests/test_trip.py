import datetime as dt
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import events  # noqa: E402
import trip  # noqa: E402

TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "trip-template.json")
D = dt.date


class TestEvents(unittest.TestCase):
    def test_easter(self):
        self.assertEqual(events.easter(2026), D(2026, 4, 5))
        self.assertEqual(events.easter(2027), D(2027, 3, 28))
        self.assertEqual(events.easter(2024), D(2024, 3, 31))

    def test_nth_weekday(self):
        self.assertEqual(events.nth_weekday(2026, 11, 3, 4), D(2026, 11, 26))  # Thanksgiving
        self.assertEqual(events.nth_weekday(2027, 5, 0, -1), D(2027, 5, 31))   # Memorial Day
        self.assertEqual(events.nth_weekday(2026, 12, 6, -1), D(2026, 12, 27))

    def test_black_friday_in_us_window(self):
        got = events.in_window("US", D(2026, 11, 20), D(2026, 12, 2))
        ids = {e["id"]: e for e in got}
        self.assertEqual(ids["us-black-friday"]["start"], "2026-11-27")
        self.assertEqual(ids["us-black-friday"]["end"], "2026-11-29")
        self.assertEqual(ids["us-cyber-monday"]["start"], "2026-11-30")
        self.assertIn("us-thanksgiving", ids)

    def test_country_filter_and_span_overlap(self):
        self.assertFalse(any(e["id"].startswith("us-") for e in
                             events.in_window("GB", D(2026, 11, 20), D(2026, 12, 2))))
        # Golden Week starts before the window but overlaps it.
        got = [e["id"] for e in events.in_window("JP", D(2027, 5, 2), D(2027, 5, 3))]
        self.assertIn("jp-golden-week", got)

    def test_year_boundary(self):
        got = [e["id"] for e in events.in_window("GB", D(2026, 12, 30), D(2027, 1, 2))]
        self.assertEqual(got, ["new-years-eve", "new-year"])

    def test_rules_file_resolves(self):
        rules = events.load_rules()
        for rid in rules:
            events.date_of(rid, 2027, rules)


def _trip(**kw):
    base = {
        "travellers": [{"label": "A", "group": "adult"}],
        "legs": [
            {"from": "AAA", "to": "BBB", "depart": "2027-03-01T23:00", "arrive": "2027-03-02T06:00",
             "international": True},
            {"from": "BBB", "to": "CCC", "depart": "2027-03-02T09:00", "arrive": "2027-03-02T11:00",
             "international": True},
            {"from": "CCC", "to": "AAA", "depart": "2027-03-06T10:00", "arrive": "2027-03-07T02:00",
             "international": True},
        ],
        "stays": [{"city": "C", "country": "US", "check_in": "2027-03-02", "check_out": "2027-03-06"}],
    }
    base.update(kw)
    return base


class TestTrip(unittest.TestCase):
    def test_clean_trip_has_no_issues(self):
        _, _, issues = trip.check(_trip())
        self.assertEqual(issues, [])

    def test_tight_connection(self):
        t = _trip()
        t["legs"][1]["depart"] = "2027-03-02T07:00"
        _, _, issues = trip.check(t)
        self.assertEqual(issues[0]["type"], "tight_connection")
        self.assertEqual(issues[0]["minutes"], 60)

    def test_domestic_connection_threshold(self):
        t = _trip()
        for l in t["legs"][:2]:
            l["international"] = False
        t["legs"][1]["depart"] = "2027-03-02T07:30"
        _, _, issues = trip.check(t)
        self.assertEqual(issues, [])

    def test_night_without_stay(self):
        t = _trip(stays=[{"city": "C", "country": "US", "check_in": "2027-03-02",
                          "check_out": "2027-03-05"}])
        _, _, issues = trip.check(t)
        self.assertEqual(issues, [{"type": "night_without_stay", "night_of": "2027-03-05"}])

    def test_overlapping_stays(self):
        t = _trip(stays=[{"city": "C", "country": "US", "check_in": "2027-03-02", "check_out": "2027-03-04"},
                         {"city": "D", "country": "US", "check_in": "2027-03-03", "check_out": "2027-03-06"}])
        _, _, issues = trip.check(t)
        self.assertIn("stays_overlap", [i["type"] for i in issues])

    def test_long_layover_without_stay(self):
        t = _trip()
        t["legs"][1]["depart"] = "2027-03-03T00:30"
        t["legs"][1]["arrive"] = "2027-03-03T02:30"
        t["stays"][0]["check_in"] = "2027-03-03"
        _, _, issues = trip.check(t)
        types = [i["type"] for i in issues]
        self.assertIn("long_layover_no_stay", types)
        self.assertIn("night_without_stay", types)

    def test_summary_dates_and_prep(self):
        out = trip.summary(_trip(), D(2027, 1, 15))
        self.assertEqual(out["dates"]["first_departure"], "2027-03-01")
        self.assertEqual(out["dates"]["return"], "2027-03-07")
        self.assertEqual(out["dates"]["passport_valid_until"], "2027-09-07")
        self.assertEqual(out["dates"]["days_to_departure"], 45)
        items = {p["item"][:20]: p for p in out["prep"]}
        visa = next(p for p in out["prep"] if p["item"].startswith("Visa"))
        self.assertEqual(visa["due"], "2026-12-31")
        self.assertTrue(visa["overdue"])
        self.assertFalse(any(p["for"] in ("child", "elder", "cold", "sale") for p in out["prep"]))
        self.assertTrue(items)

    def test_conditional_prep(self):
        t = _trip(travellers=[{"group": "child"}, {"group": "elder", "medicines": True}])
        t["stays"][0]["weather"] = {"low_c": -3, "high_c": 4, "rain": True}
        out = trip.summary(t, D(2027, 1, 1))
        fors = {p["for"] for p in out["prep"]}
        self.assertTrue({"child", "elder", "medicines", "cold", "rain"} <= fors)
        self.assertEqual(out["weather"][0]["flags"], ["freezing", "cold", "rain"])

    def test_sale_event_adds_shopping_item(self):
        t = _trip()
        for l, (d, a) in zip(t["legs"], [("2026-11-24T23:00", "2026-11-25T06:00"),
                                         ("2026-11-25T09:00", "2026-11-25T11:00"),
                                         ("2026-11-30T10:00", "2026-12-01T02:00")]):
            l["depart"], l["arrive"] = d, a
        t["stays"][0].update(check_in="2026-11-25", check_out="2026-11-30")
        out = trip.summary(t, D(2026, 10, 1))
        self.assertIn("us-black-friday", [e["id"] for e in out["events"]])
        self.assertIn("sale", {p["for"] for p in out["prep"]})

    def test_template_is_clean(self):
        with open(TEMPLATE, encoding="utf-8") as f:
            t = json.load(f)
        out = trip.summary(t, D(2027, 1, 1))
        self.assertEqual(out["issues"], [])
        self.assertEqual(out["dates"]["nights"], 11)

    def test_clothing_counts_work_and_casual_days(self):
        t = _trip(purpose="work", activities=[
            {"date": "2027-03-02", "kind": "work"}, {"date": "2027-03-03", "kind": "work"},
            {"date": "2027-03-03", "kind": "formal", "name": "Gala"},
            {"date": "2027-03-04", "kind": "stadium", "name": "Game"}])
        out = trip.summary(t, D(2027, 1, 1))
        kinds = {k["kind"]: k for k in out["clothing"]["kinds"]}
        self.assertEqual(out["clothing"]["trip_days"], 7)  # Mar 1 to Mar 7
        self.assertEqual(kinds["work"]["days"], 2)
        self.assertEqual(kinds["casual"]["days"], 5)
        self.assertEqual(kinds["formal"]["for"], ["Gala"])
        self.assertEqual(kinds["work"]["per_day"][0]["count"], 2)
        self.assertEqual([k["kind"] for k in out["clothing"]["kinds"]],
                         ["work", "formal", "casual", "stadium"])
        self.assertIn("activities", {p["for"] for p in out["prep"]})
        self.assertNotIn("work_trip_without_work_days", [i["type"] for i in out["issues"]])

    def test_work_trip_without_work_days_and_unknown_kind(self):
        t = _trip(purpose="work", activities=[{"date": "2027-03-03", "kind": "opera"}])
        out = trip.summary(t, D(2027, 1, 1))
        types = [i["type"] for i in out["issues"]]
        self.assertIn("work_trip_without_work_days", types)
        self.assertIn("unknown_activity_kind", types)

    def test_no_activities_is_all_casual(self):
        out = trip.summary(_trip(), D(2027, 1, 1))
        self.assertEqual([k["kind"] for k in out["clothing"]["kinds"]], ["casual"])
        self.assertNotIn("activities", {p["for"] for p in out["prep"]})

    def test_dress_file_kinds_have_items(self):
        for kind, spec in trip.load_dress().items():
            with self.subTest(kind=kind):
                self.assertTrue(spec["label"])
                self.assertTrue(spec.get("per_day") or spec.get("once"))

    def test_add_months_end_of_month(self):
        self.assertEqual(trip._add_months(D(2027, 8, 31), 6), D(2028, 2, 29))


if __name__ == "__main__":
    unittest.main()
