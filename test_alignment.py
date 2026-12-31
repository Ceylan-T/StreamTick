"""Regression tests for exact recorded-frame alignment; synthetic data only."""
import io
import unittest

from streamtick_align import align


HEADER = "robot,topic,frame_id,timestamp_ns\n"


def configuration(**pair):
    return {"version": 1, "timestamp": "timestamp_ns", "group": ["robot", "topic"],
            "frame": "frame_id", "pairs": [
                {"reference": ["R1", "camera"], "target": ["R1", "imu"], **pair}
            ]}


def run(rows, limit=50, **pair):
    return align(io.StringIO(HEADER + "".join(f"{row}\n" for row in rows)),
                 configuration(**pair), limit=limit)["pairs"][0]


class AlignmentTests(unittest.TestCase):
    def test_exact_keys_scope_and_order(self):
        result = run([
            "R1,camera,007,0", "R1,imu,7,0",
            "R2,imu,007,1", "R1,camera,7,10",
            "R1,imu,007,20", "R2,camera,7,30",
        ])
        self.assertEqual(result["matched"], 2)
        self.assertEqual(result["reference_only"], 0)
        self.assertEqual(result["target_only"], 0)
        self.assertEqual(result["coverage"], {"numerator": "1", "denominator": "1"})
        self.assertEqual(result["min_skew"], "-10")
        self.assertEqual(result["max_skew"], "20")
        self.assertEqual(result["mean_skew"], {"numerator": "5", "denominator": "1"})

    def test_whitespace_is_identity(self):
        result = run(["R1,camera,007,1", "R1,imu,007 ,1"])
        self.assertEqual((result["matched"], result["reference_only"], result["target_only"]),
                         (0, 1, 1))
        self.assertEqual(result["coverage"], {"numerator": "0", "denominator": "1"})

    def test_ambiguity_before_missing_and_no_guess(self):
        result = run([
            "R1,camera,dup,1", "R1,camera,dup,2",
            "R1,camera,match,3", "R1,imu,match,4",
            "R1,camera,ref_only,5", "R1,imu,target_only,6",
            "R1,imu,dup_target,7", "R1,imu,dup_target,8",
            "R1,camera,both,9", "R1,imu,both,10", "R1,imu,both,11",
        ])
        self.assertEqual((result["matched"], result["reference_only"],
                          result["target_only"], result["ambiguous"]), (1, 1, 1, 3))
        self.assertEqual(result["coverage"], {"numerator": "1", "denominator": "6"})
        self.assertEqual(result["min_skew"], "1")
        self.assertEqual(result["max_skew"], "1")
        kinds = [f["kind"] for f in result["findings"]]
        self.assertCountEqual(kinds, ["reference_only", "target_only"] + ["ambiguous"] * 3)
        for finding in result["findings"]:
            self.assertIsNone(finding["skew"])

    def test_exact_39_digit_skew_and_limit(self):
        tick = int("9" * 39)
        result = run([
            f"R1,camera,a,{-tick}", f"R1,imu,a,{tick}",
            f"R1,camera,b,{-tick+1}", f"R1,imu,b,{tick-1}",
        ], max_abs_skew=str(tick), limit=1)
        self.assertEqual(result["matched"], 2)
        self.assertEqual(result["min_skew"], str(2*tick-2))
        self.assertEqual(result["max_absolute_skew"], str(2*tick))
        self.assertEqual(result["mean_skew"], {"numerator": str(2*tick-1), "denominator": "1"})
        self.assertEqual(result["over_skew"], 2)
        self.assertEqual(result["omitted"], 1)
        self.assertEqual(result["trend_status"], "nonmonotonic")
        self.assertIsNone(result["skew_change_per_reference_tick"])

    def test_threshold_strict_and_trend_fraction(self):
        result = run([
            "R1,camera,a,1", "R1,imu,a,3",
            "R1,camera,b,7", "R1,imu,b,12",
        ], max_abs_skew="2")
        self.assertEqual(result["over_skew"], 1)
        self.assertEqual(result["mean_skew"], {"numerator": "7", "denominator": "2"})
        self.assertEqual(result["trend_status"], "available")
        self.assertEqual(result["skew_change_per_reference_tick"],
                         {"numerator": "1", "denominator": "2"})
        self.assertEqual(result["findings"][0]["reference_record"], 4)
        self.assertEqual(result["findings"][0]["target_record"], 5)

    def test_trend_nonmonotonic_unmatched(self):
        result = run([
            "R1,camera,a,1", "R1,imu,a,2",
            "R1,camera,unmatched,0",
            "R1,camera,b,7", "R1,imu,b,10",
        ])
        self.assertEqual(result["matched"], 2)
        self.assertEqual(result["trend_status"], "nonmonotonic")
        self.assertIsNone(result["skew_change_per_reference_tick"])

    def test_empty_and_insufficient(self):
        result = run([])
        self.assertEqual(result["matched"], 0)
        self.assertIsNone(result["coverage"])
        self.assertIsNone(result["mean_skew"])
        self.assertIsNone(result["min_skew"])
        result = run(["R1,camera,a,1", "R1,imu,a,1"])
        self.assertEqual(result["trend_status"], "insufficient")
        self.assertIsNone(result["skew_change_per_reference_tick"])

    def test_validation_unselected_group_still_checked(self):
        with self.assertRaises(ValueError):
            run(["R9,camera,any,1.2"])
        with self.assertRaises(ValueError):
            run(["R1,camera,,1"])
        with self.assertRaises(ValueError):
            run(["R1,camera,good,1,extra"])
        with self.assertRaises(ValueError):
            run(["R1,camera,good," + "9" * 40])
