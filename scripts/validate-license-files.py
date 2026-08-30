#!/usr/bin/env python3
"""Fail closed when LICENSES contains HTML, challenge pages, or invalid text."""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path


HTML_OR_CHALLENGE_PATTERNS = (
    re.compile(r"<!doctype\s+html", re.I),
    re.compile(r"<html\b", re.I),
    re.compile(r"<head\b", re.I),
    re.compile(r"<body\b", re.I),
    re.compile(r"<script\b", re.I),
    re.compile(r"\banubis\b", re.I),
    re.compile(r"making sure you(?:&#39;|')?re not a bot", re.I),
    re.compile(r"checking your browser before accessing", re.I),
    re.compile(r"enable javascript and cookies", re.I),
    re.compile(r"\bcaptcha\b", re.I),
    re.compile(r"cf-chl-", re.I),
)
LICENSE_MARKERS = (
    "copyright",
    "license",
    "permission",
    "public domain",
)


def validate(directory: Path) -> list[str]:
    failures: list[str] = []
    files = sorted(path for path in directory.rglob("*") if path.is_file())
    if not files:
        return [f"{directory}: no license files found"]

    for path in files:
        relative_path = path.relative_to(directory)
        if path.is_symlink():
            failures.append(f"{relative_path}: symbolic links are not allowed")
            continue

        data = path.read_bytes()
        if len(data) < 100:
            failures.append(f"{relative_path}: unexpectedly short ({len(data)} bytes)")
            continue
        if b"\0" in data:
            failures.append(f"{relative_path}: contains NUL bytes")
            continue

        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as error:
            failures.append(f"{relative_path}: not valid UTF-8 ({error})")
            continue

        if text.lstrip().startswith("<"):
            failures.append(f"{relative_path}: starts with markup")
            continue

        matched_pattern = next(
            (pattern.pattern for pattern in HTML_OR_CHALLENGE_PATTERNS if pattern.search(text)),
            None,
        )
        if matched_pattern:
            failures.append(
                f"{relative_path}: matched HTML/challenge pattern {matched_pattern!r}"
            )
            continue

        lowered_text = text.lower()
        if not any(marker in lowered_text for marker in LICENSE_MARKERS):
            failures.append(f"{relative_path}: no recognizable license marker")
            continue

        digest = hashlib.sha256(data).hexdigest()
        print(f"{digest}  {relative_path}")

    return failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", nargs="?", type=Path, default=Path("LICENSES"))
    args = parser.parse_args()

    directory = args.directory.resolve()
    if not directory.is_dir():
        print(f"license directory does not exist: {directory}", file=sys.stderr)
        return 1

    failures = validate(directory)
    if failures:
        for failure in failures:
            print(f"license validation failed: {failure}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
