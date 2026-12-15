#!/usr/bin/env python3
"""Repo-hygiene checks that CI runs on every change (T1 item 10, repo hygiene).

Each check returns one ``"<repo-relative path>: <problem>"`` string per
failure and needs nothing beyond git and the standard library:

- ``python-syntax``: every tracked ``*.py`` compiles.
- ``json-syntax``: ``layout/toolchain.json``, ``signoff/block-manifest.json``
  and every ``signoff/*.json`` / ``flow/*.json`` parses.
- ``fill-markers``: no tracked file still carries an unfilled scaffold
  ``FILL:`` placeholder.
- ``readme-fence``: ``README.md`` carries the fixed-location status fence, in
  order, with ``Design stage`` set to exactly one rung of the five-rung
  ladder and ``Area (measured, post-layout)`` a number with units or the
  literal ``not yet measured``.

Only tracked files are examined (``git ls-files``); the vendored tool
directories in ``VENDORED_DIRS`` are rewritten by their own resyncs and are
left to the tools that own them.

Usage:
    python3 signoff/repo_hygiene.py [--root DIR]

Exit status is 0 when every check passes, 1 when any check fails and 2 when
the repository cannot be listed at all.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

VENDORED_DIRS = frozenset({".loom", ".claude", ".codex", ".agents"})
REQUIRED_JSON_FILES = ("layout/toolchain.json", "signoff/block-manifest.json")
JSON_GLOBS = ("signoff/*.json", "flow/*.json")
README = "README.md"

AREA_KEY = "Area (measured, post-layout):"
STAGE_KEY = "Design stage:"
DESIGN_STAGE_RUNGS = (
    "spec",
    "schematic-sim",
    "layout-DRC-LVS-clean",
    "extracted-verified",
    "silicon",
)
AREA_UNMEASURED = "not yet measured"

_AREA_MEASURED = re.compile(r"\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\s*(?:mm|[µμu]m)[²2]")
_SCAFFOLD_PLACEHOLDER = re.compile(rb"<!--[ \t]*FILL:")
_MARKDOWN_FENCE = "```"


def tracked_files(root: Path) -> list[str]:
    """Repo-relative paths of every tracked file outside ``VENDORED_DIRS``, sorted."""
    proc = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=False
    )
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(f"git ls-files failed in {root}: {detail}")
    names = (os.fsdecode(raw) for raw in proc.stdout.split(b"\0") if raw)
    return sorted(name for name in names if name.split("/", 1)[0] not in VENDORED_DIRS)


def check_python_syntax(root: Path, files: Iterable[str]) -> list[str]:
    """Every tracked ``*.py`` compiles under the running interpreter."""
    errors: list[str] = []
    for name in files:
        if not name.endswith(".py"):
            continue
        try:
            compile((root / name).read_bytes(), name, "exec")
        except (OSError, SyntaxError, ValueError) as err:
            errors.append(f"{name}: {err}")
    return errors


def json_targets(files: Iterable[str]) -> list[str]:
    """The tracked JSON files in scope: the required ones plus every glob hit."""
    tracked = set(files)
    targets = set(REQUIRED_JSON_FILES) & tracked
    for pattern in JSON_GLOBS:
        targets.update(fnmatch.filter(tracked, pattern))
    return sorted(targets)


def _reject_constant(token: str) -> None:
    raise ValueError(f"non-standard JSON constant {token}")


def check_json_syntax(root: Path, files: Iterable[str]) -> list[str]:
    """Every in-scope JSON file parses, and each required one is still tracked."""
    tracked = set(files)
    errors = [
        f"{name}: required JSON file is not tracked"
        for name in REQUIRED_JSON_FILES
        if name not in tracked
    ]
    for name in json_targets(tracked):
        try:
            with open(root / name, encoding="utf-8") as stream:
                json.load(stream, parse_constant=_reject_constant)
        except (OSError, ValueError, RecursionError) as err:
            errors.append(f"{name}: {err}")
    return errors


def check_fill_markers(root: Path, files: Iterable[str]) -> list[str]:
    """No tracked file still carries an unfilled scaffold placeholder."""
    errors: list[str] = []
    for name in files:
        try:
            data = (root / name).read_bytes()
        except OSError as err:
            errors.append(f"{name}: {err}")
            continue
        match = _SCAFFOLD_PLACEHOLDER.search(data)
        if match:
            line = data.count(b"\n", 0, match.start()) + 1
            found = match.group().decode("ascii")
            errors.append(
                f"{name}: line {line}: unfilled scaffold placeholder {found!r}"
            )
    return errors


def _fenced_blocks(text: str) -> list[list[str]]:
    blocks: list[list[str]] = []
    open_block: list[str] | None = None
    in_comment = False
    for line in text.splitlines():
        if in_comment:
            in_comment = "-->" not in line
            continue
        if open_block is None and line.lstrip().startswith("<!--"):
            in_comment = "-->" not in line
            continue
        if line.lstrip().startswith(_MARKDOWN_FENCE):
            if open_block is None:
                open_block = []
                blocks.append(open_block)
            else:
                open_block = None
        elif open_block is not None:
            open_block.append(line)
    return blocks


def readme_fence_errors(text: str) -> list[str]:
    """Problems in ``README.md``'s status fence, in the order they are found."""
    blocks = [
        block
        for block in _fenced_blocks(text)
        if any(line.startswith(STAGE_KEY) for line in block)
    ]
    if len(blocks) != 1:
        return [
            f"{README}: expected exactly one fenced status block with a "
            f"{STAGE_KEY} line, found {len(blocks)}"
        ]
    lines = blocks[0]
    area_lines = [i for i, line in enumerate(lines) if line.startswith(AREA_KEY)]
    stage_lines = [i for i, line in enumerate(lines) if line.startswith(STAGE_KEY)]
    if len(area_lines) != 1:
        return [
            f"{README}: expected exactly one {AREA_KEY} line in the status fence, "
            f"found {len(area_lines)}"
        ]
    if len(stage_lines) != 1:
        return [
            f"{README}: expected exactly one {STAGE_KEY} line in the status fence, "
            f"found {len(stage_lines)}"
        ]
    area_i, stage_i = area_lines[0], stage_lines[0]
    if stage_i != area_i + 1:
        return [
            f"{README}: {AREA_KEY} must be immediately followed by {STAGE_KEY} "
            "in the status fence"
        ]
    area = lines[area_i][len(AREA_KEY) :].strip()
    stage = lines[stage_i][len(STAGE_KEY) :].strip()
    errors: list[str] = []
    if stage not in DESIGN_STAGE_RUNGS:
        ladder = " | ".join(DESIGN_STAGE_RUNGS)
        errors.append(
            f"{README}: {STAGE_KEY} value {stage!r} is not one of the five rungs: {ladder}"
        )
    if area != AREA_UNMEASURED and not _AREA_MEASURED.fullmatch(area):
        errors.append(
            f"{README}: {AREA_KEY} value {area!r} is neither {AREA_UNMEASURED!r} "
            "nor a number with units (e.g. 1.059 mm²)"
        )
    return errors


