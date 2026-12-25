"""The committed layout smoke record, read without ``klt``.

``layout/smoke/run_smoke.py`` writes an evidence bundle under
``layout/smoke/reports/<record-id>/``. These tests read that bundle as a
reviewer would -- no ``klt``, no PDK: every verdict the record claims is
re-derived from the raw report beside it by the runner's own gate, the input
digests match the files, the build and the PDK are the pinned ones, and the
record carries no host path. The gates are then probed with planted faults,
so a future record cannot be assembled from pieces that do not mean what
their names say.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

LAYOUT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAYOUT_DIR))
sys.path.insert(0, str(LAYOUT_DIR / "smoke"))

import run_smoke
import toolchain_pin

ROOT = LAYOUT_DIR.parent
REPORTS = LAYOUT_DIR / "smoke" / "reports"
RECORD_DIR = REPORTS / (REPORTS / "LATEST").read_text(encoding="utf-8").strip()
RECORD = json.loads((RECORD_DIR / "record.json").read_text(encoding="utf-8"))
PINS = toolchain_pin.load_pins()
GATED = {v["name"]: v for v in RECORD["verdicts"] if v["gated"]}
COMMIT = RECORD["provenance"]["klt"]["git_commit"]
OTHER_COMMIT = "0" * 40
DEVICES = len(run_smoke.BLOCKS)
PINS_COUNT = len(run_smoke.LABELS)
GATES = {
    "deck_info",
    "pdk_version",
    "gen_nfet5v",
    "gen_pfet5v",
    "compose",
    "drc",
    "extract_devices",
    "lvs_match",
    "lvs_wrong_flavour",
    "lvs_wrong_connection",
    "lvs_missing_device",
    "no_host_paths",
}
LVS_REPORTS = {
    "lvs": "reference.spice",
    **{f"lvs.{name}": f"reference.{name}.spice" for name in run_smoke.CONTROLS},
}
HVI_SKIP = 'drc.unmodeled_family:["hvi"]'


def report(name: str) -> dict:
    return json.loads((RECORD_DIR / RECORD["reports"][name]).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def errors(lvs: dict) -> list[dict]:
    return [m for m in lvs["mismatches"] if m["severity"] == "error"]


def match_gate(lvs: dict, **overrides) -> list[str]:
    """The LVS gate as the runner applied it to the matching compare."""
    args = dict(
        expected="match",
        layout_hash=sha256(RECORD_DIR / f"{run_smoke.TOP}.gds"),
        reference_hash=sha256(RECORD_DIR / "reference.spice"),
        commit=COMMIT,
        devices=DEVICES,
        pins=PINS_COUNT,
    )
    args.update(overrides)
    return run_smoke.lvs_problems(lvs, 0, **args)


def control_gate(lvs: dict, name: str, **overrides) -> list[str]:
    """The LVS gate as the runner applied it to one negative control."""
    args = dict(
        expected="mismatch",
        layout_hash=sha256(RECORD_DIR / f"{run_smoke.TOP}.gds"),
        reference_hash=sha256(RECORD_DIR / LVS_REPORTS[f"lvs.{name}"]),
        commit=COMMIT,
        fingerprint=run_smoke.CONTROLS[name][2],
        devices=DEVICES,
    )
    args.update(overrides)
    return run_smoke.lvs_problems(lvs, 3, **args)


def mismatch_without(name: str, **changes) -> dict:
    """A negative control's report with every error turned into a warning."""
    lvs = report(f"lvs.{name}")
    lvs["mismatches"] = [dict(m, severity="warning") for m in lvs["mismatches"]]
    lvs["error_count"] = 0
    lvs.update(changes)
    return lvs


