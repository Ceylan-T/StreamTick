import copy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from streamtick import audit, compare
from streamtick_policy import load_policy, validate


def policy():
    return json.loads(Path("timing-policy.json").read_text())


def scan(data, p=None):
    return audit(io.StringIO("robot,topic,timestamp_ns\n" + data),
                 policy=policy() if p is None else p, limit=0)


class PolicyTests(unittest.TestCase):
    def test_mixed_contracts(self):
        p = policy()
        # Same interleaving, camera uses a distinct nominal period/threshold.
        p["streams"][1]["expected_period"] = "33000000"
        p["streams"][1]["max_gap"] = "33000000"
        r = scan("R1,imu,0\nR1,camera,10\nR1,imu,5000000\nR1,imu,10000000\n"
                 "R1,camera,33000010\nR1,imu,15000000\n", p)
        self.assertTrue(r["policy"]["passed"])
        self.assertEqual(r["counts"]["gap"], 0)
        self.assertEqual(r["profiles"][1]["expected_period"], "33000000")
        self.assertFalse(r["findings"])

    def test_missing_unexpected_and_empty(self):
        p = policy(); p["streams"][1]["required"] = False
        r = scan("007,imu,0\n",p)
        statuses = {tuple(c["stream"]):c["status"] for c in r["policy"]["checks"]}
        self.assertEqual(statuses, {("R1","imu"):"fail",("R1","camera"):"skip",("007","imu"):"fail"})
        p["unexpected"] = "allow"
        self.assertEqual(scan("",p)["policy"]["violations"],1)
        self.assertEqual(scan("007,imu,0\n",p)["policy"]["violations"],1)

    def test_gate_not_evaluable_and_exact_boundary(self):
        p = policy()
        p["streams"] = [p["streams"][0]]
        rule = p["streams"][0]
        rule["min_records"] = 1
        rule["expected_period"] = "1"
        rule["max_mean_absolute_deviation"] = "1"
        rule["max_gap"] = "3"
        r = scan("R1,imu,0\n",p)
        self.assertEqual(r["policy"]["checks"][-1]["status"],"not_evaluable")
        r = scan("R1,imu,0\nR1,imu,2\n",p)
        self.assertTrue(r["policy"]["passed"])
        r = scan("R1,imu,0\nR1,imu,3\n",p)
        self.assertFalse(r["policy"]["passed"])
        self.assertEqual(r["counts"]["gap"],0)

    def test_invalid_and_mismatch(self):
        p = policy()
        bad = [dict(p, version=True), dict(p, group=["topic","topic"]),
               dict(p, streams=p["streams"]*2),
               dict(p, streams=[dict(p["streams"][0],max_gap=100)]),
               dict(p, streams=[dict(p["streams"][0],max_backward=False)]),
               dict(p, streams=[dict(p["streams"][0],unexpected=1)])]
        for obj in bad:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                validate(obj)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"bad.json"
            f.write_text('{"version":1,"version":1}')
            with self.assertRaisesRegex(ValueError,"duplicate"):
                load_policy(f)
        a = scan("")
        p["unexpected"] = "allow"
        with self.assertRaises(ValueError):
            compare(a,scan("",p))

    def test_cli_exit_policy_only_html(self):
        with tempfile.TemporaryDirectory() as d:
            output = str(Path(d)/"demo.html")
            cmd = [sys.executable,"streamtick.py","example.csv","--policy","timing-policy.json",
                   "--baseline","baseline.csv","--report",output]
            r = subprocess.run(cmd,capture_output=True)
            self.assertEqual(r.returncode,1,r.stderr)
            self.assertFalse(json.loads(r.stdout)["policy"]["passed"])
            self.assertTrue(json.loads(r.stdout)["baseline"]["policy"]["passed"])
            self.assertIn("Quality gate",Path(output).read_text())
            p = policy()
            for rule in p["streams"]:
                for name in ("max_backward","max_duplicate","max_gap_count","max_mean_absolute_deviation"):
                    rule.pop(name,None)
            f = Path(d)/"lenient.json";f.write_text(json.dumps(p))
            cmd = [sys.executable,"streamtick.py","example.csv","--policy",str(f)]
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,1)
            self.assertEqual(subprocess.run(cmd+["--gate-only"],capture_output=True).returncode,0)
            self.assertEqual(subprocess.run(cmd+["--single"],capture_output=True).returncode,2)


if __name__ == "__main__":
    unittest.main()