def check_readme_fence(root: Path, files: Iterable[str]) -> list[str]:
    """``README.md`` is tracked and its status fence is well formed."""
    if README not in files:
        return [f"{README}: not tracked"]
    try:
        text = (root / README).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as err:
        return [f"{README}: {err}"]
    return readme_fence_errors(text)


Check = Callable[[Path, list[str]], list[str]]

CHECKS: tuple[tuple[str, Check], ...] = (
    ("python-syntax", check_python_syntax),
    ("json-syntax", check_json_syntax),
    ("fill-markers", check_fill_markers),
    ("readme-fence", check_readme_fence),
)


def run_all(root: Path) -> list[tuple[str, list[str]]]:
    """Run every check against ``root``; each entry is ``(check name, failures)``."""
    files = tracked_files(root)
    return [(name, check(root, files)) for name, check in CHECKS]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Repo-hygiene checks (T1 item 10).")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="repository root (default: the repository this file lives in)",
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        results = run_all(root)
    except RuntimeError as err:
        print(f"repo-hygiene: {err}", file=sys.stderr)
        return 2
    failed = False
    for name, errors in results:
        if errors:
            failed = True
            for problem in errors:
                print(f"FAIL {name}: {problem}", file=sys.stderr)
        else:
            print(f"ok   {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
