from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from versionmatch.cli import VersionError, compare, main, read_version


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.package = self.root / "package.json"
        self.pyproject = self.root / "pyproject.toml"
        self.plain = self.root / "VERSION"
        self.package.write_text('{"version":"1.2.3","private":"secret"}', encoding="utf-8")
        self.pyproject.write_text('[project]\nname="example"\nversion="1.2.3"\n[tool.fixture]\nprivate="secret"\n', encoding="utf-8")
        self.plain.write_text("1.2.3\n", encoding="utf-8")

    def test_equal_all_formats(self):
        report = compare([(self.package, None), (self.pyproject, None), (self.plain, None)])
        self.assertTrue(report["match"])
        self.assertEqual(report["expected"], "1.2.3")
        self.assertNotIn("secret", json.dumps(report))
        self.assertNotIn(str(self.root), json.dumps(report))

    def test_exact_mismatch(self):
        self.plain.write_text("1.2.3+build\n", encoding="utf-8")
        report = compare([(self.package, None), (self.plain, None)])
        self.assertFalse(report["match"])
        self.assertFalse(report["files"][1]["matches"])

    def test_explicit_plain_and_expect(self):
        custom = self.root / "release.version"
        custom.write_text(" v1.2.3 ", encoding="utf-8")
        self.assertTrue(compare([(custom, "plain")], expected="v1.2.3")["match"])
        with self.assertRaises(VersionError):
            read_version(custom)

    def test_real_toml_parser(self):
        self.pyproject.write_text('["project"]\n"version" = "2.3.4" # comment\n[tool.any]\nversion="9.9.9"\n', encoding="utf-8")
        self.assertEqual(read_version(self.pyproject), "2.3.4")

    def test_dynamic_version_rejected(self):
        self.pyproject.write_text('[project]\nversion="1.2.3"\ndynamic=["version"]\n', encoding="utf-8")
        with self.assertRaises(VersionError):
            read_version(self.pyproject)

    def test_metadata_parse_errors(self):
        for content in ('{"version":"1.0","version":"2.0"}','{"version":"1","x":NaN}','[]','{"version":1}', '{"version":"1.2.3"'):
            self.package.write_text(content, encoding="utf-8")
            with self.subTest(content=content), self.assertRaises(VersionError):
                read_version(self.package)
        for content in ('[project]\nversion="1"\nversion="2"','[tool.poetry]\nversion="1"','[project]\nversion=3'):
            self.pyproject.write_text(content, encoding="utf-8")
            with self.subTest(content=content), self.assertRaises(VersionError):
                read_version(self.pyproject)

    def test_invalid_tokens(self):
        for value in ("", "release", "1.2 3", "1\n2", "1;echo", "1"*129, "១"):
            self.plain.write_text(value, encoding="utf-8")
            with self.subTest(value=value), self.assertRaises(VersionError):
                read_version(self.plain)

    def test_bom_and_version_forms(self):
        self.plain.write_bytes(b"\xef\xbb\xbf1!2.0rc1+build.5\n")
        self.assertEqual(read_version(self.plain), "1!2.0rc1+build.5")

    def test_file_bounds(self):
        with patch("versionmatch.cli.MAX_BYTES", 2), self.assertRaises(VersionError):
            read_version(self.plain)
        self.plain.write_bytes(b"\xff")
        with self.assertRaises(VersionError):
            read_version(self.plain)
        with self.assertRaises(VersionError):
            read_version(self.root / "missing" / "VERSION")

    def test_compare_bounds(self):
        with self.assertRaises(VersionError):
            compare([(self.plain, None)])
        with self.assertRaises(VersionError):
            compare([(self.plain, None)]*21)
        with self.assertRaises(VersionError):
            compare([(self.plain, None)], expected="invalid")

    def test_cli_match_and_mismatch(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(self.package), str(self.pyproject), "--json"]), 0)
        self.assertTrue(json.loads(out.getvalue())["match"])
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(self.package), "--expect", "2.0.0", "--json"]), 1)
        self.assertFalse(json.loads(out.getvalue())["match"])

    def test_cli_error_redaction(self):
        self.package.write_text('{"version":"private data"}', encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(self.package), str(self.plain), "--json"]), 2)
        self.assertNotIn("private data", out.getvalue())
        self.assertIn("input 1", json.loads(out.getvalue())["error"])


if __name__ == "__main__":
    unittest.main()
