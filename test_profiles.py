import io
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from streamtick import audit, compare


def rows(data):
    return io.StringIO("topic,timestamp_ns\n" + data)


class ProfileChecks(unittest.TestCase):
    def test_interleaved_precision(self):
        x = 10**38
        content = f"007,0\n7,9\n007,{x}\n7,12\n007,{2*x//1 - 1}\n"
        r = audit(rows(content), profile=True, expected_period=x)
        a, b = r["profiles"]
        self.assertEqual(a["stream"], ["007"])
        self.assertEqual(a["mean_interval"], {"numerator": str(2*x-1), "denominator": "2"})
        self.assertEqual(a["variance_interval"], {"numerator": "1", "denominator": "4"})
        self.assertEqual(a["mean_absolute_deviation_from_expected"],
                         {"numerator": "1", "denominator": "2"})
        self.assertEqual(b["min_interval"], "3")

    def test_gap_positive_and_reset_excluded(self):
        r = audit(rows("a,0\nb,0\na,10\na,10\na,2\na,13\n"),
                  profile=True, expected_period=10, max_gap=10, limit=0)
        a, b = r["profiles"]
        self.assertEqual(a["counts"], {"backward": 1, "duplicate": 1, "gap": 1})
        self.assertEqual(a["positive_intervals"], 2)
        self.assertEqual(a["mean_interval"], {"numerator": "21", "denominator": "2"})
        self.assertEqual(a["min_interval"], "10")
        self.assertEqual(a["max_interval"], "11")
        self.assertEqual(b["positive_intervals"], 0)
        self.assertIsNone(b["mean_interval"])
        self.assertIsNone(b["variance_interval"])
        self.assertIsNone(b["min_interval"])
        self.assertEqual(r["findings"], [])
        self.assertEqual(r["omitted"], 3)

    def test_profile_without_expected(self):
        data = "a,1\na,2\n"
        a, b = audit(rows(data)), audit(rows(data), profile=True)
        self.assertEqual(b["version"], 2)
        self.assertIsNone(b["expected_period"])
        self.assertIsNone(b["profiles"][0]["mean_absolute_deviation_from_expected"])
        self.assertEqual(a, {**{k:v for k,v in b.items() if k in a}, "version": 1})
        for invalid in (0, -1, 1.2, True):
            with self.assertRaises(ValueError):
                audit(rows(data), expected_period=invalid)

    def test_compare(self):
        baseline = audit(rows("007,0\n007,1\n7,0\nsolo,0\n"), profile=True)
        current = audit(rows("007,0\n007,0\n007,1\nsolo,0\nnew,0\n"), profile=True)
        r = compare(current, baseline)
        p = {tuple(c["stream"]): c for c in r["comparison"]}
        self.assertEqual(p[("7",)]["status"], "removed")
        self.assertEqual(p[("new",)]["status"], "added")
        self.assertEqual(p[("007",)]["finding_rate_delta"],
                         {"numerator": "1", "denominator": "2"})
        self.assertIsNone(p[("solo",)]["finding_rate_delta"])
        self.assertNotIn("baseline", current)
        with self.assertRaises(ValueError):
            compare(current, audit(rows("a,0"), profile=True, max_gap=1))

    def test_cli_comparison_and_html(self):
        with TemporaryDirectory() as temp:
            output = Path(temp) / "report.html"
            cmd = [sys.executable, "streamtick.py", "example.csv", "--baseline",
                   "baseline.csv", "--max-gap", "10000000", "--report", str(output)]
            result = subprocess.run(cmd, capture_output=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["version"], 2)
            self.assertEqual(report["baseline"]["version"], 2)
            self.assertEqual(set(p["status"] for p in report["comparison"]), {"matched"})
            self.assertIn(b"<!doctype html>", output.read_bytes().lower())
            initial = output.read_bytes()
            result = subprocess.run(cmd, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b"")
            self.assertEqual(output.read_bytes(), initial)


if __name__ == "__main__":
    unittest.main()
