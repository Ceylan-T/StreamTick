import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from streamtick import audit


class Checks(unittest.TestCase):
    def test_interleaved(self):
        with open("example.csv") as f:
            r = audit(f, max_gap=10000000)
        self.assertEqual(r["counts"], dict(backward=1, duplicate=1, gap=1))
        self.assertEqual([(i["previous_record"], i["record"], i["delta"])
                          for i in r["findings"]],
                         [(3, 5, "0"), (4, 6, "-1"), (6, 7, "40000000")])

    def test_threshold(self):
        data = "topic,timestamp_ns\na,0\na,10\na,30\n"
        self.assertEqual(audit(io.StringIO(data), max_gap=10)["counts"]["gap"], 1)
        self.assertFalse(audit(io.StringIO(data))["findings"])

    def test_composite(self):
        data = "r,t,x\n007,a,1\n7,a,0\n7,b,-2\n007,a,2\n"
        r = audit(io.StringIO(data), timestamp="x", group=("r", "t"))
        self.assertEqual(r["streams"], 3)
        self.assertFalse(r["findings"])

    def test_limit(self):
        r = audit(io.StringIO("t\n2\n1\n1\n0\n"), timestamp="t", group=[], limit=0)
        self.assertEqual(r["omitted"], 3)
        self.assertEqual(r["counts"]["backward"], 2)

    def test_multiline(self):
        r = audit(io.StringIO('topic,timestamp_ns\n"a\nb",1\n"a\nb",1\n'))
        self.assertEqual(r["findings"][0]["record"], 3)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "test.csv"
            for rows, status in [("a,1\na,2", 0), ("a,1\na,1", 1),
                                 ("a,2\na,1\na,NaN", 2)]:
                path.write_text("topic,timestamp_ns\n" + rows, encoding="utf-8-sig")
                p = subprocess.run([sys.executable, "streamtick.py", str(path)],
                                   capture_output=True)
                self.assertEqual(p.returncode, status)
                if status == 2:
                    self.assertFalse(p.stdout)
                else:
                    self.assertEqual(json.loads(p.stdout)["records"], 2)

    def test_reject_invalid(self):
        for body in ("", "topic,topic,timestamp_ns\na,b,1", "x,y\n1,2",
                     *("topic,timestamp_ns\n" + row for row in
                       ("", "a", "a,1,2", ",1", "a,1.2", "a,1e3", "a," + "9"*40))):
            with self.subTest(body=body), self.assertRaises(ValueError):
                audit(io.StringIO(body))
