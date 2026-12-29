"""The committed power-switch tile/array record, read without ``klt``.

Re-derives the gates of ``layout/powerstage/run_powerstage.py`` from the raw
reports beside the record, checks the record's arithmetic, and checks the
drawn widths against the netlist. The solver's known-answer cases run only
where numpy and scipy are installed.
"""

from __future__ import annotations

import gzip
import json
import sys
import unittest
from pathlib import Path

LAYOUT_DIR = Path(__file__).resolve().parents[1]
POWER = LAYOUT_DIR / "powerstage"
sys.path[:0] = [str(POWER), str(LAYOUT_DIR), str(LAYOUT_DIR / "smoke")]

import geometry as geo
import run_powerstage as runner

WORK = POWER / "reports" / (POWER / "reports" / "LATEST").read_text().strip()
RECORD = json.loads((WORK / "record.json").read_text())
LAYOUTS = [f"{key}_{level}" for key in geo.DEVICES for level in ("tile", "array")]


def load(name: str) -> dict:
    path = WORK / f"{name}.json"
    if path.is_file():
        return json.loads(path.read_text())
    return json.loads(gzip.decompress(Path(f"{path}.gz").read_bytes()))


class RecordTest(unittest.TestCase):
    def test_every_verdict_passes(self):
        self.assertEqual(RECORD["status"], "pass")
        self.assertEqual({v["status"] for v in RECORD["verdicts"]}, {"pass"})

    def test_drc_gates_from_raw_reports(self):
        for top in LAYOUTS:
            self.assertEqual(runner.curated_problems(load(f"drc.{top}"), top), [], top)
            self.assertEqual(runner.pdk_problems(load(f"drc.pdk.{top}")), [], top)
        planted = load("drc.pdk.planted")
        self.assertEqual([v["rule"] for v in planted["violations"]], ["hvdifftap.14"])

    def test_lvs_match_and_planted_faults_from_raw_reports(self):
        cards = runner.netlist_cards(runner.NETLIST.read_text())
        for key, spec in geo.DEVICES.items():
            for level in ("tile", "array"):
                top = f"{key}_{level}"
                fingers = geo.NF_TILE * (1 if level == "tile" else spec["cols"] * spec["rows"])
                expected = runner.references(top, cards[spec["reference_card"]], fingers)
                self.assertEqual(len(expected), 5)
                for name, (status, text) in expected.items():
                    stem = f"lvs.{top}.{name}"
                    self.assertEqual(runner.lvs_gate(load(stem), status), [], stem)
                    self.assertEqual((WORK / f"{stem}.reference.spice").read_text(), text, stem)

    def test_gates_refuse_planted_reports(self):
        self.assertTrue(runner.curated_problems({**load("drc.hs_tile"), "violation_count": 1}, "hs_tile"))
        self.assertTrue(runner.pdk_problems({"status": "violations", "violation_count": 1}))
        self.assertTrue(runner.lvs_gate(load("lvs.hs_tile.match"), "mismatch"))

    def test_resistance_parts_add_up(self):
        for key, levels in RECORD["results"].items():
            for level, meshes in levels.items():
                for solve in meshes.values():
                    self.assertAlmostEqual(sum(solve["parts_ohm"].values()) / solve["total_ohm"], 1, 6)
                    self.assertAlmostEqual(
                        (solve["device_ohm"] + solve["metal_ohm"]) / solve["total_ohm"], 1, 9)
                    self.assertGreater(solve["device_ohm"], solve["ideal_channel_ohm"])

    def test_unshipped_limits_are_reported_unchecked(self):
        for levels in RECORD["em"].values():
            for rows in levels.values():
                for row in rows:
                    if row["layer"] in ("li1", "licon"):
                        self.assertTrue(row["verdict"].startswith("unchecked"), row)


class GeometryTest(unittest.TestCase):
    def test_drawn_width_matches_the_netlist(self):
        cards = runner.netlist_cards(runner.NETLIST.read_text())
        for spec in geo.DEVICES.values():
            array = geo.array(geo.Tile(spec["flavor"], geo.NF_TILE), spec["cols"], spec["rows"])
            card = cards[spec["reference_card"]]
            gates = [r for r in array.tile_cell.rects if r.layer == "poly"]
            self.assertEqual({r.x1 - r.x0 for r in gates}, {round(card["l"] * 1000)})
            total = len(gates) * spec["cols"] * spec["rows"] * geo.W_FINGER / 1000
            self.assertEqual(total, card["total_w_um"])


class SolverTest(unittest.TestCase):
    def test_known_answers(self):
        try:
            import network
        except ImportError:
            self.skipTest("numpy / scipy not installed")
        for case in network.self_checks():
            self.assertLess(case["relative_error"], 1e-4, case["name"])


if __name__ == "__main__":
    unittest.main()
