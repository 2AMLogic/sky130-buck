"""The layout/ toolchain pin: validation, drift detection and exit codes.

``layout/toolchain_pin.py`` is the one check every layout/ runner imports
before it does anything. These tests pin its behaviour with a stand-in
``klt`` and with the committed ``layout/toolchain.json``, so they need no
``klt`` and no PDK: what a conforming install looks like, that a missing
subcommand, a malformed pin and a drifted build are different, named
failures with their own exit codes, and that the starter's comment is only
ever appended to.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LAYOUT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAYOUT_DIR))

import toolchain_pin

PIN_FILE = LAYOUT_DIR / "toolchain.json"
PIN = json.loads(PIN_FILE.read_text(encoding="utf-8"))
COMMIT = PIN["klt_last_verified_commit"]
INSTALL = PIN["klt_install"]
REQUIRED = tuple(PIN["klt_required_commands"])
VERSION = "0.10.10"
OTHER_COMMIT = "0" * 40
PLACEHOLDER = "7e828bd942921e45841a7eec6bd02011212700d8"
STARTER_COMMENT_SHA256 = "7597f86496c26c34cf48d6656ea5c1351be9df35074f81c0dc0008b9418bca78"
STARTER_ENTRIES = 50
OTHER_COMMANDS = ("layers", "stats", "functional-verification", "version")

FAKE_KLT = """\
import json
import sys

args = sys.argv[1:]
if args == ["--help"]:
    print("usage: klt [-h] [--version] <command> ...")
    print()
    print("Tools for AI agents to work with IC layout.")
    print()
    print("positional arguments:")
    print("  <command>")
    for name, summary in {commands!r}:
        if 4 + len(name) + 2 > 24:
            print("    " + name)
            print(" " * 24 + summary)
        else:
            print("    " + name + "  " + summary)
    print()
    print("options:")
    print("  -h, --help            show this help message and exit")
elif args[:1] == ["version"] and args[1:] == ["--format", "json"]:
    print(json.dumps({identity!r}))
else:
    sys.exit(2)
"""


def state(**overrides) -> toolchain_pin.PinState:
    """An observation of a build that satisfies the committed pin."""
    fields = dict(
        version=VERSION,
        git_commit=COMMIT,
        dirty=False,
        is_release=True,
        git_tag=f"v{VERSION}",
        klayout_version="0.30.14",
        commands=REQUIRED + OTHER_COMMANDS,
    )
    return toolchain_pin.PinState(**{**fields, **overrides})


class FakeKlt(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def fake_klt(self, **overrides) -> str:
        """A ``--klt`` prefix: a stand-in answering like the pinned build."""
        options = dict(
            version=VERSION,
            commit=COMMIT,
            dirty=False,
            release=True,
            tag=f"v{VERSION}",
            klayout="0.30.14",
            commands=REQUIRED + OTHER_COMMANDS,
        )
        options.update(overrides)
        identity = {
            "schema_version": 1,
            "version": options["version"],
            "git_commit": options["commit"],
            "git_tag": options["tag"],
            "dirty": options["dirty"],
            "is_release": options["release"],
            "klayout_version": options["klayout"],
            "klayout_version_expected": "0.30.14",
        }
        commands = [(name, f"summary of {name}") for name in options["commands"]]
        script = self.folder / "fake_klt.py"
        script.write_text(FAKE_KLT.format(commands=commands, identity=identity))
        return f"{shlex.quote(sys.executable)} {shlex.quote(str(script))}"

    def cli(self, *args: str) -> tuple[int, str, str]:
        """Run the CLI in-process; returns ``(exit code, stdout, stderr)``."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = toolchain_pin.main(list(args))
        return code, out.getvalue(), err.getvalue()