class TestRecord(unittest.TestCase):
    def test_passes_every_gated_verdict_and_is_complete(self):
        self.assertEqual(RECORD["kind"], "layout-smoke-device-recognition")
        self.assertEqual(RECORD["schema_version"], 1)
        self.assertEqual(RECORD["status"], "pass")
        self.assertEqual(set(GATES), GATES)
        self.assertTrue(all(v["status"] == "pass" for v in GATED.values()))
        self.assertFalse((RECORD_DIR / "INCOMPLETE").exists())
        self.assertEqual(RECORD["record_dir"], RECORD_DIR.relative_to(ROOT).as_posix())
        self.assertEqual(RECORD["host_path_leaks"], [])

    def test_was_taken_on_the_pinned_build_and_pdk(self):
        klt = RECORD["provenance"]["klt"]
        self.assertEqual(RECORD["provenance"]["pins"], PINS)
        self.assertEqual(klt["git_commit"], PINS["klt_last_verified_commit"])
        self.assertIs(klt["dirty"], False)
        floor = toolchain_pin.floor_version(PINS["klayout_package_min"])
        self.assertGreaterEqual(toolchain_pin.version_tuple(klt["klayout_version"]), toolchain_pin.version_tuple(floor))
        self.assertTrue(RECORD["record_id"].endswith(klt["git_commit"][:8]))
        self.assertLessEqual(set(PINS["klt_required_commands"]), set(klt["commands"]))
        sim_pins = json.loads((ROOT / "sim" / "toolchain.json").read_text(encoding="utf-8"))
        pdk = RECORD["provenance"]["pdk"]
        self.assertEqual((pdk["variant"], pdk["version"]), (run_smoke.PDK_VARIANT, sim_pins["pdk_version"]))

    def test_recorded_inputs_hash_to_their_digests(self):
        inputs = RECORD["inputs"]
        for name in (f"{run_smoke.TOP}.gds", f"{run_smoke.TOP}.spice", "reference.spice", "compose.request.json"):
            self.assertIn(name, inputs)
        self.assertEqual(len(inputs), 14)
        for name, meta in inputs.items():
            path = RECORD_DIR / name
            self.assertEqual(sha256(path), meta["sha256"], name)
            self.assertEqual(path.stat().st_size, meta["bytes"], name)

    def test_carries_no_absolute_host_path(self):
        for path in sorted(RECORD_DIR.iterdir()):
            if path.suffix in (".json", ".spice", ".md"):
                text = path.read_text(encoding="utf-8")
                for needle in ("/home/", "/Users/", "/tmp/", str(RECORD_DIR), "ubuntu"):
                    self.assertNotIn(needle, text, path.name)

    def test_every_report_the_record_names_is_in_the_bundle(self):
        names = (
            set(LVS_REPORTS)
            | {"lvs.wrong_flavour_unchecked", "deck_info", "compose", "drc", "extract", "gen_nfet5v", "gen_pfet5v"}
        )
        self.assertEqual(set(RECORD["reports"]), names)
        for name, filename in RECORD["reports"].items():
            self.assertEqual(filename, f"{name}.json")
            self.assertTrue((RECORD_DIR / filename).is_file(), name)
        for stem in LVS_REPORTS:
            self.assertTrue((RECORD_DIR / f"{stem}.request.json").is_file(), stem)
        self.assertTrue((RECORD_DIR / "findings.md").is_file())


class TestGatesReproduceTheRecord(unittest.TestCase):
    def test_generated_devices(self):
        for block_id, cell, *_ in run_smoke.BLOCKS:
            problems = run_smoke.gen_problems(report(f"gen_{block_id}"), 0, cell, RECORD_DIR / f"{cell}.gds")
            self.assertEqual(problems, [], block_id)

    def test_composition(self):
        request = json.loads((RECORD_DIR / "compose.request.json").read_text(encoding="utf-8"))
        self.assertEqual(request, run_smoke.compose_request())
        gds = RECORD_DIR / f"{run_smoke.TOP}.gds"
        self.assertEqual(run_smoke.compose_problems(report("compose"), 0, gds), [])

    def test_drc(self):
        self.assertEqual(run_smoke.drc_problems(report("drc"), COMMIT), [])

    def test_extraction(self):
        extract = report("extract")
        netlist = RECORD_DIR / f"{run_smoke.TOP}.spice"
        devices = run_smoke.extracted_devices(extract, netlist.read_text(encoding="utf-8"))
        self.assertEqual(devices, RECORD["extracted_devices"])
        self.assertEqual(run_smoke.extract_problems(extract, devices, 0, sha256(netlist)), [])

    def test_lvs(self):
        self.assertEqual(match_gate(report("lvs")), [])
        for name in run_smoke.CONTROLS:
            self.assertEqual(control_gate(report(f"lvs.{name}"), name), [], name)

    def test_requests_are_the_runners_own(self):
        for stem, reference in LVS_REPORTS.items():
            request = json.loads((RECORD_DIR / f"{stem}.request.json").read_text(encoding="utf-8"))
            self.assertEqual(request, run_smoke.lvs_request(reference), stem)
            expected = run_smoke.reference_text() if stem == "lvs" else run_smoke.CONTROLS[stem[4:]][1]
            self.assertEqual((RECORD_DIR / reference).read_text(encoding="utf-8"), expected, reference)


