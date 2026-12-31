"""Verify visible values, offline report disclosure and independent backup replay."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from examples import number_trails as cli
from octobrowse.ferry_lesson import FIELD, notices
from octobrowse.measurements import parse
from octobrowse.number_report import Report, validate_path
from octobrowse.number_series import Series
from octobrowse.number_trails import scan
from octobrowse.page_archive import write_backup
from octobrowse.readability import ReadablePage
from octobrowse.saved_pages import SavedPage, SavedPages


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.data = scan(notices(), FIELD)
        self.view = Series.select(self.data, self.data.sources[0], parse("75 min"))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name).resolve() / "report.html"

    def test_plot_gaps_limits_and_order(self):
        plot = self.view.plot()
        self.assertEqual(plot.high, parse("90 min"))
        self.assertEqual(plot.low, parse("55 min"))
        self.assertEqual(plot.values, (0, 0, 428, None, None, 857, 1000))
        self.assertEqual(plot.limit, plot.values[2])
        self.assertEqual(self.view.crossings(), (2,))
        self.assertEqual([r.limit_status(self.view.limit) for r in self.view.rows],
                         ["Above", "Above", "At limit", "—", "—", "Below", "Below"])
        self.assertEqual(self.view.rows[0].limit_status(None), "")

    def test_latest_sources_compare_only_against_their_own_history(self):
        view = Series.select(self.data, None, parse("55 min"))
        self.assertTrue(view.latest)
        self.assertEqual(view.crossings(), ())
        self.assertEqual([view.heading(r) for r in view.rows], ["Source 1 · v7", "Source 2 · v2"])
        self.assertEqual([r.compared.description for r in view.rows], ["−5 min", "+10 min"])
        self.assertEqual(Report(view).html().count('stroke="#067965"'), 0)
        self.assertEqual(Report(self.view).html().count('stroke="#067965"'), 3)

    def test_constant_and_mixed_dimensions(self):
        pages = notices()
        data = scan([pages[0], pages[1]], FIELD)
        view = Series.select(data, data.sources[0])
        self.assertEqual(view.plot().values, (500, 500))
        pages = tuple(SavedPage(i, i, ReadablePage(f"X: {s}", "Title", "https://test.example"))
                      for i, s in enumerate(["4 W", "2 m", "8 W"], 1))
        data = scan(pages, "X")
        view = Series.select(data, data.sources[0], parse("3 m"))
        self.assertEqual(view.plot().values, (None, 1000, None))
        self.assertEqual(view.plot("Power").values, (1000, None, 0))
        self.assertIsNone(view.plot("Power").limit)

    def test_missing_and_wrong_selection(self):
        data = scan(notices(), "Unknown")
        view = Series.select(data, None)
        self.assertIsNone(view.plot())
        self.assertIn("No single", Report(view).html())
        with self.assertRaises(ValueError):
            Series.select(scan([], FIELD), None)
        with self.assertRaises(ValueError):
            Series.select(data, self.data.sources[0])

    def test_identification_only_by_request(self):
        public = Report(self.view, example=True)
        for text in [public.text(), public.html()]:
            self.assertIn("Fictional", text)
            self.assertNotIn("example.test", text)
            self.assertNotIn("SHA-256", text)
            self.assertIn("1 crossing between", text)
            self.assertIn("No field", text)
            self.assertIn("2 fields", text)
            self.assertIn("−15 min", text)
        detailed = Report(self.view, identify=True)
        for text in [detailed.text(), detailed.html()]:
            self.assertIn("example.test", text)
            self.assertIn("Unicode [", text)
            self.assertIn("Crossing time: 75 min", text)
            self.assertIn(self.data.sources[0].latest.text_sha256, text)
            self.assertNotIn("Evening", text)

    def test_hostile_titles_and_unsupported_contents(self):
        page = ReadablePage("Field: <iframe src=evil> \nField: 5", "<script>alert(1)</script>",
                            "https://test.example/a?x=3&y=4")
        data = scan([SavedPage(1, 5, page)], "Field")
        report = Report(Series.select(data, None), True)
        html = report.html()
        self.assertIn("default-src 'none'", html)
        self.assertNotIn("<script", html)
        self.assertNotIn("<iframe", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&amp;y", html)
        self.assertNotIn("evil", report.text())
        self.assertNotIn("href=", html)

    def test_exact_replay_and_tampering(self):
        report = Report(self.view)
        self.path.write_bytes(report.html().encode())
        self.assertTrue(report.matches(self.path))
        self.assertFalse(Report(self.view, True).matches(self.path))
        self.path.write_bytes(self.path.read_bytes().replace(b"75 min", b"99 min"))
        self.assertFalse(report.matches(self.path))
        self.path.write_bytes(b"<script>untrusted</script>")
        self.assertFalse(report.matches(self.path))

    def test_only_regular_html_files(self):
        validate_path(self.path, existing=False)
        for dest in (self.path.with_suffix(".exe"), self.path, self.path.parent):
            with self.assertRaises(ValueError):
                validate_path(dest, existing=True)
        self.path.mkdir()
        with self.assertRaises(ValueError):
            validate_path(self.path, existing=False)

    def invoke(self, *args, field=FIELD, limit="75 min", password="example-archive-44"):
        out, errors = io.StringIO(), io.StringIO()
        replies = [limit] if "--example" in args else [field, limit]
        with redirect_stdout(out), redirect_stderr(errors), patch.object(cli, "prompt", side_effect=replies), \
                patch("examples.backup_review.prompt", return_value=password):
            status = cli.run(list(map(str, args)))
        return status, out.getvalue(), errors.getvalue()

    def test_example_and_verification(self):
        self.assertIn("90 min", self.invoke("--example")[1])
        self.assertIn("Adult fare", self.invoke("--example", "--names")[1])
        self.assertEqual(self.invoke("--example", "--html", self.path)[0], 0)
        self.assertEqual(self.invoke("--example", "--html", self.path)[0], 1)
        self.assertEqual(self.invoke("--example", "--check", self.path)[0], 0)
        self.assertEqual(self.invoke("--example", "--latest", "--check", self.path)[0], 1)
        self.assertEqual(self.invoke("--example", "--source", 0)[0], 1)
        self.assertEqual(self.invoke("--example", "--source", 3)[0], 1)
        self.assertEqual(self.invoke("--example", "--source", 2)[0], 0)
        self.assertEqual(self.invoke("--example", "--ask-limit")[0], 0)
        self.assertEqual(self.invoke("--example", "--ask-limit", limit="±")[0], 1)
        with self.assertRaises(SystemExit):
            self.invoke("--example", "--names", "--latest")

    def test_backups_round_trip_without_opening_a_profile(self):
        for suffix, secret in ((".octopages", None), (".octopagesx", "example-archive-44")):
            path = self.path.with_suffix(suffix)
            with SavedPages() as store:
                for page in notices():
                    store.save(page.page, private=False, now=page.saved_at)
                write_backup(store, path, password=secret)
            before = path.read_bytes()
            self.path.write_bytes(Report(self.view, True).html().encode("utf-8"))
            args = ("--backup", path, "--details", "--ask-limit", "--check", self.path)
            status, out, errors = self.invoke(*args)
            self.assertEqual((status, errors), (0, ""))
            self.assertIn("Exact", out)
            self.assertNotIn(secret or "example.test", out)
            self.assertEqual(self.invoke(*args, field="Adult fare")[0], 1)
            self.assertEqual(self.invoke(*args, limit="range")[0], 1)
            if secret:
                self.assertEqual(self.invoke(*args, password="invalid-password")[0], 1)
            self.assertEqual(path.read_bytes(), before)
