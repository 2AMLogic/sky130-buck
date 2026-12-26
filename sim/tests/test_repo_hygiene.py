"""Tests for signoff/repo_hygiene.py, the repo-hygiene checks CI runs.

Each case builds a throwaway Git repository, plants one defect and asserts
the check names it; a final case runs every check against this repository.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = REPO_ROOT / "signoff" / "repo_hygiene.py"

_SPEC = importlib.util.spec_from_file_location("repo_hygiene", MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
repo_hygiene = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(repo_hygiene)

CHECK_NAMES = [name for name, _ in repo_hygiene.CHECKS]
CLEAN = [(name, []) for name in CHECK_NAMES]

Check = Callable[[Path, list[str]], list[str]]


def html_comment(body: str) -> str:
    return f"<!-- {body} -->"


def readme(
    area: str = repo_hygiene.AREA_UNMEASURED,
    stage: str = "spec",
    fence: bool = True,
) -> str:
    block = f"{repo_hygiene.AREA_KEY} {area}\n{repo_hygiene.STAGE_KEY} {stage}\n"
    body = f"```\n{block}```\n" if fence else block
    return (
        "# block\n\n## Status\n\n" + body + "\nJust opened.\n\n" + reproduce_section()
    )


def reproduce_section(commands=repo_hygiene.REPRODUCE_COMMANDS) -> str:
    return repo_hygiene.REPRODUCE_HEADING + "\n\n" + "\n".join(commands) + "\n"


def package_json(**overrides: str) -> str:
    scripts = {name: "python3 run.py" for name in repo_hygiene.REQUIRED_SCRIPTS}
    scripts.update(overrides)
    return json.dumps({"scripts": scripts})


class TempRepoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git("init", "-q")
        self.track("README.md", readme())
        self.track("package.json", package_json())
        self.track("layout/toolchain.json", b'{"klt_required_commands": ["drc"]}')
        self.track(
            "signoff/block-manifest.json",
            b'{"block": "x", "kind": "analog", "evidence": {}}',
        )

    def git(self, *args: str) -> None:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        subprocess.run(
            ["git", "-C", str(self.root), *args],
            check=True,
            env=env,
            capture_output=True,
        )

    def track(self, rel: str, data: bytes | str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode() if isinstance(data, str) else data)
        self.git("add", rel)

    def untrack(self, rel: str) -> None:
        self.git("rm", "-q", "-f", rel)

    def errors(self, check: Check) -> list[str]:
        return check(self.root, repo_hygiene.tracked_files(self.root))

    def cli(self, *args: str) -> tuple[int, str]:
        proc = subprocess.run(
            [sys.executable, str(MODULE_PATH), *args], capture_output=True, text=True
        )
        return proc.returncode, proc.stdout + proc.stderr

    def test_clean_tree_passes_every_check(self):
        self.assertEqual(repo_hygiene.run_all(self.root), CLEAN)

    def test_tracked_files_are_repo_relative_and_sorted(self):
        self.track("sim/harness/cli.py", b"")
        self.track("a/zz.txt", b"")
        self.assertEqual(
            repo_hygiene.tracked_files(self.root)[:2], ["README.md", "a/zz.txt"]
        )
        self.assertIn("sim/harness/cli.py", repo_hygiene.tracked_files(self.root))

    def test_vendored_dirs_are_left_to_their_tools(self):
        for vendored in repo_hygiene.VENDORED_DIRS:
            self.track(f"{vendored}/resync.py", b"def (:\n")
            self.track(f"{vendored}/template.md", html_comment("FILL: by resync"))
        self.assertEqual(repo_hygiene.run_all(self.root), CLEAN)


class FillMarkerTest(TempRepoTest):
    def test_planted_marker_is_caught_with_its_line(self):
        self.track("docs/plan.md", "# plan\n\n" + html_comment("FILL: owner") + "\n")
        errors = self.errors(repo_hygiene.check_fill_markers)
        self.assertEqual(len(errors), 1)
        self.assertIn("docs/plan.md:", errors[0])
        self.assertIn("line 3", errors[0])
        self.assertIn("FILL:", errors[0])

    def test_marker_with_the_space_dropped_is_caught_too(self):
        self.track("docs/a.md", html_comment("FILL: a").replace(" ", "", 1) + "\n")
        errors = self.errors(repo_hygiene.check_fill_markers)
        self.assertEqual(len(errors), 1)
        self.assertIn("docs/a.md:", errors[0])

    def test_similar_text_that_is_not_a_marker_passes(self):
        self.track("scripts/x.sh", 'echo "${AFTER_FILL:-}"\n')
        self.track("docs/notes.md", "<!-- filled in from FILL: the plan -->\n")
        self.assertEqual(self.errors(repo_hygiene.check_fill_markers), [])

    def test_marker_inside_python_and_json_files_is_caught(self):
        self.track("sim/x.py", f"x = '{html_comment('FILL: tbd')}'\n")
        self.track("flow/x.json", f'{{"_comment": "{html_comment("FILL: tbd")}"}}')
        self.assertEqual(len(self.errors(repo_hygiene.check_fill_markers)), 2)


class ReadmeFenceTest(TempRepoTest):
    def test_invalid_stage_token_is_caught_naming_the_ladder(self):
        self.track("README.md", readme(stage="bronze"))
        errors = self.errors(repo_hygiene.check_readme_fence)
        self.assertEqual(len(errors), 1)
        self.assertIn("'bronze'", errors[0])
        for rung in repo_hygiene.DESIGN_STAGE_RUNGS:
            self.assertIn(rung, errors[0])

    def test_every_rung_is_accepted(self):
        for rung in repo_hygiene.DESIGN_STAGE_RUNGS:
            with self.subTest(rung):
                self.track("README.md", readme(stage=rung))
                self.assertEqual(self.errors(repo_hygiene.check_readme_fence), [])

    def test_stage_must_be_exactly_one_token(self):
        for stage in (
            "Spec",
            "spec schematic-sim",
            "spec -> silicon",
            "spec (draft)",
            "",
        ):
            with self.subTest(stage):
                self.track("README.md", readme(stage=stage))
                self.assertEqual(len(self.errors(repo_hygiene.check_readme_fence)), 1)

    def test_keys_outside_a_fence_are_not_a_status_block(self):
        self.track("README.md", readme(fence=False))
        errors = self.errors(repo_hygiene.check_readme_fence)
        self.assertEqual(len(errors), 1)
        self.assertIn("exactly one fenced status block", errors[0])

    def test_missing_fence_is_caught(self):
        self.track("README.md", "# block\n\nNothing here.\n")
        self.assertEqual(len(self.errors(repo_hygiene.check_readme_fence)), 1)

    def test_two_status_blocks_are_caught(self):
        self.track("README.md", readme() + "\n" + readme(stage="silicon"))
        errors = self.errors(repo_hygiene.check_readme_fence)
        self.assertIn("found 2", errors[0])

    def test_prose_mentioning_the_keys_is_not_a_second_block(self):
        self.track(
            "README.md",
            readme()
            + "\n"
            + html_comment(f"{repo_hygiene.STAGE_KEY} exactly one rung")
            + "\n",
        )
        self.assertEqual(self.errors(repo_hygiene.check_readme_fence), [])

    def test_wrong_order_is_caught(self):
        block = (
            f"{repo_hygiene.STAGE_KEY} spec\n{repo_hygiene.AREA_KEY} not yet measured\n"
        )
        self.track("README.md", "# block\n\n```\n" + block + "```\n")
        errors = self.errors(repo_hygiene.check_readme_fence)
        self.assertEqual(len(errors), 1)
        self.assertIn("immediately followed", errors[0])

    def test_fence_hidden_in_a_multiline_html_comment_is_not_counted(self):
        text = "# block\n\n<!--\n" + readme().split("## Status\n\n", 1)[1] + "-->\n"
        self.track("README.md", text)
        errors = self.errors(repo_hygiene.check_readme_fence)
        self.assertEqual(len(errors), 1)
        self.assertIn("found 0", errors[0])

    def test_missing_area_line_is_caught(self):
        self.track("README.md", f"# block\n\n```\n{repo_hygiene.STAGE_KEY} spec\n```\n")
        errors = self.errors(repo_hygiene.check_readme_fence)
        self.assertEqual(len(errors), 1)
        self.assertIn(repo_hygiene.AREA_KEY, errors[0])

    def test_renamed_key_is_caught(self):
        block = f"Area (post-layout): 1 mm²\n{repo_hygiene.STAGE_KEY} spec\n"
        self.track("README.md", "# block\n\n```\n" + block + "```\n")
        self.assertEqual(len(self.errors(repo_hygiene.check_readme_fence)), 1)

    def test_area_is_a_measurement_with_units_or_the_literal(self):
        for area in (
            "1.059 mm²",
            "0.084136mm2",
            "1.2e-1 mm²",
            "3.4 µm²",
            "3.4 μm2",
            "3.4 um²",
            "not yet measured",
        ):
            with self.subTest(area):
                self.track("README.md", readme(area=area))
                self.assertEqual(self.errors(repo_hygiene.check_readme_fence), [])

    def test_area_without_units_or_with_a_hedge_is_caught(self):
        for area in (
            "",
            "0.65",
            "TBD",
            "<= 0.65 mm²",
            "0.084 mm² (target)",
            "6.5e-1",
            "0.65 volts",
        ):
            with self.subTest(area):
                self.track("README.md", readme(area=area))
                errors = self.errors(repo_hygiene.check_readme_fence)
                self.assertEqual(len(errors), 1)
                self.assertIn(repr(area), errors[0])

    def test_untracked_readme_is_caught(self):
        self.untrack("README.md")
        self.assertEqual(
            self.errors(repo_hygiene.check_readme_fence), ["README.md: not tracked"]
        )


class ReadmeReproduceTest(TempRepoTest):
    def test_commented_out_reproduction_section_is_missing(self):
        section = reproduce_section()
        self.track("README.md", readme().replace(section, "<!--\n" + section + "-->\n"))
        errors = self.errors(repo_hygiene.check_readme_reproduce)
        self.assertEqual(errors, ["README.md: no '## Reproducing the results' section"])

    def test_command_in_html_comment_is_missing(self):
        command = "npm run check:ci"
        for hidden in (html_comment(command), "Old command: <!--\n" + command + "\n-->"):
            with self.subTest(hidden=hidden):
                self.track("README.md", readme().replace(command, hidden))
                errors = self.errors(repo_hygiene.check_readme_reproduce)
                self.assertEqual(len(errors), 1)
                self.assertIn(repr(command), errors[0])

    def test_heading_inside_a_code_example_does_not_start_a_section(self):
        example = "````markdown\n" + reproduce_section() + "````\n"
        self.track("README.md", "# block\n\n" + example)
        errors = self.errors(repo_hygiene.check_readme_reproduce)
        self.assertEqual(errors, ["README.md: no '## Reproducing the results' section"])

    def test_literal_comment_markers_do_not_hide_visible_commands(self):
        first, *rest = repo_hygiene.REPRODUCE_COMMANDS
        example = f"```sh\n## Shell comment\nprintf '<!--'\n{first}\n```"
        text = "An HTML comment starts with `<!--`.\n\n" + reproduce_section(
            [example, *rest]
        )
        self.track("README.md", text)
        self.assertEqual(self.errors(repo_hygiene.check_readme_reproduce), [])

    def test_missing_section_is_caught(self):
        self.track("README.md", "# block\n")
        errors = self.errors(repo_hygiene.check_readme_reproduce)
        self.assertEqual(len(errors), 1)
        self.assertIn("no '## Reproducing the results' section", errors[0])

    def test_each_missing_command_is_named(self):
        first, *rest = repo_hygiene.REPRODUCE_COMMANDS
        # A command given only outside the section does not count.
        text = "# block\n\n" + reproduce_section(rest) + "\n## Other\n\n" + first
        self.track("README.md", text)
        errors = self.errors(repo_hygiene.check_readme_reproduce)
        self.assertEqual(len(errors), 1)
        self.assertIn(repr(first), errors[0])

    def test_layout_result_needs_its_runner_in_the_section(self):
        command = "python3 layout/smoke/run_smoke.py"
        self.track("README.md", readme().replace(command, ""))
        errors = self.errors(repo_hygiene.check_readme_reproduce)
        self.assertEqual(len(errors), 1)
        self.assertIn(repr(command), errors[0])


class PackageScriptsTest(TempRepoTest):
    def test_real_test_script_propagates_layout_failure(self):
        self.track(
            "layout/tests/test_layout.py",
            "import unittest\n"
            "\n"
            "class LayoutTest(unittest.TestCase):\n"
            "    def test_layout(self):\n"
            "        self.fail('planted layout failure')\n",
        )
        package = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))
        result = subprocess.run(
            package["scripts"]["test"],
            shell=True,
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("AssertionError: planted layout failure", result.stderr)

    def test_stub_script_is_caught_and_named(self):
        stubs = (
            'echo "test not configured: wire this script (a; b)" && exit 1',
            'echo "todo; later" && exit 1',
            "exit 0",
            "true",
            "",
        )
        for stub in stubs:
            with self.subTest(stub):
                self.track("package.json", package_json(test=stub))
                self.assertEqual(
                    self.errors(repo_hygiene.check_package_scripts),
                    ["package.json: script 'test' is a stub"],
                )

    def test_real_command_that_also_echoes_passes(self):
        self.track("package.json", package_json(test="echo go && python3 run.py"))
        self.assertEqual(self.errors(repo_hygiene.check_package_scripts), [])

    def test_missing_script_is_caught(self):
        self.track("package.json", b'{"scripts": {}}')
        errors = self.errors(repo_hygiene.check_package_scripts)
        self.assertEqual(len(errors), len(repo_hygiene.REQUIRED_SCRIPTS))

    def test_absent_or_unparseable_package_json_is_caught(self):
        for data in (b"{", b"[]"):
            with self.subTest(data):
                self.track("package.json", data)
                self.assertEqual(
                    len(self.errors(repo_hygiene.check_package_scripts)), 1
                )
        self.untrack("package.json")
        self.assertEqual(
            self.errors(repo_hygiene.check_package_scripts),
            ["package.json: not tracked"],
        )


class JsonSyntaxTest(TempRepoTest):
    def test_invalid_json_is_caught_and_named(self):
        self.track("signoff/bad.json", b'{"a": ')
        self.track("layout/toolchain.json", b"{")
        self.track("flow/good.json", b"{}")
        errors = self.errors(repo_hygiene.check_json_syntax)
        self.assertEqual(len(errors), 2)
        self.assertIn("layout/toolchain.json: ", errors[0])
        self.assertIn("signoff/bad.json: ", errors[1])

    def test_nested_signoff_json_is_in_scope(self):
        self.track("signoff/evidence/bad.json", b"[1,")
        self.assertEqual(len(self.errors(repo_hygiene.check_json_syntax)), 1)

    def test_absent_flow_dir_is_not_an_error(self):
        self.assertEqual(self.errors(repo_hygiene.check_json_syntax), [])

    def test_required_file_that_is_gone_is_caught(self):
        self.untrack("layout/toolchain.json")
        self.untrack("signoff/block-manifest.json")
        errors = self.errors(repo_hygiene.check_json_syntax)
        self.assertEqual(len(errors), 2)
        self.assertIn("layout/toolchain.json: ", errors[0])
        self.assertIn("signoff/block-manifest.json: ", errors[1])

    def test_json_outside_the_declared_scope_is_not_read(self):
        self.track("docs/bad.json", b"{")
        self.track("package.json", b"{")
        self.assertEqual(self.errors(repo_hygiene.check_json_syntax), [])

    def test_vendored_json_is_not_read(self):
        self.track(".claude/bad.json", b"{")
        self.assertEqual(self.errors(repo_hygiene.check_json_syntax), [])

    def test_non_finite_constants_are_caught(self):
        for const in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(const):
                self.track("flow/result.json", f'{{"measurement": {const}}}'.encode())
                errors = self.errors(repo_hygiene.check_json_syntax)
                self.assertEqual(len(errors), 1)
                self.assertIn("flow/result.json: ", errors[0])

    def test_non_standard_json_is_caught(self):
        for data in (b"\xef\xbb\xbf{}", b"{} {}", b"", b'{"a": "\xff"}'):
            with self.subTest(data):
                self.track("signoff/x.json", data)
                self.assertEqual(len(self.errors(repo_hygiene.check_json_syntax)), 1)


class PythonSyntaxTest(TempRepoTest):
    def test_syntax_error_is_caught_and_named(self):
        self.track("sim/harness/bad.py", b"def (:\n")
        errors = self.errors(repo_hygiene.check_python_syntax)
        self.assertEqual(len(errors), 1)
        self.assertIn("sim/harness/bad.py: ", errors[0])

    def test_non_python_files_are_not_compiled(self):
        self.track("sim/bad.py.spice", b".model ( m nmos\n")
        self.assertEqual(self.errors(repo_hygiene.check_python_syntax), [])

    def test_coding_declaration_is_honoured(self):
        self.track("sim/latin.py", b"# -*- coding: latin-1 -*-\ns = '\xe9'\n")
        self.assertEqual(self.errors(repo_hygiene.check_python_syntax), [])


class CliTest(TempRepoTest):
    def test_clean_tree_exits_zero_and_reports_each_check(self):
        rc, out = self.cli("--root", str(self.root))
        self.assertEqual(rc, 0)
        for name in CHECK_NAMES:
            self.assertRegex(out, rf"(?m)^ok\s+{name}$")

    def test_every_failing_check_is_reported_once_and_exit_is_one(self):
        self.track("docs/plan.md", html_comment("FILL: owner"))
        self.track("signoff/bad.json", b"{")
        self.track("sim/bad.py", b"def (:\n")
        self.track("README.md", "# block\n\n" + reproduce_section(()))
        self.track("package.json", package_json(test="exit 1"))
        rc, out = self.cli("--root", str(self.root))
        self.assertEqual(rc, 1)
        failed = {
            line.split()[1].rstrip(":")
            for line in out.splitlines()
            if line.startswith("FAIL ")
        }
        self.assertEqual(failed, set(CHECK_NAMES))
        for name in CHECK_NAMES:
            self.assertIn(f"FAIL {name}: ", out)
        self.assertIn("docs/plan.md:", out)
        self.assertIn("signoff/bad.json:", out)
        self.assertIn("sim/bad.py:", out)
        self.assertIn("package.json: script 'test' is a stub", out)

    def test_directory_outside_any_repository_exits_two(self):
        with tempfile.TemporaryDirectory() as bare:
            rc, out = self.cli("--root", bare)
        self.assertEqual(rc, 2)
        self.assertIn("git ls-files failed", out)


class RealRepoTest(unittest.TestCase):
    def test_repository_passes_every_check(self):
        self.assertEqual(repo_hygiene.run_all(REPO_ROOT), CLEAN)


if __name__ == "__main__":
    unittest.main()
