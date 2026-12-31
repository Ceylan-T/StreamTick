import io
import tempfile
import unittest
from pathlib import Path

from streamtick import audit
from streamtick_report import render_report, write_report


class ReportTest(unittest.TestCase):
    def test_inert_data(self):
        name = "</script><script>alert(1)</script>"
        report = audit(io.StringIO("topic,timestamp_ns\n" + name + ",1\n" +
                                   name + ",1\n"), profile=True)
        result = render_report(report)
        self.assertNotIn(name, result)
        self.assertIn(r"\u003c/script\u003e", result)
        self.assertIn("Content-Security-Policy", result)

    def test_new_destination_only(self):
        report = audit(io.StringIO("topic,timestamp_ns\ncam,1\n"),
                       profile=True)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "new.html"
            write_report(report, path)
            self.assertIn("<!doctype html>", path.read_text("utf-8"))
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                write_report(report, path)
            self.assertEqual(path.read_bytes(), before)

    def test_version_required(self):
        report = audit(io.StringIO("topic,timestamp_ns\ncam,1\n"))
        with self.assertRaisesRegex(ValueError, "version 2"):
            render_report(report)
