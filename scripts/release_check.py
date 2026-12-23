"""Check that a release tag, the package version and the changelog agree."""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def section(changelog: str, name: str) -> str | None:
    """Return the text under one version heading, or None when there is no such heading."""
    parts = re.split(r"^## \[(.+?)\].*$", changelog, flags=re.MULTILINE)
    text = dict(zip(parts[1::2], parts[2::2], strict=True)).get(name)
    return None if text is None else text.strip()


def problems(tag: str, root: Path = ROOT) -> list[str]:
    version = tag.removeprefix("v")
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    module = (root / "src/reelskit/__init__.py").read_text(encoding="utf-8")
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    found: list[str] = []
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        found.append(f"the tag {tag} does not look like v1.2.3")
    if project != version:
        found.append(f"pyproject.toml has version {project}, the tag needs {version}")
    if f'__version__ = "{version}"' not in module:
        found.append(f"src/reelskit/__init__.py does not have version {version}")
    if not section(changelog, version):
        found.append(f"CHANGELOG.md has no changes under [{version}]")
    if section(changelog, "Unreleased"):
        found.append(f"CHANGELOG.md still has changes under [Unreleased], move them to [{version}]")
    return found


def notes(tag: str, root: Path = ROOT) -> str:
    changes = section((root / "CHANGELOG.md").read_text(encoding="utf-8"), tag.removeprefix("v"))
    return f"## What's Changed\n\n{changes}\n\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag", help="for example v1.2.3")
    parser.add_argument("--notes", type=Path, help="Markdown file for the release notes")
    arguments = parser.parse_args()
    found = problems(arguments.tag)
    for problem in found:
        print(f"::error title=Release::{problem}")
    if found:
        return 1
    if arguments.notes:
        arguments.notes.write_text(notes(arguments.tag), encoding="utf-8")
    print(f"{arguments.tag} is ready to release")
    return 0


if __name__ == "__main__":
    sys.exit(main())
