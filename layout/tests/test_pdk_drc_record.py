"""The committed PDK-deck DRC record, read without ``klt``.

``layout/smoke/run_pdk_drc.py`` writes an evidence bundle under
``layout/smoke/reports/pdk-drc/<record-id>/``. These tests read that bundle
as a reviewer would -- no ``klt``, no PDK, no klayout: every gated verdict
the record claims is re-derived from the raw report beside it by the
runner's own gate, the input digests match the files, the build and the PDK
are the pinned ones, the layout is the smoke record's own stream, and the
record carries no host path. The gates are then probed with planted faults,
so a future record cannot be assembled from pieces that do not mean what
their names say -- in particular a run whose deck did not declare the
thick-oxide rules, or did not flag the planted violation, cannot pass.
"""

from __future__ import annotations

import copy
import hashlib
import json
import struct
import sys
import unittest
from pathlib import Path

LAYOUT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAYOUT_DIR))
sys.path.insert(0, str(LAYOUT_DIR / "smoke"))

import run_pdk_drc as pdk
import run_smoke
import toolchain_pin

ROOT = LAYOUT_DIR.parent
REPORTS = LAYOUT_DIR / "smoke" / "reports"
RECORD_DIR = REPORTS / "pdk-drc" / (REPORTS / "pdk-drc" / "LATEST").read_text(encoding="utf-8").strip()
RECORD = json.loads((RECORD_DIR / "record.json").read_text(encoding="utf-8"))
SMOKE_DIR = REPORTS / RECORD["smoke_record"]["record_id"]
SMOKE_RECORD = json.loads((SMOKE_DIR / "record.json").read_text(encoding="utf-8"))
PINS = toolchain_pin.load_pins()
GATED = {v["name"]: v for v in RECORD["verdicts"] if v["gated"]}
COMMIT = RECORD["provenance"]["klt"]["git_commit"]
OTHER_COMMIT = "0" * 40
OTHER_HASH = "f" * 64
RUNS = RECORD["runs"]
RULES = RECORD["thick_oxide_rules"]
DECK = RECORD["pdk_deck"]
RULE_COUNT = 30
PLANTED_RULE = pdk.PLANTED_RULE
THE_28 = sorted(set(RULES) - {"hv.poly.6", "hvi.2a"})