class TestGenAndComposeGates(unittest.TestCase):
    def test_a_generated_device_must_be_one_marked_hvi_fet(self):
        cell = run_smoke.BLOCKS[0][1]
        gds = RECORD_DIR / f"{cell}.gds"
        for change, needle in (
            ({"device_count": 2}, "device_count 2"),
            ({"generator": "cap_array"}, "not a mos_array report"),
            ({"drc_hints": {"voltage_flavor": "core", "voltage_flavor_mark_present": True}}, "hvi marker"),
            ({"drc_hints": {"voltage_flavor": "hvi", "voltage_flavor_mark_present": False}}, "hvi marker"),
        ):
            with self.subTest(change=change):
                gen = {**report("gen_nfet5v"), **change}
                problems = run_smoke.gen_problems(gen, 0, cell, gds)
                self.assertTrue(any(needle in p for p in problems), problems)
        missing_gds = run_smoke.gen_problems(report("gen_nfet5v"), 0, cell, RECORD_DIR / "no.gds")
        self.assertIn("was not written", missing_gds[0])
        self.assertIn("exit 1", run_smoke.gen_problems(None, 1, cell, gds)[0])

    def test_composition_must_label_every_net_and_place_every_block(self):
        gds = RECORD_DIR / f"{run_smoke.TOP}.gds"
        unlabelled = copy.deepcopy(report("compose"))
        unlabelled["pins"][0]["labelled"] = False
        self.assertIn("labelled 7 of 8 nets", run_smoke.compose_problems(unlabelled, 0, gds)[0])
        one_block = copy.deepcopy(report("compose"))
        one_block["blocks"].pop()
        self.assertIn("1 blocks placed, expected 2", run_smoke.compose_problems(one_block, 0, gds)[0])
        routed = {**report("compose"), "unrouted_nets": ["ND"]}
        self.assertIn("unrouted nets ['ND']", run_smoke.compose_problems(routed, 0, gds)[0])
        self.assertEqual(run_smoke.compose_problems({}, 1, gds)[:1], ["exit 1"])


class TestDrcGate(unittest.TestCase):
    def test_the_committed_partial_report_passes_only_because_its_gap_is_disclosed(self):
        self.assertEqual(run_smoke.drc_problems(report("drc"), COMMIT), [])
        other = copy.deepcopy(report("drc"))
        other["coverage"]["skipped"][0]["id"] = 'drc.unmodeled_family:["capm"]'
        self.assertEqual(
            run_smoke.drc_problems(other),
            ['undisclosed unchecked rule family: \'drc.unmodeled_family:["capm"]\''],
        )

    def test_a_partial_result_can_never_pass_as_clean(self):
        clean = copy.deepcopy(report("drc"))
        clean["status"] = "clean"
        self.assertEqual(run_smoke.drc_problems(clean), ["status is clean but coverage.skipped is not empty"])
        complete = copy.deepcopy(report("drc"))
        complete["status"] = "clean"
        complete["coverage"]["skipped"] = []
        self.assertEqual(run_smoke.drc_problems(complete), [])
        unexplained = copy.deepcopy(report("drc"))
        unexplained["coverage"]["skipped"] = []
        self.assertEqual(
            run_smoke.drc_problems(unexplained), ["status is clean_partial but coverage.skipped names nothing"]
        )

    def test_violations_unknown_coverage_and_other_statuses_are_refused(self):
        drc = report("drc")
        for change, needle in (
            ({"violation_count": 1}, "violation_count 1"),
            ({"violations": [{"rule": "diff.width.1"}]}, "violation_count"),
            ({"status": "violations"}, "neither clean nor clean_partial"),
            ({"status": "coverage_unknown"}, "neither clean nor clean_partial"),
            ({"provenance": {**drc["provenance"], "klt_git_commit": OTHER_COMMIT}}, "not the pinned build"),
            ({"deck": "gf180mcu"}, "not the sky130 curated deck"),
        ):
            with self.subTest(change=change):
                problems = run_smoke.drc_problems({**drc, **change}, COMMIT)
                self.assertTrue(any(needle in p for p in problems), problems)
        for change, needle in (
            ({"known": False}, "does not establish what was checked"),
            ({"nothing_checked": True}, "does not establish what was checked"),
            ({"checked": []}, "names no rule"),
            ({"unknown": ["x.1"]}, "coverage.unknown"),
            ({"unchecked_rules": ["x.2"]}, "coverage.unchecked_rules"),
        ):
            with self.subTest(change=change):
                problems = run_smoke.drc_problems({**drc, "coverage": {**drc["coverage"], **change}}, COMMIT)
                self.assertTrue(any(needle in p for p in problems), problems)
        self.assertIn("coverage is missing", run_smoke.drc_problems({**drc, "coverage": None})[0])
        wrong_reason = copy.deepcopy(drc)
        wrong_reason["coverage"]["skipped"][0]["reason"] = "no_applicable_geometry"
        self.assertIn("is not an unmodeled rule family", run_smoke.drc_problems(wrong_reason)[0])


