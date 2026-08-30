#!/usr/bin/env python3
"""Copy installed Python package notices into a packaged sidecar directory."""

from __future__ import annotations

import argparse
import importlib.metadata
import platform
import re
import shutil
import sysconfig
from pathlib import Path


NOTICE_PATTERN = re.compile(r"^(?:licen[cs]e|copying|notice|third[-_ ]?party)", re.I)
SAFE_NAME_PATTERN = re.compile(r"[^A-Za-z0-9._+-]+")


def safe_name(value: str) -> str:
    return SAFE_NAME_PATTERN.sub("-", value).strip("-") or "unknown"


def safe_relative_path(value: importlib.metadata.PackagePath) -> Path:
    parts = [part for part in Path(str(value)).parts if part not in {".", ".."}]
    return Path(*parts)


def collect(destination: Path) -> int:
    destination = destination.resolve()
    if destination.name != "python" or destination.parent.name != "third-party-licenses":
        raise SystemExit(
            "destination must end with third-party-licenses/python to avoid deleting "
            "an unrelated directory"
        )

    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)

    manifest: list[str] = ["component\tversion\tsource\tpackaged_path"]
    copied_count = 0
    distribution_count = 0

    for distribution in sorted(
        importlib.metadata.distributions(),
        key=lambda item: (item.metadata.get("Name", "").lower(), item.version),
    ):
        component = distribution.metadata.get("Name", "unknown")
        component_directory = destination / safe_name(f"{component}-{distribution.version}")
        distribution_count += 1

        distribution_files = tuple(distribution.files or ())
        metadata_path = next(
            (
                package_path
                for package_path in distribution_files
                if package_path.name == "METADATA"
                and package_path.parent.name.endswith(".dist-info")
            ),
            None,
        )
        if metadata_path is not None:
            metadata_source = Path(distribution.locate_file(metadata_path)).resolve()
            metadata_target = component_directory / safe_relative_path(metadata_path)
            metadata_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(metadata_source, metadata_target)
            manifest.append(
                f"{component}\t{distribution.version}\t{metadata_path}\t"
                f"{metadata_target.relative_to(destination)}"
            )

        for package_path in distribution_files:
            package_parts = Path(str(package_path)).parts
            in_license_directory = any(
                part.lower() in {"license", "licenses"} for part in package_parts[:-1]
            )
            notice_filename = bool(NOTICE_PATTERN.search(package_parts[-1]))
            if not (in_license_directory or notice_filename):
                continue
            if "__pycache__" in package_parts or package_parts[-1].endswith((".pyc", ".pyo")):
                continue

            source = Path(distribution.locate_file(package_path)).resolve()
            if not source.is_file():
                continue

            relative_path = safe_relative_path(package_path)
            target = component_directory / relative_path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            manifest.append(
                f"{component}\t{distribution.version}\t{package_path}\t"
                f"{target.relative_to(destination)}"
            )
            copied_count += 1

    standard_library = Path(sysconfig.get_path("stdlib"))
    python_license = standard_library / "LICENSE.txt"
    if python_license.is_file():
        python_version = platform.python_version()
        target = destination / safe_name(f"Python-{python_version}") / "LICENSE.txt"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(python_license, target)
        manifest.append(
            f"Python\t{python_version}\tstdlib/LICENSE.txt\t"
            f"{target.relative_to(destination)}"
        )
        copied_count += 1

    (destination / "MANIFEST.tsv").write_text("\n".join(manifest) + "\n", encoding="utf-8")
    print(
        f"  Collected metadata for {distribution_count} Python distributions and "
        f"{copied_count} license/notice files"
    )
    return copied_count


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()

    copied_count = collect(args.destination)
    if copied_count == 0:
        raise SystemExit("no Python license or notice files were found")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