class TestCommittedPin(unittest.TestCase):
    def test_is_well_formed_and_names_the_build_that_ran(self):
        pins = toolchain_pin.load_pins()
        self.assertEqual(tuple(pins), tuple(toolchain_pin.PIN_KEYS))
        self.assertEqual(pins["klt_required_commands"][:3], ["drc", "extract", "lvs"])
        self.assertIn("gen-compose", pins["klt_required_commands"])
        self.assertRegex(pins["klt_last_verified_commit"], r"^[0-9a-f]{40}$")
        self.assertNotEqual(pins["klt_last_verified_commit"], PLACEHOLDER)
        self.assertEqual(pins["klt_install"], f"klayout-tools=={VERSION}")
        self.assertEqual(toolchain_pin.floor_version(pins["klayout_package_min"]), "0.30")
        self.assertEqual(pins, {k: v for k, v in PIN.items() if not k.startswith("_")})

    def test_starter_comment_is_untouched_and_the_pin_paragraph_is_appended(self):
        comment = PIN["_comment"]
        starter = json.dumps(comment[:STARTER_ENTRIES]).encode()
        self.assertEqual(hashlib.sha256(starter).hexdigest(), STARTER_COMMENT_SHA256)
        appended = comment[STARTER_ENTRIES:]
        self.assertEqual(appended[0], "")
        self.assertTrue(appended[1].startswith("#14 (2026-12-25):"), appended[1])
        index = comment.index("  klayout_package_min    floor for the pip `klayout` package version")
        self.assertLess(index, STARTER_ENTRIES)

    def test_pin_paragraph_names_the_issue_the_build_and_what_changed(self):
        appended = "\n".join(PIN["_comment"][STARTER_ENTRIES:])
        for needle in (
            COMMIT,
            INSTALL,
            "compare_mos_flavour",
            "klayout_package_min",
            "pyproject.toml",
            "sky130_fd_pr__nfet_g5v0d10v5",
            "sky130_fd_pr__pfet_g5v0d10v5",
            "exits 1",
            "exits 3",
            "exits 2",
        ):
            self.assertIn(needle, appended)


class TestHelpParsing(unittest.TestCase):
    def test_reads_padded_rows_and_wrapped_long_names(self):
        text = (
            "usage: klt [-h] [--version] <command> ...\n\n"
            "positional arguments:\n  <command>\n"
            "    drc                 run a headless DRC deck\n"
            "    extract   extract a netlist\n"
            "    functional-verification\n"
            "                        run a cocotb regression\n"
            "    lvs      \n"
            "options:\n  -h, --help  show this help\n"
        )
        self.assertEqual(
            toolchain_pin.commands_in_help(text), ["drc", "extract", "functional-verification", "lvs"]
        )

    def test_nothing_else_counts_as_a_command(self):
        self.assertEqual(toolchain_pin.commands_in_help("usage: klt\n"), [])
        self.assertEqual(toolchain_pin.commands_in_help(""), [])


class TestCheck(unittest.TestCase):
    def test_conforming_install_has_no_missing_commands_and_no_drift(self):
        missing, drifts = toolchain_pin.check(state(), toolchain_pin.load_pins())
        self.assertEqual((missing, drifts), ([], []))
        self.assertIs(toolchain_pin.report(toolchain_pin.load_pins(), state())["conforms"], True)

    def test_release_label_is_reported_not_required(self):
        for tag, release in (("v0.10.8", True), (None, False)):
            post_tag = state(git_tag=tag, is_release=release, version="0.10.11.dev3+g" + COMMIT[:8])
            self.assertEqual(toolchain_pin.check(post_tag, toolchain_pin.load_pins()), ([], []))

    def test_missing_subcommand_is_a_tooling_error_not_drift(self):
        present = ("drc", "pdk")
        missing, drifts = toolchain_pin.check(state(commands=present), toolchain_pin.load_pins())
        self.assertEqual(missing, [c for c in REQUIRED if c not in present])
        self.assertEqual(drifts, [])

    def test_another_commit_is_drift(self):
        missing, drifts = toolchain_pin.check(state(git_commit=OTHER_COMMIT), toolchain_pin.load_pins())
        (drift,) = drifts
        self.assertEqual(missing, [])
        self.assertEqual((drift.tool, drift.pinned, drift.found), ("klt", COMMIT, OTHER_COMMIT))
        self.assertIn("does not report the commit", drift.detail)

    def test_dirty_checkout_is_drift_even_at_the_pinned_commit(self):
        (drift,) = toolchain_pin.check(state(dirty=True), toolchain_pin.load_pins())[1]
        self.assertEqual(drift.found, COMMIT)
        self.assertIn("dirty", drift.detail)

    def test_klayout_below_floor_or_unreadable_is_drift(self):
        for found in ("0.29.9", "0.30.0.dev1", ""):
            (drift,) = toolchain_pin.check(state(klayout_version=found), toolchain_pin.load_pins())[1]
            self.assertEqual((drift.tool, drift.pinned, drift.found), ("klayout", ">= 0.30", found or "unknown"))
        self.assertEqual(
            toolchain_pin.check(state(klayout_version="0.31.0"), toolchain_pin.load_pins()), ([], [])
        )

    def test_every_drift_at_once(self):
        drifts = toolchain_pin.check(
            state(git_commit=OTHER_COMMIT, dirty=True, klayout_version="0.29"), toolchain_pin.load_pins()
        )[1]
        self.assertEqual(len(drifts), 2)
        self.assertEqual({d.tool for d in drifts}, {"klt", "klayout"})