class TestExtractGate(unittest.TestCase):
    def setUp(self):
        self.extract = report("extract")
        self.hash = sha256(RECORD_DIR / f"{run_smoke.TOP}.spice")
        self.devices = run_smoke.expected_devices()

    def test_only_the_two_5v_devices_pass(self):
        self.assertEqual(run_smoke.extract_problems(self.extract, self.devices, 0, self.hash), [])
        core = copy.deepcopy(self.devices)
        core[0]["model"] = "sky130_fd_pr__nfet_01v8"
        self.assertEqual(len(run_smoke.extract_problems(self.extract, core, 0, self.hash)), 1)
        self.assertIn("sky130_fd_pr__nfet_01v8", run_smoke.extract_problems(self.extract, core, 0, self.hash)[0])

    def test_a_dropped_device_an_unsupported_one_or_another_netlist_is_refused(self):
        for devices, change, needle in (
            (self.devices[1:], {}, "devices"),
            (self.devices, {"unsupported_devices": [{"class": "pnp"}]}, "unsupported_devices"),
            (self.devices, {"unbiased_pmos_body_nets": ["PB"]}, "unbiased_pmos_body_nets"),
            (self.devices, {}, "netlist_sha256"),
            (self.devices, {"status": "partial"}, "status 'partial'"),
        ):
            with self.subTest(needle=needle):
                problems = run_smoke.extract_problems(
                    {**self.extract, **change}, devices, 0, "0" * 64 if needle == "netlist_sha256" else self.hash
                )
                self.assertTrue(any(needle in p for p in problems), problems)
        self.assertEqual(run_smoke.extract_problems(self.extract, self.devices, 2, self.hash)[:1], ["exit 2"])

    def test_report_and_netlist_must_agree_on_nets(self):
        swapped = copy.deepcopy(self.extract)
        swapped["devices"][0]["nets"]["d"], swapped["devices"][0]["nets"]["s"] = "NS", "ND"
        with self.assertRaisesRegex(ValueError, "disagree on nets"):
            run_smoke.extracted_devices(swapped, (RECORD_DIR / f"{run_smoke.TOP}.spice").read_text(encoding="utf-8"))


