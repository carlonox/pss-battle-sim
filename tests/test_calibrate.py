import copy
import unittest

from pss_sim.calibrate import compare_reports, format_comparison

REPORT = {
    "battleReport": {
        "a": {
            "a": {"1": {"b": 6, "o": 17}},
            "h": 1550,
            "i": 0,
            "j": 2200,
        },
        "b": {
            "a": {"1": {"b": 5, "o": 4}},
            "h": 950,
            "i": 2200,
            "j": 0,
        },
        "e": 1,
        "f": 1917,
    }
}


class CalibrateTest(unittest.TestCase):
    def test_identical_reports_have_zero_error(self):
        metrics = compare_reports(REPORT, REPORT)
        self.assertEqual(metrics["hull_damage_abs_error"], 0)
        self.assertEqual(metrics["last_frame_abs_error"], 0)

    def test_shot_count_mismatch_is_reported(self):
        expected = copy.deepcopy(REPORT)
        expected["battleReport"]["a"]["a"]["1"]["o"] = 17
        actual = copy.deepcopy(REPORT)
        actual["battleReport"]["a"]["a"]["1"]["o"] = 16
        metrics = compare_reports(expected, actual)
        self.assertEqual(metrics["shot_count_abs_error"], 1)

    def test_room_keys_do_not_affect_shot_matching(self):
        expected = copy.deepcopy(REPORT)
        actual = copy.deepcopy(REPORT)
        actual["battleReport"]["a"]["a"] = {
            "999": actual["battleReport"]["a"]["a"]["1"]
        }
        metrics = compare_reports(expected, actual)
        self.assertEqual(metrics["shot_count_abs_error"], 0)

    def test_missing_field_is_reported_not_raised(self):
        metrics = compare_reports({}, REPORT)
        self.assertTrue(metrics["missing_fields"])

    def test_format_comparison_contains_metrics(self):
        text = format_comparison(compare_reports(REPORT, REPORT))
        self.assertIn("hull_damage_abs_error", text)


if __name__ == "__main__":
    unittest.main()
