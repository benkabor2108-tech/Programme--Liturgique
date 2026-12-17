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