class TestLvsGate(unittest.TestCase):
    def test_a_match_must_be_clean_complete_and_on_this_run(self):
        self.assertEqual(match_gate(report("lvs")), [])
        lvs = report("lvs")
        with_error = copy.deepcopy(lvs)
        with_error["mismatches"].append({**with_error["mismatches"][0], "severity": "error"})
        with_error["error_count"] = 1
        self.assertIn("1 error(s) in a match", match_gate(with_error)[0])
        short = copy.deepcopy(lvs)
        short["counts"]["pins"]["matched"] = PINS_COUNT - 1
        self.assertIn(f"{PINS_COUNT - 1} of {PINS_COUNT} pins matched", match_gate(short)[0])
        unflagged = copy.deepcopy(lvs)
        del unflagged["options"]["compare_mos_flavour"]
        self.assertIn("compare_mos_flavour", match_gate(unflagged)[0])
        unanchored = copy.deepcopy(lvs)
        unanchored["options"]["anchor_top_level_pins"] = False
        self.assertIn("anchor_top_level_pins", match_gate(unanchored)[0])
        other_layout = copy.deepcopy(lvs)
        other_layout["environment"]["layout_sha256"] = "0" * 64
        self.assertIn("does not hash this layout", match_gate(other_layout)[0])
        self.assertIn("does not hash this reference", match_gate(lvs, reference_hash="0" * 64)[0])
        self.assertIn("not the curated deck's report", match_gate(lvs, commit=OTHER_COMMIT)[0])
        self.assertEqual(match_gate(lvs, expected="mismatch")[0], "status 'match', expected 'mismatch'")
        crashed = run_smoke.lvs_problems(
            lvs,
            2,
            expected="match",
            layout_hash=sha256(RECORD_DIR / f"{run_smoke.TOP}.gds"),
            reference_hash=sha256(RECORD_DIR / "reference.spice"),
            commit=COMMIT,
            devices=DEVICES,
            pins=PINS_COUNT,
        )
        self.assertEqual(crashed, ["exit 2"])

    def test_a_control_must_mismatch_and_name_the_planted_fault(self):
        for name in run_smoke.CONTROLS:
            with self.subTest(control=name):
                lvs = report(f"lvs.{name}")
                self.assertEqual(control_gate(lvs, name), [])
                silent = mismatch_without(name)
                self.assertIn("no error was reported", control_gate(silent, name)[0])
                unnamed = mismatch_without(name, mismatches=lvs["mismatches"], error_count=1)
                self.assertIn("no error names the planted fault", control_gate(unnamed, name, fingerprint="zzz")[0])
                matched_all = copy.deepcopy(lvs)
                matched_all["counts"]["devices"]["matched"] = DEVICES
                self.assertIn("every device matched", control_gate(matched_all, name)[0])

    def test_controls_plant_exactly_the_fault_they_name(self):
        reference = run_smoke.reference_text()
        devices = run_smoke.parse_devices(reference)
        self.assertEqual(sorted(devices), ["1", "2"])
        self.assertEqual(devices["1"], ("sky130_fd_pr__nfet_g5v0d10v5", ["ND", "NG", "NS", "NB"]))
        self.assertEqual(devices["2"], ("sky130_fd_pr__pfet_g5v0d10v5", ["PD", "PG", "PS", "PB"]))

        core = run_smoke.parse_devices(run_smoke.CONTROLS["wrong_flavour"][1])
        self.assertEqual(core["1"][0], "sky130_fd_pr__nfet_01v8")
        self.assertEqual(core["2"], devices["2"])

        miswired = run_smoke.parse_devices(run_smoke.CONTROLS["wrong_connection"][1])
        self.assertEqual(miswired["1"], devices["1"])
        self.assertEqual(miswired["2"], ("sky130_fd_pr__pfet_g5v0d10v5", ["PD", "ND", "PS", "PB"]))

        dropped = run_smoke.parse_devices(run_smoke.CONTROLS["missing_device"][1])
        self.assertEqual(sorted(dropped), ["1"])

        for name in ("wrong_flavour", "wrong_connection"):
            text = run_smoke.CONTROLS[name][1]
            self.assertEqual(len(text.splitlines()), len(reference.splitlines()), name)
            self.assertEqual(sum(a != b for a, b in zip(text.splitlines(), reference.splitlines())), 1, name)
        for name, (_, text, _) in run_smoke.CONTROLS.items():
            self.assertNotEqual(text, reference, name)
        self.assertEqual(
            run_smoke.CONTROLS["missing_device"][1].splitlines(),
            [line for line in reference.splitlines() if not line.startswith("X2 ")],
        )


