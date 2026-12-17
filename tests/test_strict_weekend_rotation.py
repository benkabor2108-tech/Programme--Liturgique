import unittest
from datetime import date, timedelta
from bilingual_weekends import plan_language, validate_service_day_rotation
import random

class StrictRotationTests(unittest.TestCase):
    def test_five_weekends(self):
        codes = ["F1", "F2", "F3", "F4"]
        state = {"people": {c: {} for c in codes}}
        dates = [date(2027, 1, 2) + timedelta(days=7*w+d)
                 for w in range(5) for d in (0, 1)]
        plan = plan_language(state, "FR", dates, lambda *args: codes, {}, random.Random(1))
        previous = {}
        for day in dates:
            for role, code in enumerate(plan[day]):
                if code in previous:
                    self.assertNotEqual(previous[code][0], day.weekday())
                    self.assertNotEqual(previous[code][1], role)
                previous[code] = (day.weekday(), role)
        for i in range(0, 10, 2):
            self.assertEqual(len(set(plan[dates[i]] + plan[dates[i+1]])), 4)

    def test_impossible(self):
        codes = ["F1", "F2", "F3", "F4"]
        state = {"people": {c: {"next_role": "LECTURE"} for c in codes}}
        with self.assertRaises(ValueError):
            plan_language(state, "FR", [date(2027, 1, 2)], lambda *args: codes, {}, random.Random(1))

    def test_cross_month(self):
        prior = [{"date": "2026-12-26", "codes": {"r1": "F1"}}]
        self.assertTrue(validate_service_day_rotation([{"date": "2027-01-02", "codes": {"f_mon": "F1"}}], prior))
        with self.assertRaises(ValueError):
            validate_service_day_rotation([{"date": "2027-01-02", "codes": {"f_mon": "F1"}}, {"date": "2027-01-09", "codes": {"r1": "F1"}}], prior)
        self.assertTrue(validate_service_day_rotation([{"date": "2027-01-03", "codes": {"f_mon": "F1"}}], prior))

    def test_preserve_legacy_violations(self):
        from bilingual_weekends import validate_rotation_change
        old = [{"date": "2026-12-19", "codes": {"r1": "F1"}},
               {"date": "2026-12-26", "codes": {"f_mon": "F1"}}]
        self.assertTrue(validate_rotation_change(old, old))
        self.assertTrue(validate_rotation_change(old, old + [{"date": "2027-01-02", "codes": {"r1": "F1"}}]))
        with self.assertRaises(ValueError):
            validate_rotation_change(old, old + [{"date": "2027-01-02", "codes": {"r1": "F1"}}, {"date": "2027-01-09", "codes": {"f_mon": "F1"}}])
        self.assertTrue(validate_rotation_change(old, old + [{"date": "2027-01-03", "codes": {"r1": "F1"}}]))

    def test_diagnostic_january_mo(self):
        codes = ["M1", "M4", "M10", "M11"]
        state = {"people": {c: {"next_role": "MONITION" if c in ("M4", "M10") else "LECTURE"} for c in codes}}
        last = {"M1": 5, "M4": 6, "M10": 5, "M11": 5}
        with self.assertRaisesRegex(ValueError, r"MO.*02/01/2027.*Lecture : candidats compatibles = aucun"):
            plan_language(state, "MO", [date(2027, 1, 2)], lambda *args: codes, last, random.Random(1))

    def test_january_transition_and_february(self):
        prior = [{"date": "2027-01-30", "codes": {"r1": "F1"}}]
        with self.assertRaises(ValueError):
            validate_service_day_rotation([{"date": "2027-02-06", "codes": {"f_mon": "F1"}}], prior)
        self.assertTrue(validate_service_day_rotation([{"date": "2027-02-07", "codes": {"f_mon": "F1"}}], prior))

    def test_full_january_eligible_roster(self):
        from bilingual_weekends import generate_bilingual_weekends
        fr = ["F1","F2","F3","F5","F7","F8","F9","F13"]
        mo = ["M1","M4","M10","M11"]
        readers = {"F2","F3","F9","F13","M1","M11"}
        state = {"people": {c: {"next_role": "LECTURE" if c in readers else "MONITION"} for c in fr+mo},
                 "names": {c:c for c in fr+mo}, "history": [], "reading_pairs": [], "monition_pairs": []}
        sundays = [date(2027,1,3)+timedelta(days=7*i) for i in range(5)]
        refs = {d.isoformat(): {"r1":"test","r2":"test","ev":"test"} for d in sundays}
        def assign(s,c,role,day):
            s["people"][c]["next_role"] = "MONITION" if role == "LECTURE" else "LECTURE"
        rows, result = generate_bilingual_weekends(state,2027,1,refs,2026,lambda *a:sundays,
                     lambda s:s,lambda s,lang,d: fr if lang=="FR" else mo,assign)
        self.assertEqual(len(rows),10)
        self.assertEqual(sum(len(r["codes"]) for r in rows),40)
        self.assertEqual(state["history"],[])
        self.assertTrue(validate_service_day_rotation(rows))
        for i in range(0,10,2):
            self.assertEqual(len(set(rows[i]["codes"].values()) | set(rows[i+1]["codes"].values())),8)
