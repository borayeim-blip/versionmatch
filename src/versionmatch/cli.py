"""Read-only version equality checks for explicit local metadata files."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 compatibility
    import tomli as tomllib

MAX_BYTES = 1024 * 1024
MAX_FILES = 20
MAX_VERSION = 128


class VersionError(ValueError):
    """Unsupported or unreadable static metadata."""


def _version(value: object) -> str:
    # A bounded ASCII token, not a semantic-version or PEP 440 validator.
    # Require a numeric component; reject shell syntax, controls and whitespace.
    if not isinstance(value, str) or len(value) > MAX_VERSION or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.!+_-]*", value) or not re.search(r"[0-9]", value):
        raise VersionError("version must be a nonempty bounded ASCII version token with a digit")
    return value


def _text(path: Path) -> str:
    try:
        if not path.is_file():
            raise VersionError("input must be a regular local file")
        with path.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
    except OSError as exc:
        raise VersionError("could not read the input file") from exc
    if len(raw) > MAX_BYTES:
        raise VersionError("file exceeds the 1 MiB size limit")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise VersionError("input is not valid UTF-8") from exc


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise VersionError("JSON contains duplicate object keys")
        result[key] = value
    return result


def _reject_constant(_: str) -> None:
    raise VersionError("JSON contains a non-standard numeric constant")


def read_version(path: Path, kind: str | None = None) -> str:
    """Read static version metadata only: no subprocess, imports, or build hooks."""
    if kind is None:
        kind = {"package.json": "json", "pyproject.toml": "toml",
                "VERSION": "plain", "VERSION.txt": "plain"}.get(path.name)
    if kind not in ("json", "toml", "plain"):
        raise VersionError("unsupported filename; use package.json, pyproject.toml, VERSION, VERSION.txt or --plain FILE")
    data = _text(path)
    if kind == "plain":
        return _version(data.strip())
    if kind == "json":
        try:
            metadata = json.loads(data, object_pairs_hook=_unique_object,
                                  parse_constant=_reject_constant)
        except VersionError:
            raise
        except (ValueError, RecursionError) as exc:
            raise VersionError("invalid or overly nested package.json") from exc
        if not isinstance(metadata, dict):
            raise VersionError("package.json root must be an object")
        return _version(metadata.get("version"))
    try:
        metadata = tomllib.loads(data)
    except (ValueError, RecursionError) as exc:
        raise VersionError("invalid or overly nested pyproject.toml") from exc
    project = metadata.get("project")
    if not isinstance(project, dict):
        raise VersionError("pyproject.toml has no static [project] metadata")
    dynamic = project.get("dynamic", [])
    if not isinstance(dynamic, list) or any(not isinstance(item, str) for item in dynamic):
        raise VersionError("project.dynamic must contain strings")
    if "version" in dynamic:
        raise VersionError("dynamic project versions are not evaluated")
    return _version(project.get("version"))


def compare(files: list[tuple[Path, str | None]], *, expected: str | None = None) -> dict:
    """Compare exact version strings; report only metadata and input positions."""
    if not (1 if expected is not None else 2) <= len(files) <= MAX_FILES:
        raise VersionError(f"select 2–{MAX_FILES} files, or 1–{MAX_FILES} with --expect")
    if expected is not None:
        expected = _version(expected)
    rows = []
    for index, (path, kind) in enumerate(files, 1):
        try:
            version = read_version(path, kind)
        except VersionError as exc:
            # An input position identifies the file without exposing full paths or raw content.
            raise VersionError(f"input {index}: {exc}") from exc
        rows.append({"input": index, "format": kind or {"package.json":"json","pyproject.toml":"toml"}.get(path.name, "plain"), "version": version})
    target = expected if expected is not None else rows[0]["version"]
    for row in rows:
        row["matches"] = row["version"] == target
    return {"match": all(row["matches"] for row in rows), "expected": target,
            "comparison": "exact-string", "files": rows}


def main(argv: list[str] | None = None) -> int:
    from . import __version__
    parser = argparse.ArgumentParser(prog="versionmatch", description="Compare static version metadata in explicitly selected local files")
    parser.add_argument("--version", action="version", version=f"versionmatch {__version__}")
    parser.add_argument("files", nargs="*", type=Path, help="package.json, pyproject.toml, VERSION or VERSION.txt")
    parser.add_argument("--plain", action="append", type=Path, default=[], metavar="FILE", help="Explicitly select a plain version file with any filename (repeatable)")
    parser.add_argument("--expect", metavar="VERSION", help="Compare all files to this exact string, rather than first input")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = compare([(p, None) for p in args.files] + [(p, "plain") for p in args.plain], expected=args.expect)
    except VersionError as exc:
        if args.json:
            print(json.dumps({"match": False, "error": str(exc)}))
        else:
            print(f"Input error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{'MATCH' if report['match'] else 'MISMATCH'} (exact version strings)")
        print(f"Expected: {report['expected']}")
        for row in report["files"]:
            print(f"Input {row['input']} ({row['format']}): {row['version']} — {'match' if row['matches'] else 'different'}")
    return 0 if report["match"] else 1