class TestExtraction(unittest.TestCase):
    def test_both_devices_are_extracted_with_their_5v_model_names(self):
        self.assertEqual(RECORD["extracted_devices"], run_smoke.expected_devices())
        self.assertEqual(
            {d["model"] for d in RECORD["extracted_devices"]},
            {"sky130_fd_pr__nfet_g5v0d10v5", "sky130_fd_pr__pfet_g5v0d10v5"},
        )
        by_class = {d["class"]: d for d in RECORD["extracted_devices"]}
        self.assertEqual(
            [by_class["nfet"]["nets"][t] for t in run_smoke.TERMINALS], ["ND", "NG", "NS", "NB"]
        )
        self.assertEqual(
            [by_class["pfet"]["nets"][t] for t in run_smoke.TERMINALS], ["PD", "PG", "PS", "PB"]
        )
        netlist = (RECORD_DIR / f"{run_smoke.TOP}.spice").read_text(encoding="utf-8")
        self.assertIn("X$1 ND NG NS NB sky130_fd_pr__nfet_g5v0d10v5", netlist)
        self.assertIn("X$2 PD PG PS PB sky130_fd_pr__pfet_g5v0d10v5", netlist)
        self.assertNotIn("01v8", netlist)
        self.assertEqual(run_smoke.parse_devices(netlist)["$1"][0], "sky130_fd_pr__nfet_g5v0d10v5")

    def test_the_report_counts_them_and_leaves_nothing_unrated(self):
        extract = report("extract")
        self.assertEqual(extract["status"], "extracted")
        self.assertEqual((extract["device_count"], extract["device_counts"]), (DEVICES, {"nfet": 1, "pfet": 1}))
        self.assertEqual((extract["unsupported_devices"], extract["unbiased_pmos_body_nets"]), ([], []))
        self.assertEqual(extract["netlist_sha256"], sha256(RECORD_DIR / f"{run_smoke.TOP}.spice"))
        self.assertEqual([d["name"] for d in extract["devices"]], ["$1", "$2"])


class TestLvs(unittest.TestCase):
    def test_the_match_counts_every_device_and_pin(self):
        match = report("lvs")
        self.assertEqual(match["status"], "match")
        self.assertEqual((match["error_count"], errors(match)), (0, []))
        for key, count in (("devices", DEVICES), ("pins", PINS_COUNT), ("nets", PINS_COUNT)):
            self.assertEqual(match["counts"][key], {"layout": count, "reference": count, "matched": count})
        self.assertEqual(RECORD["lvs_counts"], match["counts"])
        self.assertEqual(match["provenance"]["klt_git_commit"], COMMIT)
        self.assertEqual(match["reference_conversion"]["form"], "subckt-call")

    def test_each_negative_control_is_rejected(self):
        for name, (_, _, fingerprint) in run_smoke.CONTROLS.items():
            with self.subTest(control=name):
                lvs = report(f"lvs.{name}")
                self.assertEqual(lvs["status"], "mismatch")
                self.assertGreaterEqual(lvs["error_count"], 1)
                self.assertTrue(errors(lvs))
                self.assertLess(lvs["counts"]["devices"]["matched"], DEVICES)
                self.assertTrue(any(fingerprint in json.dumps(e) for e in errors(lvs)))
                self.assertEqual(GATED[f"lvs_{name}"]["status"], "pass")

    def test_the_wrong_flavour_control_fails_on_the_flavour_itself(self):
        classes = [m for m in errors(report("lvs.wrong_flavour")) if m["category"] == "device.class"]
        self.assertTrue(classes)
        for mismatch in classes:
            self.assertIn("nfet__hvi", mismatch["description"])

    def test_compare_mos_flavour_is_load_bearing(self):
        unchecked = report("lvs.wrong_flavour_unchecked")
        with_flag = report("lvs.wrong_flavour")
        self.assertEqual((unchecked["status"], with_flag["status"]), ("match", "mismatch"))
        self.assertEqual(
            RECORD["flavour_flag"],
            {"status_without_compare_mos_flavour": "match", "status_with_compare_mos_flavour": "mismatch"},
        )
        self.assertIs(unchecked["options"]["compare_mos_flavour"], False)
        self.assertEqual(
            unchecked["environment"]["reference_sha256"], with_flag["environment"]["reference_sha256"]
        )
        request = json.loads((RECORD_DIR / "lvs.wrong_flavour_unchecked.request.json").read_text(encoding="utf-8"))
        self.assertNotIn("compare_mos_flavour", request["options"])
        informational = [v for v in RECORD["verdicts"] if v["name"] == "lvs_wrong_flavour_unchecked"]
        self.assertEqual([(v["gated"], v["status"]) for v in informational], [(False, "pass")])

    def test_reports_hash_the_committed_stream_and_references(self):
        layout_hash = sha256(RECORD_DIR / f"{run_smoke.TOP}.gds")
        for stem, reference in LVS_REPORTS.items():
            environment = report(stem)["environment"]
            self.assertEqual(environment["layout_sha256"], layout_hash, stem)
            self.assertEqual(environment["reference_sha256"], sha256(RECORD_DIR / reference), stem)


