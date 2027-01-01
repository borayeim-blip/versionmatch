# VersionMatch

**Keep release version metadata consistent.** VersionMatch reads explicitly selected local package metadata files and compares their static versions. It never executes project scripts, imports project modules, installs their dependencies, runs a build backend, scans directories, modifies files or contacts a network.

## Install

After this repository is published:

```bash
python -m pip install git+https://github.com/borayeim-blip/versionmatch.git
versionmatch --version
```

From a local checkout: `python -m pip install .`. Python 3.10+ is supported. Python 3.11+ uses standard-library `tomllib`, while Python 3.10 installs the small `tomli` TOML parser dependency.

## Examples

```bash
versionmatch package.json pyproject.toml VERSION
versionmatch frontend/package.json backend/pyproject.toml --expect 1.2.3 --json
versionmatch package.json --plain VERSION.release
versionmatch VERSION --expect 1.2.3
```

Supported filenames are case-sensitive:

- **package.json**: strict JSON root `version` string; duplicate keys and nonstandard constants fail.
- **pyproject.toml**: parsed using a real TOML parser; requires static `[project].version`. Dynamic versions, Poetry-only metadata, setuptools attribute versions, and other nonstandard locations are not evaluated.
- **VERSION / VERSION.txt**: one plain version token (surrounding whitespace allowed). Explicitly pick any other plain filename using repeatable `--plain FILE`.

The comparison is exact and case-sensitive. For example, `1.2`, `1.2.0`, `v1.2.0` and `1.2.0+build` are different. This is a consistency check, not SemVer or PEP 440 validation, sorting or dependency resolution. Version tokens are bounded ASCII (letters, digits, dot, exclamation, plus, underscore, hyphen), start with a letter/digit, contain a digit and have at most 128 characters.

## Limits and reporting

Select 2–20 files, or 1–20 with `--expect`; at most 1 MiB per file, UTF-8 (optional BOM). Only version values, format and input positions are printed, not full file paths, arbitrary metadata or raw file content. Positional files come first, followed by explicit plain files. If no expected version is supplied, the first selected input becomes the comparison baseline. Malformed, missing, dynamic or oversized metadata fails safely.

| Exit code | Meaning |
| --- | --- |
| 0 | All versions match exactly |
| 1 | At least one version differs |
| 2 | Invalid arguments, missing/unsupported or malformed metadata |

Use `--json` for structured reports and parsed-input errors. The argument parser's own errors use usual stderr diagnostics.

## Development

```bash
python -m pip install .
python -m unittest discover -s tests -v
```

Six GitHub Actions matrix jobs are configured for Ubuntu, Windows and macOS, Python 3.10 and 3.13.

MIT — YEIM BORA.