class TestMalformedPins(unittest.TestCase):
    def test_each_is_refused_by_name(self):
        good = toolchain_pin.load_pins()
        bad = [
            {"klt_verison": "0.10.8"},
            {"klt_install": "git+https://github.com/2AMLogic/klayout-tools@main"},
            {"klt_install": "git+https://github.com/2AMLogic/klayout-tools@v0.10.10"},
            {"klt_install": "git+https://github.com/2AMLogic/klayout-tools@fb14bda6"},
            {"klt_install": "klayout-tools"},
            {"klt_install": "klayout-tools>=0.10.10"},
            {"klt_install": "klayout-tools==0.10.10.dev1"},
            {"klt_install": 42},
            {"klt_last_verified_commit": "fb14bda6"},
            {"klt_required_commands": []},
            {"klt_required_commands": ["drc", "drc"]},
            {"klt_required_commands": ["drc", "LVS"]},
            {"klt_required_commands": ["drc", ""]},
            {"klt_required_commands": "drc"},
            {"klayout_package_min": "klayout==0.30"},
            {"klayout_package_min": "klayout<0.30"},
            {"klayout_package_min": "klayout>0.30"},
            {"klayout_package_min": "numpy>=1.0"},
            {"klayout_package_min": ""},
            {"klayout_package_min": 0.30},
        ]
        for overrides in bad:
            with self.subTest(overrides=overrides), self.assertRaises(toolchain_pin.PinsError) as caught:
                toolchain_pin.validate_pins({**good, **overrides}, "pins")
            self.assertTrue(str(caught.exception).startswith("pins: "), str(caught.exception))

    def test_a_vcs_install_must_name_the_verified_commit(self):
        good = toolchain_pin.load_pins()
        url = "git+https://github.com/2AMLogic/klayout-tools@"
        self.assertEqual(
            toolchain_pin.validate_pins({**good, "klt_install": url + COMMIT})["klt_install"], url + COMMIT
        )
        with self.assertRaisesRegex(toolchain_pin.PinsError, "update both together"):
            toolchain_pin.validate_pins({**good, "klt_install": url + OTHER_COMMIT}, "pins")

    def test_non_object_and_comment_only(self):
        for bad in ([], "pin", 7):
            with self.subTest(bad=bad), self.assertRaisesRegex(toolchain_pin.PinsError, "must contain a JSON object"):
                toolchain_pin.validate_pins(bad)
        self.assertEqual(toolchain_pin.validate_pins({"_comment": ["only commentary"]}), {})

    def test_floor_spellings(self):
        for spec, floor in (
            ("klayout>=0.30", "0.30"),
            (">=0.30", "0.30"),
            ("0.30", "0.30"),
            (" klayout >= 0.30.14 ", "0.30.14"),
        ):
            self.assertEqual(toolchain_pin.floor_version(spec, "x"), floor)

    def test_duplicate_key_is_as_fatal_as_a_syntax_error(self):
        once = json.dumps(PIN)
        twice = once[:-1] + ', "klt_last_verified_commit": "%s"}' % COMMIT
        self.assertEqual(toolchain_pin.parse_pins(once, "pin"), toolchain_pin.load_pins())
        for bad, needle in ((twice, "duplicate JSON object key"), ("{not json", "not valid JSON")):
            with self.subTest(needle=needle), self.assertRaisesRegex(toolchain_pin.PinsError, needle):
                toolchain_pin.parse_pins(bad, "pin")

    def test_unreadable_pin_file(self):
        with self.assertRaisesRegex(toolchain_pin.PinsError, "cannot be read"):
            toolchain_pin.load_pin_file(Path(__file__).parent / "no-such-pin.json")