class TestDrc(unittest.TestCase):
    def test_a_partial_result_is_recorded_as_partial_and_not_as_clean(self):
        drc = report("drc")
        self.assertEqual(drc["status"], "clean_partial")
        recorded = RECORD["drc"]
        self.assertEqual((recorded["status"], recorded["partial"]), ("clean_partial", True))
        self.assertNotEqual(recorded["status"], "clean")
        self.assertEqual((recorded["violation_count"], drc["violation_count"]), (0, 0))
        verdict = GATED["drc"]
        self.assertIn("PARTIAL", verdict["detail"])
        self.assertIn("clean_partial", verdict["detail"])
        findings = (RECORD_DIR / "findings.md").read_text(encoding="utf-8")
        self.assertIn("PARTIAL, not clean", findings)
        self.assertIn(HVI_SKIP, findings)

    def test_the_recorded_coverage_is_the_reports_own(self):
        coverage = report("drc")["coverage"]
        recorded = RECORD["drc"]
        self.assertEqual(recorded["rules_checked"], sorted(coverage["checked"]))
        for key in ("skipped", "voltage_domain_warnings"):
            self.assertEqual(recorded[key], coverage[key])
        self.assertEqual(recorded["layers_in_stream_without_rules"], coverage["layers_in_stream_without_rules"])
        self.assertEqual(recorded["unmodeled_rule_count"], len(coverage["unmodeled_rules"]))
        self.assertEqual(coverage["unknown"], [])
        self.assertEqual(coverage["unchecked_rules"], [])

    def test_the_unchecked_family_is_the_thick_oxide_one_and_its_rules_are_named(self):
        coverage = report("drc")["coverage"]
        self.assertEqual([entry["id"] for entry in coverage["skipped"]], [HVI_SKIP])
        deck = RECORD["provenance"]["deck"]
        families = deck["unmodeled_for_these_devices"]
        for family in run_smoke.DEVICE_RULE_FAMILIES:
            self.assertTrue(families[family], family)
        missing = run_smoke.not_transcribed(coverage["skipped"][0])
        self.assertEqual(len(missing), coverage["skipped"][0]["count"])
        self.assertEqual(sorted(missing), sorted(rule for rules in families.values() for rule in rules))
        self.assertLessEqual(set(missing), set(report("deck_info")["decks"][0]["unmodeled_rules"]))
        for rule in missing:
            self.assertIn(rule.split(".")[0], ("hv", "hvi", "hvdifftap", "hvpoly", "hvnwel", "hvnwell"))

    def test_which_rules_ran_on_the_hvi_devices(self):
        coverage = report("drc")["coverage"]
        checked = set(coverage["checked"])
        self.assertLessEqual({"hvi.angle.1", "hvi.ongrid.1", "nwell.enclosed.hvi.1"}, checked)
        self.assertFalse([rule for rule in checked if rule.split(".")[0] in ("hvdifftap", "hv", "hvpoly")])
        self.assertTrue(any("hvi" in w["description"] for w in coverage["voltage_domain_warnings"]))
        self.assertEqual(coverage["layers_in_stream_without_rules"], ["67/5"])

    def test_every_report_ran_the_same_released_deck(self):
        deck = RECORD["provenance"]["deck"]
        info = report("deck_info")["decks"][0]
        self.assertEqual((deck["name"], info["deck"]), (run_smoke.DECK, run_smoke.DECK))
        self.assertEqual(deck["content_hash"], info["content_hash"])
        self.assertEqual(deck["enforced_rule_count"], info["enforced_rule_count"])
        self.assertEqual(deck["unmodeled_rule_count"], len(info["unmodeled_rules"]))
        self.assertIs(deck["released"], True)
        self.assertEqual(deck["release"]["git_commit"], COMMIT)
        for name in ("drc", "extract", *LVS_REPORTS):
            provenance = report(name)["provenance"]
            self.assertEqual(provenance["deck"]["content_hash"], info["content_hash"], name)
            self.assertEqual(provenance["klt_git_commit"], COMMIT, name)
        for name in ("gen_nfet5v", "gen_pfet5v", "compose"):
            self.assertEqual(report(name)["provenance"]["klt_git_commit"], COMMIT, name)


