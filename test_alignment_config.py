import copy
import io
import json
import unittest
from unittest.mock import patch

from streamtick_alignment_config import evaluate, load_config, validate


def config():
    return dict(version=1, timestamp="timestamp_ns", frame="frame_id",
                group=["robot", "topic"], pairs=[{
                    "reference": ["007", "camera"],
                    "target": ["007", "imu"],
                }])


class AlignmentConfigTests(unittest.TestCase):
    def test_copy_default_and_zero_threshold(self):
        raw = config()
        raw["pairs"][0]["max_abs_skew"] = "0000"
        normalized = validate(raw)
        self.assertEqual(normalized["pairs"][0]["min_matches"], 1)
        self.assertEqual(normalized["pairs"][0]["max_abs_skew"], "0")
        self.assertNotIn("min_matches", raw["pairs"][0])
        normalized["pairs"][0]["reference"][0] = "7"
        self.assertEqual(raw["pairs"][0]["reference"][0], "007")

    def test_invalid_top_level(self):
        for update in ({"version": True}, {"version": 2}, {"extra": 1},
                       {"timestamp": "frame_id"}, {"group": []},
                       {"group": ["robot", "robot"]}, {"frame": "\n"}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                validate(dict(config(), **update))

    def test_invalid_pairs(self):
        for mutation in ({"target": ["007","camera"]}, {"target": ["camera"]},
                         {"target": ["007", " "]}, {"min_matches": 0},
                         {"min_matches": True}, {"min_matches": 10**9+1},
                         {"max_abs_skew": "1e3"}, {"max_abs_skew": "-1"},
                         {"max_abs_skew": 1}, {"max_abs_skew": "9"*40},
                         {"max_abs_skew": None}, {"unknown": True}):
            raw = config()
            raw["pairs"][0].update(mutation)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate(raw)
        raw = config()
        raw["pairs"].append(copy.deepcopy(raw["pairs"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate(raw)

    def test_strict_json_load(self):
        raw = json.dumps(config()).encode()
        with patch("builtins.open", return_value=io.BytesIO(raw)):
            self.assertEqual(load_config("fixture.json"), validate(config()))
        for malformed in (raw.replace(b'"version": 1', b'"version": 1, "version": 1'),
                          b"\xff", b" " * (1024*1024+1), b'{"version": NaN}'):
            with patch("builtins.open", return_value=io.BytesIO(malformed)):
                with self.assertRaises(ValueError):
                    load_config("fixture.json")

    def test_gate_all_counts_not_only_examples(self):
        raw = config()
        raw["pairs"][0].update(min_matches=2, max_abs_skew="0")
        row = dict(reference=["007","camera"], target=["007","imu"], matched=2,
                   reference_only=0,target_only=0, ambiguous=0, over_skew=0,
                   findings=[])
        report = {"settings": validate(raw), "pairs":[row]}
        self.assertTrue(evaluate(report)["passed"])
        for name, value in (("matched",1),("reference_only",1),("target_only",1),
                            ("ambiguous",1),("over_skew",1)):
            changed = dict(report,pairs=[dict(row, **{name:value})])
            gate = evaluate(changed)
            self.assertFalse(gate["passed"])
            self.assertEqual(sum(not c["passed"] for c in gate["checks"]), 1)
        with self.assertRaises(ValueError):
            evaluate(dict(report, pairs=[dict(row, matched=True)]))

    def test_pair_identity_and_optional_threshold(self):
        row = dict(reference=["007","camera"], target=["007","imu"], matched=1,
                   reference_only=0,target_only=0, ambiguous=0, over_skew=10)
        report = {"settings":config(),"pairs":[row]}
        self.assertTrue(evaluate(report)["passed"])
        with self.assertRaisesRegex(ValueError, "identity"):
            evaluate(dict(report, pairs=[dict(row, reference=["7","camera"])]))