class TestExitCodes(FakeKlt):
    def test_matching_build_exits_0(self):
        code, out, err = self.cli("--klt", self.fake_klt())
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"pinned: klt {VERSION} at {COMMIT}", out)
        self.assertIn("clean checkout; a release tagged v0.10.10", out)
        self.assertIn(f"klayout 0.30.14 satisfies {PIN['klayout_package_min']}", out)

    def test_different_build_exits_3(self):
        code, out, err = self.cli("--klt", self.fake_klt(commit=OTHER_COMMIT, version="0.10.12.dev16+g0"))
        self.assertEqual((code, out), (3, ""))
        self.assertIn("layout toolchain drift", err)
        self.assertIn(f"pinned {COMMIT}, found {OTHER_COMMIT}", err)
        self.assertIn(f'uv tool install "{INSTALL}"', err)

    def test_dirty_checkout_and_old_klayout_exit_3(self):
        for overrides in ({"dirty": True}, {"klayout": "0.29.9"}):
            with self.subTest(overrides=overrides):
                code, _, err = self.cli("--klt", self.fake_klt(**overrides))
                self.assertEqual(code, 3)
                self.assertIn("layout toolchain drift", err)

    def test_missing_subcommand_exits_1(self):
        code, out, err = self.cli("--klt", self.fake_klt(commands=("drc", "pdk")))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("layout toolchain error", err)
        for command in REQUIRED:
            marker = f"  - {command} (absent)"
            self.assertEqual(marker in err, command not in ("drc", "pdk"))
        self.assertIn(f'uv tool install "{INSTALL}"', err)

    def test_malformed_pin_exits_2(self):
        bad = self.folder / "toolchain.json"
        for text, needle in (
            ('{"klt_install": "klayout-tools@main"}', "klt_install"),
            ("{not json", "not valid JSON"),
            (json.dumps(PIN)[:-1] + ', "klt_last_verified_commit": "%s"}' % COMMIT,
             "duplicate JSON object key"),
        ):
            with self.subTest(needle=needle):
                bad.write_text(text)
                code, out, err = self.cli("--klt", self.fake_klt(), "--pin", str(bad))
                self.assertEqual((code, out), (2, ""))
                self.assertIn(needle, err)

    def test_klt_that_cannot_run_exits_1(self):
        missing = self.folder / "no-such-klt"
        code, out, err = self.cli("--klt", f"{shlex.quote(sys.executable)} {shlex.quote(str(missing))}")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("--help` exited 2", err)

    def test_pin_that_pins_nothing_exits_3(self):
        empty = self.folder / "empty.json"
        empty.write_text('{"_comment": ["nothing is pinned"]}')
        code, _, err = self.cli("--klt", self.fake_klt(), "--pin", str(empty))
        self.assertEqual(code, 3)
        self.assertIn("pins nothing", err)

    def test_json_report_names_each_drift(self):
        code, out, _ = self.cli("--klt", self.fake_klt(commit=OTHER_COMMIT, klayout="0.29.9"), "--json")
        report = json.loads(out)
        self.assertEqual(code, 3)
        self.assertEqual(report["pins"], {k: v for k, v in PIN.items() if not k.startswith("_")})
        self.assertEqual([d["tool"] for d in report["drift"]], ["klt", "klayout"])
        self.assertIs(report["conforms"], False)

    def test_require_pinned_raises_each_error(self):
        klt = tuple(shlex.split(self.fake_klt()))
        pins, observed = toolchain_pin.require_pinned(klt)
        self.assertEqual(pins["klt_last_verified_commit"], COMMIT)
        self.assertEqual(observed.commands[: len(REQUIRED)], REQUIRED)
        drifted = tuple(shlex.split(self.fake_klt(commit=OTHER_COMMIT)))
        with self.assertRaises(toolchain_pin.ToolchainDrift):
            toolchain_pin.require_pinned(drifted)
        bare = self.folder / "bare"
        bare.mkdir()
        (bare / "toolchain.json").write_text('{"_comment": ["nothing is pinned"]}')
        with self.assertRaises(toolchain_pin.ToolchainDrift):
            toolchain_pin.require_pinned(klt, layout_dir=bare)
        with self.assertRaises(toolchain_pin.PinsError):
            toolchain_pin.require_pinned(klt, layout_dir=self.folder)
        lacking = tuple(shlex.split(self.fake_klt(commands=("drc",))))
        with self.assertRaisesRegex(toolchain_pin.ToolchainMissing, "lvs \\(absent\\)"):
            toolchain_pin.require_pinned(lacking)

    def test_script_entry_point(self):
        code, out, err = self.cli("--klt", self.fake_klt())
        script = subprocess.run(
            [sys.executable, str(LAYOUT_DIR / "toolchain_pin.py"), "--klt", self.fake_klt()],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual((script.returncode, script.stdout, script.stderr), (code, out, err))


if __name__ == "__main__":
    unittest.main()