class TestHelpers(unittest.TestCase):
    def test_parse_devices_joins_continuations_and_reads_two_terminal_cards(self):
        netlist = (
            "*.SUBCKT x a b c d e\n"
            "X$7 a b c d sky130_fd_pr__nfet_g5v0d10v5 L=0.5 W=1 PS=2.84\n"
            "+ PD=2.84\n"
            "X$8 d e sky130_fd_pr__cap_mim_m3_1 W=5 L=5\n"
            "M$9 a b c d sky130_fd_pr__nfet_g5v0d10v5 W=1 L=0.5\n"
        )
        self.assertEqual(
            run_smoke.parse_devices(netlist),
            {
                "$7": ("sky130_fd_pr__nfet_g5v0d10v5", ["a", "b", "c", "d"]),
                "$8": ("sky130_fd_pr__cap_mim_m3_1", ["d", "e"]),
            },
        )
        self.assertEqual(run_smoke.parse_devices(".ends\n"), {})

    def test_host_path_leaks_names_the_files_that_carry_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "clean.json").write_text('{"root": "~/.ciel/sky130A", "gds": "a.gds"}\n')
            (folder / "home.spice").write_text("* /home/someone/x\n")
            (folder / "record.json").write_text('{"record_dir": "%s"}\n' % folder)
            (folder / "a.gds").write_bytes(b"\x00/home/")
            self.assertEqual(run_smoke.host_path_leaks(folder), ["home.spice"])
            self.assertEqual(run_smoke.host_path_leaks(folder, root=folder), ["home.spice", "record.json"])
            self.assertEqual(run_smoke.host_path_leaks(folder, root=folder / "other"), ["home.spice"])
            (folder / "home.spice").unlink()
            self.assertEqual(run_smoke.host_path_leaks(folder), [])

    def test_not_transcribed_reads_the_skipped_entries_list(self):
        entry = {"missing": ["Some prose. Not transcribed: a.1, b.2, c.3."]}
        self.assertEqual(run_smoke.not_transcribed(entry), ["a.1", "b.2", "c.3"])
        self.assertEqual(run_smoke.not_transcribed({"missing": []}), [])

    def test_requests_carry_the_labels_and_the_flavour_flag(self):
        compose = run_smoke.compose_request()
        self.assertEqual([(p["block"], p["port"], p["net"]) for p in compose["pins"]], list(run_smoke.LABELS))
        self.assertEqual(len(run_smoke.LABELS), len(run_smoke.BLOCKS) * len(run_smoke.TERMINALS))
        request = run_smoke.lvs_request("reference.spice")
        self.assertIs(request["options"]["compare_mos_flavour"], True)
        self.assertIs(request["options"]["anchor_top_level_pins"], True)
        top = run_smoke.TOP
        self.assertEqual(request["layout"], {"file": f"{top}.gds", "deck": run_smoke.DECK, "top": top})
        unflagged = run_smoke.lvs_request("r.spice", compare_flavour=False)["options"]
        self.assertNotIn("compare_mos_flavour", unflagged)

    def test_outcome_names_the_refusal_and_the_exit(self):
        self.assertEqual(run_smoke.outcome("klt x: ok", [], 0, ""), (True, "klt x: ok"))
        self.assertEqual(
            run_smoke.outcome("klt x: bad", ["status 'match'"], 3, "mismatch"),
            (False, "klt x: bad; refused: status 'match'; exit 3: mismatch"),
        )
        self.assertEqual(
            run_smoke.outcome("klt x: bad", ["exit 2"], 2, "boom"),
            (False, "klt x: bad; refused: exit 2; exit 2: boom"),
        )
        self.assertEqual(
            run_smoke.outcome("klt lvs: mismatch", [], 3, "", ok_codes=(0, 3)), (True, "klt lvs: mismatch")
        )

    def test_findings_say_what_was_found(self):
        findings = run_smoke.render_findings(RECORD)
        for needle in (
            "**PASS**",
            "PARTIAL, not clean",
            "sky130_fd_pr__nfet_g5v0d10v5",
            "sky130_fd_pr__pfet_g5v0d10v5",
            "compares `match` without the flag and `mismatch` with it",
            "No T1 item is claimed",
            RECORD["record_id"],
            COMMIT,
        ):
            self.assertIn(needle, findings)
        self.assertEqual((RECORD_DIR / "findings.md").read_text(encoding="utf-8"), findings)


if __name__ == "__main__":
    unittest.main()
