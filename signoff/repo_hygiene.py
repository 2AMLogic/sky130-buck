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
- ``readme-reproduce``: ``README.md`` has its reproduction section and names
  each command in ``REPRODUCE_COMMANDS``. The item 10 attestation binds the
  README by presence only, so this check is what holds that content.
- ``package-scripts``: ``package.json`` defines every script in
  ``REQUIRED_SCRIPTS`` and no script is a stub.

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
import shlex
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

VENDORED_DIRS = frozenset({".loom", ".claude", ".codex", ".agents"})
REQUIRED_JSON_FILES = ("layout/toolchain.json", "signoff/block-manifest.json")
JSON_GLOBS = ("signoff/*.json", "flow/*.json")
README = "README.md"
REPRODUCE_HEADING = "## Reproducing the results"
REPRODUCE_COMMANDS = (
    "npm run check:ci",
    "klt signoff --manifest signoff/block-manifest.json",
    "python3 -m harness.cli smoke",
    "python3 layout/smoke/run_smoke.py",
)
PACKAGE_JSON = "package.json"
REQUIRED_SCRIPTS = ("check:ci", "check:all", "test", "lint")
_NOOP_COMMANDS = frozenset({"echo", "exit", "true", "false", ":"})
_COMMAND_SEPARATORS = frozenset({";", "&", "&&", "|", "||"})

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
_OPEN_FENCE = re.compile(r" {0,3}(?:(`{3,})[^`]*|(~{3,}).*)")
_SECTION_HEADING = re.compile(r" {0,3}#{1,2}(?:[ \t]+|$)")
_PROSE_MARKUP = re.compile(
    r"\\.|(?<!`)(?P<ticks>`+)(?!`).*?(?<!`)(?P=ticks)(?!`)"  # escape or code span
    r"|(?P<comment><!--.*?(?P<end>-->|$))"
)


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


def _readme_blocks(text: str) -> Iterator[tuple[str, list[str]]]:
    """Read the README's section headings, fenced code and prose, omitting HTML comments."""
    lines = iter(text.splitlines())
    in_comment = False

    def omit_comment(token: re.Match[str]) -> str:
        nonlocal in_comment
        if token["comment"] is None:
            return token[0]
        in_comment = not token["end"]
        return ""

    for line in lines:
        if not in_comment and (opening := _OPEN_FENCE.fullmatch(line)):
            fence = opening[1] or opening[2]
            closing = re.compile(rf" {{0,3}}{fence}{fence[0]}*[ \t]*")
            block = []
            for code_line in lines:
                if closing.fullmatch(code_line):
                    break
                block.append(code_line)
            yield "code", block
            continue

        is_heading = not in_comment and _SECTION_HEADING.match(line)
        if in_comment:
            _, closed, line = line.partition("-->")
            if not closed:
                continue
            in_comment = False
        visible = _PROSE_MARKUP.sub(omit_comment, line)
        yield ("heading" if is_heading else "text"), [visible]


def readme_fence_errors(text: str) -> list[str]:
    """Problems in ``README.md``'s status fence, in the order they are found."""
    blocks = [
        block
        for kind, block in _readme_blocks(text)
        if kind == "code" and any(line.startswith(STAGE_KEY) for line in block)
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


def check_readme_reproduce(root: Path, files: Iterable[str]) -> list[str]:
    """``README.md`` says how to reproduce what the repository produces."""
    if README not in files:
        return [f"{README}: not tracked"]
    try:
        text = (root / README).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as err:
        return [f"{README}: {err}"]
    found = False
    section = []
    for kind, lines in _readme_blocks(text):
        if kind == "heading":
            if found:
                break
            found = lines[0].strip() == REPRODUCE_HEADING
        elif found:
            section.extend(lines)
    if not found:
        return [f"{README}: no {REPRODUCE_HEADING!r} section"]
    commands = "\n".join(section)
    return [
        f"{README}: {REPRODUCE_HEADING!r} does not give the command {command!r}"
        for command in REPRODUCE_COMMANDS
        if command not in commands
    ]


def is_stub_script(command: str) -> bool:
    """Whether a script does no work: a placeholder, or only echo/exit/true."""
    if "not configured" in command:
        return True
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    starts_segment = True
    for token in lexer:
        if token in _COMMAND_SEPARATORS:
            starts_segment = True
            continue
        if starts_segment and token not in _NOOP_COMMANDS:
            return False
        starts_segment = False
    return True


def check_package_scripts(root: Path, files: Iterable[str]) -> list[str]:
    """``package.json`` wires every required script to a real command."""
    if PACKAGE_JSON not in files:
        return [f"{PACKAGE_JSON}: not tracked"]
    try:
        with open(root / PACKAGE_JSON, encoding="utf-8") as stream:
            data = json.load(stream)
        scripts = data.get("scripts") if isinstance(data, dict) else None
        if not isinstance(scripts, dict):
            return [f'{PACKAGE_JSON}: no "scripts" object']
        errors = [
            f"{PACKAGE_JSON}: required script {name!r} is missing"
            for name in REQUIRED_SCRIPTS
            if name not in scripts
        ]
        for name, command in scripts.items():
            if not isinstance(command, str) or is_stub_script(command):
                errors.append(f"{PACKAGE_JSON}: script {name!r} is a stub")
    except (OSError, ValueError, RecursionError) as err:
        return [f"{PACKAGE_JSON}: {err}"]
    return errors


Check = Callable[[Path, list[str]], list[str]]

CHECKS: tuple[tuple[str, Check], ...] = (
    ("python-syntax", check_python_syntax),
    ("json-syntax", check_json_syntax),
    ("fill-markers", check_fill_markers),
    ("readme-fence", check_readme_fence),
    ("readme-reproduce", check_readme_reproduce),
    ("package-scripts", check_package_scripts),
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
