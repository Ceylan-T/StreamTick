"""Exercise the installed alignment CLI module end-to-end on synthetic CSV."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent
CSV = ROOT / "alignment.csv"
CONFIG = ROOT / "alignment.json"


class AlignmentCLITests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "streamtick_align_cli", str(CSV),
             "--config", str(CONFIG), *map(str, args)],
            cwd=ROOT, capture_output=True, timeout=10
        )

    def test_demo_and_zero_retained_examples(self):
        result = self.run_cli("--limit", 0)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report["gate"]["passed"])
        for pair in report["pairs"]:
            self.assertEqual(pair["findings"], [])
        self.assertGreater(report["pairs"][0]["omitted"], 0)

    def test_clean_pair_pass(self):
        config = json.loads(CONFIG.read_text())
        config["pairs"] = [config["pairs"][1]]
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "one.json"
            p.write_text(json.dumps(config), encoding="utf-8")
            result = self.run_cli("--config", p)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["gate"]["passed"])

    def test_html_and_invalid_limit(self):
        result = self.run_cli("--format", "html")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b"<html", result.stdout.lower())
        result = self.run_cli("--limit", -1)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertFalse(result.stdout)


if __name__ == "__main__":
    unittest.main()