def report(name: str) -> dict:
    return json.loads((RECORD_DIR / RECORD["reports"][name]).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identity(kind: str) -> dict:
    """The deck identity the runner handed the gate for one run kind."""
    if kind == "pdk_feol":
        return {"deck_name": DECK["derived"]["name"], "deck_hash": DECK["derived"]["sha256"], "engine": "klayout"}
    if kind == "pdk_shipped":
        return {"deck_name": DECK["source"]["name"], "deck_hash": DECK["source"]["sha256"], "engine": "klayout"}
    if kind == "pdk_mr":
        return {
            "deck_name": pdk.SIBLING_DECK,
            "deck_hash": RECORD["provenance"]["pdk_decks"][pdk.SIBLING_DECK]["sha256"],
            "engine": "klayout",
        }
    return {
        "deck_name": pdk.DECK,
        "deck_hash": RECORD["curated_deck"]["content_hash"].removeprefix("sha256:"),
        "engine": None,
    }


def gate(name: str, code: int, report_dict: dict | None = None, **overrides) -> list[str]:
    """The gate as the runner applied it to one run: ``(empty list)`` when it passed.

    ``overrides`` replace any keyword the gate took, ``required`` included.
    """
    run = RUNS[name]
    args = dict(commit=COMMIT, layout_hash=sha256(RECORD_DIR / run["layout"]), **identity(run["kind"]))
    if name == "drc_pdk_feol":
        args["required"] = tuple(DECK["thick_oxide_rules_declared"])
    args.update(overrides)
    report_dict = report(name) if report_dict is None else report_dict
    if name == "drc_pdk_feol":
        return pdk.layout_problems(report_dict, code, **args)
    if name == "drc_pdk_feol_planted":
        return pdk.caught_problems(report_dict, code, rule=PLANTED_RULE, **args)
    return pdk.deck_problems(report_dict, code, **args)


def gds_records(data: bytes) -> list[tuple[int, int, bytes]]:
    """``(record type, data type, data)`` for every GDSII record in ``data``."""
    out, offset = [], 0
    while offset < len(data):
        (length,) = struct.unpack(">H", data[offset : offset + 2])
        out.append((data[offset + 2], data[offset + 3], data[offset + 4 : offset + length]))
        offset += length
    return out


class TestRecord(unittest.TestCase):
    def test_passes_every_gated_verdict_and_is_complete(self):
        self.assertEqual(RECORD["kind"], "layout-pdk-drc-thick-oxide")
        self.assertEqual(RECORD["schema_version"], 1)
        self.assertEqual(RECORD["status"], "pass")
        self.assertEqual(
            set(GATED),
            {
                "pdk_version",
                "smoke_layout",
                "pdk_decks",
                "deck_switches",
                "drc_pdk_feol",
                "drc_pdk_feol_planted",
                "drc_curated_planted",
                "drc_pdk_shipped_planted",
                "drc_pdk_mr_planted",
                "no_host_paths",
            },
        )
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
        pdk_stamp = RECORD["provenance"]["pdk"]
        self.assertEqual((pdk_stamp["variant"], pdk_stamp["version"]), (pdk.PDK_VARIANT, sim_pins["pdk_version"]))
        self.assertEqual(klt["git_commit"], SMOKE_RECORD["provenance"]["klt"]["git_commit"])

    def test_is_tied_to_the_smoke_record_it_checked(self):
        layout = RECORD_DIR / pdk.SMOKE_LAYOUT
        digest = sha256(layout)
        self.assertEqual(RECORD["smoke_record"], {"record_id": SMOKE_RECORD["record_id"], "layout_sha256": digest})
        self.assertEqual(SMOKE_RECORD["inputs"][pdk.SMOKE_LAYOUT]["sha256"], digest)
        self.assertEqual(sha256(SMOKE_DIR / pdk.SMOKE_LAYOUT), digest)
        missing = sorted({rule for entry in SMOKE_RECORD["drc"]["skipped"] for rule in run_smoke.not_transcribed(entry)})
        self.assertEqual(RULES, missing)
        self.assertEqual(len(RULES), RULE_COUNT)
        info = json.loads((SMOKE_DIR / "deck_info.json").read_text(encoding="utf-8"))["decks"][0]
        self.assertLessEqual(set(RULES), set(info["unmodeled_rules"]))
        self.assertEqual(RECORD["curated_deck"], {
            "name": pdk.DECK,
            "content_hash": info["content_hash"],
            "unmodeled_thick_oxide_rules": RULES,
        })

    def test_recorded_inputs_hash_to_their_digests(self):
        inputs = RECORD["inputs"]
        self.assertEqual(
            set(inputs),
            {f"{name}.request.json" for name in RUNS} | {pdk.SMOKE_LAYOUT, pdk.PLANTED_LAYOUT},
        )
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
        self.assertEqual(set(RECORD["reports"]), set(RUNS))
        self.assertEqual({RUNS[name]["kind"] for name in RUNS}, {"pdk_feol", "curated", "pdk_shipped", "pdk_mr"})
        for name, filename in RECORD["reports"].items():
            self.assertEqual(filename, f"{name}.json")
            self.assertTrue((RECORD_DIR / filename).is_file(), name)
            self.assertTrue((RECORD_DIR / f"{name}.request.json").is_file(), name)
        self.assertTrue((RECORD_DIR / "findings.md").is_file())
        committed = {path.name for path in RECORD_DIR.iterdir()}
        self.assertFalse(any(name.endswith((".lydrc", ".drc")) for name in committed), committed)


class TestTheDeckAsRun(unittest.TestCase):
    def test_the_derived_deck_is_the_source_with_one_line_changed(self):
        source, derived, change = DECK["source"], DECK["derived"], DECK["derived"]["change"]
        self.assertEqual((source["name"], derived["name"]), (pdk.SOURCE_DECK, pdk.DERIVED_NAME))
        self.assertEqual(source["path"], f"$PDK_ROOT/sky130A/libs.tech/klayout/drc/{pdk.SOURCE_DECK}")
        self.assertNotEqual(source["sha256"], derived["sha256"])
        self.assertEqual((change["switch"], change["line"]), ("FEOL", 46))
        self.assertEqual(change["from"], "FEOL    = false # front-end-of-line checks")
        self.assertEqual(change["to"], change["from"].replace("= false", "= true"))
        self.assertEqual(
            change["diff"].splitlines(),
            [f"--- {pdk.SOURCE_DECK}", f"+++ {pdk.DERIVED_NAME}", "@@ -46 +46 @@", f"-{change['from']}", f"+{change['to']}"],
        )
        self.assertTrue(change["diff"].endswith("\n"))

    def test_derive_deck_needs_exactly_one_switch_line(self):
        text = "FEOL = false # a\nBEOL = true\nrule.output(\"x.1\")\n"
        derived, change = pdk.derive_deck(text)
        self.assertEqual(derived, "FEOL = true # a\nBEOL = true\nrule.output(\"x.1\")\n")
        self.assertEqual((change["line"], change["from"], change["to"]), (1, "FEOL = false # a", "FEOL = true # a"))
        for bad in ("BEOL = true\n", "FEOL = false\nFEOL = false\n", "FEOL = true\n", "  FEOL = false\n"):
            with self.subTest(text=bad), self.assertRaises(pdk.DeckError):
                pdk.derive_deck(bad)

    def test_the_switches_were_enabled_in_the_deck_as_run(self):
        self.assertEqual(DECK["switches"], {name: "true" for name in pdk.SWITCHES})
        self.assertEqual(pdk.switches("FEOL = false\nBEOL = true\nOFFGRID = true\nFEOL    = true # on\n"),
                         {"FEOL": "true", "BEOL": "true", "OFFGRID": "true"})

    def test_the_source_deck_reads_no_global_and_the_sibling_does(self):
        decks = RECORD["provenance"]["pdk_decks"]
        self.assertEqual(set(decks), {pdk.SOURCE_DECK, pdk.SIBLING_DECK})
        self.assertIs(decks[pdk.SOURCE_DECK]["is_default"], True)
        self.assertIs(decks[pdk.SIBLING_DECK]["is_default"], False)
        self.assertEqual(decks[pdk.SOURCE_DECK]["globals"], [])
        self.assertLessEqual({"feol", "beol", "offgrid"}, set(decks[pdk.SIBLING_DECK]["globals"]))
        self.assertEqual(decks[pdk.SOURCE_DECK]["sha256"], DECK["source"]["sha256"])
        self.assertEqual(decks[pdk.SOURCE_DECK]["path"], DECK["source"]["path"])

    def test_the_recorded_hashes_are_the_ones_klt_ran(self):
        for name, run in RUNS.items():
            deck = report(name)["provenance"]["deck"]
            self.assertEqual(deck["name"], run["deck"], name)
            self.assertEqual(deck["content_hash"], f"sha256:{identity(run['kind'])['deck_hash']}", name)
            self.assertEqual(report(name)["provenance"]["klt_git_commit"], COMMIT, name)
            self.assertEqual(
                report(name)["provenance"]["input"]["content_hash"], f"sha256:{sha256(RECORD_DIR / run['layout'])}", name
            )
        self.assertEqual(RUNS["drc_pdk_feol"]["deck"], RUNS["drc_pdk_feol_planted"]["deck"])

    def test_the_planted_violation_is_the_one_described(self):
        planted = RECORD["planted"]
        self.assertEqual((RECORD_DIR / planted["file"]).read_bytes(), pdk.planted_bytes())
        self.assertEqual(planted["sha256"], sha256(RECORD_DIR / planted["file"]))
        self.assertEqual(planted["cell"], pdk.PLANTED_CELL)
        self.assertEqual(planted["rule"], PLANTED_RULE)
        self.assertEqual(planted["boxes"], [list(box) for box in pdk.PLANTED["boxes"]])
        records = gds_records(pdk.planted_bytes())
        kinds = [rectype for rectype, _, _ in records]
        self.assertEqual(kinds[0], 0x00)
        self.assertEqual((records[0][1], struct.unpack(">H", records[0][2])[0]), (0x02, 600))
        self.assertEqual(records[3][0], 0x03)
        self.assertEqual(records[3][2][:8], bytes.fromhex("3e4189374bc6a7f0"))
        self.assertEqual(records[3][2][8:], bytes.fromhex("3944b82fa09b5a54"))
        boxes = []
        for index, (rectype, _, data) in enumerate(records):
            if rectype == 0x08:
                self.assertEqual([records[index + step][0] for step in range(1, 5)], [0x0D, 0x0E, 0x10, 0x11])
                layer = struct.unpack(">H", records[index + 1][2])[0]
                datatype = struct.unpack(">H", records[index + 2][2])[0]
                xy_data = records[index + 3][2]
                xy = [struct.unpack(">ii", xy_data[pos : pos + 8]) for pos in range(0, len(xy_data), 8)]
                boxes.append(((layer, datatype), xy))
        self.assertEqual(len(boxes), 2)
        self.assertEqual([box[0] for box in boxes], [(65, 20), (75, 20)])
        self.assertEqual(boxes[0][1], [(0, 0), (200, 0), (200, 2000), (0, 2000), (0, 0)])
        self.assertEqual(boxes[1][1], [(-400, -500), (600, -500), (600, 2500), (-400, 2500), (-400, -500)])
        self.assertEqual(kinds[-2:], [0x07, 0x04])
        self.assertEqual(pdk.planted_bytes(), pdk.gds_with_boxes(pdk.PLANTED_CELL, pdk.PLANTED["boxes"]))


class TestGatesReproduceTheRecord(unittest.TestCase):
    def test_every_run_passes_its_own_gate(self):
        for name, run in RUNS.items():
            with self.subTest(run=name):
                self.assertEqual(run["status"], report(name)["status"], name)
                self.assertEqual(gate(name, run["exit_code"]), [])

    def test_the_layout_run_must_declare_the_thick_oxide_rules_and_find_nothing(self):
        name = "drc_pdk_feol"
        code = RUNS[name]["exit_code"]
        missing = copy.deepcopy(report(name))
        missing["coverage"]["rule_categories"].remove("hvdifftap.14")
        self.assertIn("rule hvdifftap.14 is not declared by the deck", gate(name, code, missing))
        self.assertEqual(
            gate(name, code, required=("hv.poly.6",)),
            ["rule hv.poly.6 is not declared by the deck"],
        )
        for change, needle in (
            ({"status": "violations"}, "is neither coverage_unknown nor clean"),
            ({"status": "not_checked"}, "is neither coverage_unknown nor clean"),
            ({"violation_count": 1}, "violation_count 1"),
            ({"violations": [{"rule": "hvi.1"}]}, "violation_count"),
        ):
            with self.subTest(change=change):
                problems = gate(name, code, {**report(name), **change})
                self.assertTrue(any(needle in p for p in problems), problems)
        nothing = copy.deepcopy(report(name))
        nothing["coverage"]["nothing_checked"] = True
        self.assertIn("the run checked nothing", gate(name, code, nothing)[0])
        clean = copy.deepcopy(report(name))
        clean["status"] = "clean"
        self.assertEqual(gate(name, 0, clean), [])

    def test_the_planted_run_must_flag_the_planted_rule(self):
        name = "drc_pdk_feol_planted"
        code = RUNS[name]["exit_code"]
        missed = copy.deepcopy(report(name))
        missed["status"], missed["violation_count"], missed["violations"] = "coverage_unknown", 0, []
        missed["rule_counts"] = {}
        problems = gate(name, 4, missed)
        self.assertIn("status 'coverage_unknown', expected 'violations': the planted hvdifftap.14 was not caught", problems)
        self.assertIn("no hvdifftap.14 finding (rule_counts {})", problems)
        other_rule = copy.deepcopy(report(name))
        other_rule["rule_counts"] = {"hvi.1": 1}
        self.assertIn("no hvdifftap.14 finding (rule_counts {'hvi.1': 1})", gate(name, 3, other_rule))

    def test_every_run_must_be_the_pinned_build_on_the_named_deck_and_layout(self):
        for name, run in RUNS.items():
            code = run["exit_code"]
            deck = run["deck"]
            with self.subTest(run=name):
                self.assertEqual(gate(name, 2)[:1], ["exit 2"])
                self.assertEqual(gate(name, code, commit=OTHER_COMMIT), ["not the pinned build's report"])
                self.assertEqual(
                    gate(name, code, deck_hash=OTHER_HASH),
                    [f"not {deck}'s report as this run hashed it (deck {deck!r}, content_hash "
                     f"'sha256:{identity(run['kind'])['deck_hash']}', expected 'sha256:{OTHER_HASH}')"],
                )
                self.assertEqual(gate(name, code, layout_hash=OTHER_HASH), ["the report does not hash this layout"])
        self.assertIn("rule hvdifftap.14 is not declared by the deck",
                      gate("drc_pdk_feol", RUNS["drc_pdk_feol"]["exit_code"], report("drc_curated_planted")))
        self.assertIn("engine None, expected 'klayout'", gate("drc_pdk_feol", 4, report("drc_curated_planted")))
        self.assertIn("engine 'klayout', expected None", gate("drc_curated_planted", 0, report("drc_pdk_feol")))
        self.assertIn(
            f"not {pdk.DERIVED_NAME}'s report as this run hashed it (deck {pdk.DECK!r}, content_hash "
            f"'sha256:{RECORD['curated_deck']['content_hash'].removeprefix('sha256:')}', expected "
            f"'sha256:{DECK['derived']['sha256']}')",
            gate("drc_pdk_feol", 4, report("drc_curated_planted")),
        )

    def test_requests_are_the_runners_own(self):
        for name, run in RUNS.items():
            document = json.loads((RECORD_DIR / f"{name}.request.json").read_text(encoding="utf-8"))
            self.assertEqual(document, pdk.request(run["kind"], run["layout"], run["top"]), name)
        native = pdk.request("pdk_feol", "a.gds", "t")
        self.assertEqual((native["engine"], native["deck_file"], native["min_klayout_version"]), ("klayout", pdk.DERIVED_NAME, pdk.KLAYOUT_FLOOR))
        self.assertNotIn("deck_vars", native)
        self.assertEqual(pdk.request("pdk_shipped", "a.gds", "t")["deck_vars"], {"feol": True, "beol": True, "offgrid": True})
        self.assertEqual(pdk.request("pdk_mr", "a.gds", "t")["deck_vars"], {"feol": True})
        self.assertNotIn("deck_file", pdk.request("pdk_mr", "a.gds", "t"))
        self.assertEqual((pdk.request("curated", "a.gds", "t")["deck"], pdk.request("curated", "a.gds", "t")["engine"]), (pdk.DECK, "curated"))
        with self.assertRaises(ValueError):
            pdk.request("nope", "a.gds", "t")


class TestTheAnswers(unittest.TestCase):
    def test_the_smoke_layout_has_no_violation_and_is_recorded_as_coverage_unknown(self):
        run, native = RUNS["drc_pdk_feol"], report("drc_pdk_feol")
        self.assertEqual((run["status"], run["exit_code"], run["violation_count"]), ("coverage_unknown", 4, 0))
        self.assertEqual((native["status"], native["violations"], native["violation_count"]), ("coverage_unknown", [], 0))
        self.assertIs(native["coverage"]["known"], False)
        self.assertEqual(native["coverage"]["unknown"], [{"id": 'engine_execution:["klayout"]', "reason": "unmeasured_rule_execution"}])
        self.assertEqual(native["coverage"]["rules_checked"], [])
        self.assertEqual(run["thick_oxide_declared"], THE_28)
        self.assertEqual(run["thick_oxide_caught"], [])
        self.assertEqual(sorted(DECK["thick_oxide_rules_declared"]), THE_28)
        self.assertEqual(DECK["thick_oxide_rules_commented_out"], {"hv.poly.6": 802})
        self.assertIn("coverage_unknown", GATED["drc_pdk_feol"]["detail"])
        findings = (RECORD_DIR / "findings.md").read_text(encoding="utf-8")
        self.assertIn("recorded as `coverage_unknown`, not as `clean`", findings)
        self.assertNotIn("`sky130A.feol.lydrc` answered `clean`", findings)

    def test_the_pdk_deck_caught_what_the_curated_deck_missed(self):
        caught, native = RUNS["drc_pdk_feol_planted"], report("drc_pdk_feol_planted")
        self.assertEqual((caught["status"], caught["exit_code"], caught["violation_count"]), ("violations", 3, 1))
        self.assertEqual(native["rule_counts"], {PLANTED_RULE: 1})
        self.assertEqual([v["rule"] for v in native["violations"]], [PLANTED_RULE])
        self.assertEqual(native["violations"][0]["description"], "hvdifftap.14 : min. diff inside hvi width : 0.29um")
        self.assertEqual(native["violations"][0]["cell"], pdk.PLANTED_CELL)
        self.assertEqual(native["coverage"]["rules_checked"], [PLANTED_RULE])
        self.assertEqual(caught["thick_oxide_caught"], [PLANTED_RULE])
        self.assertEqual(caught["thick_oxide_declared"], THE_28)

        curated, partial = RUNS["drc_curated_planted"], report("drc_curated_planted")
        self.assertEqual((curated["status"], curated["exit_code"], curated["violation_count"]), ("clean_partial", 0, 0))
        self.assertEqual(curated["thick_oxide_caught"], [])
        self.assertEqual(curated["thick_oxide_declared"], [])
        self.assertEqual([entry["id"] for entry in partial["coverage"]["skipped"]], ['drc.unmodeled_family:["hvi"]'])
        self.assertEqual(partial["coverage"]["skipped"][0]["count"], RULE_COUNT)
        self.assertIn("clean_partial", GATED["drc_curated_planted"]["detail"])

    def test_the_shipped_deck_ignores_the_switch_and_the_sibling_lacks_the_rules(self):
        shipped = report("drc_pdk_shipped_planted")
        self.assertEqual((RUNS["drc_pdk_shipped_planted"]["status"], shipped["violation_count"]), ("coverage_unknown", 0))
        self.assertEqual(RUNS["drc_pdk_shipped_planted"]["thick_oxide_declared"], [])
        self.assertEqual(shipped["provenance"]["deck"]["options"], {"beol": "true", "feol": "true", "offgrid": "true"})
        self.assertIn("which this deck does not read", RUNS["drc_pdk_shipped_planted"]["switches"])

        mr, sibling = RUNS["drc_pdk_mr_planted"], report("drc_pdk_mr_planted")
        self.assertEqual((mr["status"], mr["violation_count"]), ("coverage_unknown", 0))
        self.assertEqual(mr["thick_oxide_declared"], ["hvi.1", "hvi.2a"])
        self.assertEqual(mr["thick_oxide_caught"], [])
        self.assertEqual(sibling["provenance"]["deck"]["options"], {"beol": "true", "feol": "true", "offgrid": "true"})
        self.assertEqual(sibling["provenance"]["deck"]["name"], pdk.SIBLING_DECK)
        self.assertIn("which selects this deck", mr["switches"])
        self.assertEqual([w["category"] for w in mr["warnings"]], ["deck_globals_not_supplied"])
        self.assertIn("[seal, thr]", mr["warnings"][0]["text"])
        self.assertEqual(sibling["warnings"][0]["text"], mr["warnings"][0]["text"])
        self.assertTrue(all(not RUNS[name]["warnings"] for name in RUNS if name != "drc_pdk_mr_planted"), "only the sibling run warned")
        self.assertIn("klt warned on `sky130A_mr.drc`", (RECORD_DIR / "findings.md").read_text(encoding="utf-8"))

    def test_every_untranscribed_rule_is_accounted_for(self):
        coverage = RECORD["rule_coverage"]
        rows = coverage["rows"]
        self.assertEqual([row["rule"] for row in rows], RULES)
        declared = {kind: set(RUNS[name]["thick_oxide_declared"]) for kind, name in pdk.DECLARING_RUNS.items()}
        for row in rows:
            self.assertEqual(row["declared_by"], [kind for kind in pdk.DECLARING_RUNS if row["rule"] in declared[kind]])
        self.assertEqual(coverage["checked_by_neither"], ["hv.poly.6"])
        self.assertEqual(coverage["only_in_sibling"], ["hvi.2a"])
        self.assertEqual(coverage["proven_to_execute"], [PLANTED_RULE])
        by_rule = {row["rule"]: row for row in rows}
        self.assertIsNone(by_rule["hv.poly.6"][f"{pdk.SOURCE_DECK}_line"])
        self.assertEqual(by_rule["hv.poly.6"]["note"], f"commented out in {pdk.SOURCE_DECK} at line 802")
        self.assertEqual(by_rule["hvi.2a"]["declared_by"], ["pdk_mr"])
        self.assertIn("only sky130A_mr.drc declares it", by_rule["hvi.2a"]["note"])
        self.assertEqual(by_rule["hvi.1"]["declared_by"], ["pdk_feol", "pdk_mr"])
        self.assertEqual(by_rule["hvdifftap.14"][f"{pdk.SOURCE_DECK}_line"], DECK["thick_oxide_rules_declared"]["hvdifftap.14"])
        self.assertEqual({row["rule"] for row in rows if row["declared_by"] == ["pdk_feol"]}, set(THE_28) - {"hvi.1"})

    def test_the_record_says_a_declared_rule_is_not_a_faithful_one(self):
        caveat = DECK["declared_is_not_faithful"]
        self.assertEqual(caveat["rule"], "hvpoly.13")
        self.assertEqual(caveat["line"], DECK["thick_oxide_rules_declared"]["hvpoly.13"])
        self.assertIn('output("hvpoly.13", "hvpoly.13: min. hvi gate length : 0.5um")', caveat["source"])
        self.assertIn(".space(0.35, euclidian)", caveat["source"])
        findings = (RECORD_DIR / "findings.md").read_text(encoding="utf-8")
        self.assertIn("is not proof the rule is faithful to the DRM", findings)
        self.assertIn(caveat["source"], findings)
        self.assertIn(f"Checked by no deck here: `hv.poly.6`.", findings)
        self.assertIn("Only in `sky130A_mr.drc`: `hvi.2a`.", findings)
        self.assertIn(f"+{DECK['derived']['change']['to']}", findings)
        self.assertIn(f"-{DECK['derived']['change']['from']}", findings)
        self.assertIn(f"`{DECK['source']['sha256']}`", findings)
        self.assertIn(f"`{DECK['derived']['sha256']}`", findings)


class TestDeckReading(unittest.TestCase):
    def test_declared_rules_ignores_comment_lines_and_keeps_line_numbers(self):
        text = 'a.output("x.1", "one")\n\n# b.output("x.2", "commented")\n  # indented comment\nc.output(\n    "x.3",\n    "three")\n'
        stripped = pdk.without_comment_lines(text)
        self.assertEqual(stripped.count("\n"), text.count("\n"))
        self.assertEqual(pdk.declared_rules(text), {"x.1": 1, "x.2": 3, "x.3": 5})
        self.assertEqual(pdk.declared_rules(stripped), {"x.1": 1, "x.3": 5})
        self.assertEqual(pdk.declared_rules("# only a comment\n"), {})

    def test_thick_oxide_names_the_rules_flagged(self):
        self.assertEqual(pdk.thick_oxide([{"rule": "hvi.1"}, {"rule": "diff.1"}, "junk"], ("hvi.1", "hvi.2")), ["hvi.1"])
        self.assertEqual(pdk.thick_oxide(None, ("hvi.1",)), [])
        self.assertEqual(pdk.thick_oxide([], ()), [])

    def test_switches_text_names_what_was_passed_and_what_the_deck_assigns(self):
        deck = {"switches": {"FEOL": "true", "BEOL": "true", "OFFGRID": "true"}}
        self.assertEqual(pdk.switches_text("pdk_feol", {}, deck), "FEOL = true, BEOL = true, OFFGRID = true (constants in the deck as run)")
        self.assertEqual(pdk.switches_text("curated", {}, deck), "n/a (curated deck)")
        no_options = {"provenance": {"deck": {"name": "sky130A.lydrc"}}}
        self.assertEqual(pdk.switches_text("pdk_shipped", no_options, deck), "--deck-var feol, beol, offgrid = true, which this deck does not read")
        self.assertIn('klt recorded options {"feol": "true"}', pdk.switches_text("pdk_mr", {"provenance": {"deck": {"options": {"feol": "true"}}}}, deck))

    def test_gds_reals(self):
        for value, hex_bytes in (
            (0.0, "0000000000000000"),
            (1e-3, "3e4189374bc6a7f0"),
            (1e-9, "3944b82fa09b5a54"),
            (1.0, "4110000000000000"),
            (-1.0, "c110000000000000"),
            (15.0, "41f0000000000000"),
        ):
            with self.subTest(value=value):
                self.assertEqual(pdk._gds_real(value), bytes.fromhex(hex_bytes))

    def test_gds_with_boxes_scales_coordinates_by_the_database_unit(self):
        boxes = ((1, 0, 0.0, 0.0, 0.5, 0.25),)
        one_nm = gds_records(pdk.gds_with_boxes("c", boxes))
        half_nm = gds_records(pdk.gds_with_boxes("c", boxes, dbu_m=5e-10))
        self.assertEqual([rectype for rectype, _, _ in one_nm], [0x00, 0x01, 0x02, 0x03, 0x05, 0x06, 0x08, 0x0D, 0x0E, 0x10, 0x11, 0x07, 0x04])
        self.assertEqual(struct.unpack(">10i", one_nm[9][2]), (0, 0, 500, 0, 500, 250, 0, 250, 0, 0))
        self.assertEqual(struct.unpack(">10i", half_nm[9][2]), (0, 0, 1000, 0, 1000, 500, 0, 500, 0, 0))
        self.assertEqual(one_nm[0][2], half_nm[0][2])
        self.assertNotEqual(one_nm[3][2], half_nm[3][2])
        self.assertEqual(pdk.gds_with_boxes("c", boxes), pdk.gds_with_boxes("c", boxes))


if __name__ == "__main__":
    unittest.main()
