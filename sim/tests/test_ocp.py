"""Current-limit bench (sim/ocp): netlist screen, planted edit and excursions."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(SIM / "ocp"))

import merge  # noqa: E402
import ocp_record  # noqa: E402
import run_ocp  # noqa: E402
from harness.report import INCOMPLETE_MARKER  # noqa: E402

FIRST = run_ocp.EXPERIMENT / "corners" / "20261229-134016-b1824ec"


class OcpBenchTest(unittest.TestCase):
    def test_committed_netlists_use_only_5v_devices(self):
        ocp, hb = run_ocp.load_netlists()
        flavors = {d["flavor"] for d in ocp[1] + hb[1]}
        self.assertEqual(flavors, set(run_ocp.WINDOWS))

    def test_low_voltage_device_is_refused(self):
        with self.assertRaises(SystemExit):
            run_ocp.parse_subckt("XM d g s b sky130_fd_pr__nfet_01v8 L=1 W=1\n")

    def test_planted_edit_changes_only_the_sense_finger(self):
        text = run_ocp.OCP_NETLIST.read_text()
        diff = [(a, b) for a, b in zip(text.splitlines(), run_ocp.planted_ocp(text).splitlines()) if a != b]
        self.assertEqual(len(diff), 1)
        self.assertTrue(diff[0][0].startswith("XSENSE "))
        self.assertTrue(diff[0][1].endswith(" m=2"))

    def test_excursion_is_signed(self):
        base = "s__xo_st__xsense__vds__"
        inside = {base + "min": -1.0, base + "max": 0.0, base + "tlim": 0.0}
        self.assertEqual(run_ocp.excursions(inside, 3.3), [])
        reverse = {base + "min": -1.0, base + "max": 0.5, base + "tlim": 1e-9}
        (found,) = run_ocp.excursions(reverse, 3.3)
        self.assertEqual((found["run"], found["pair"], found["max_v"]), ("static", "vds", 0.5))

    def test_excursion_within_10mv_of_a_limit_is_listed(self):
        base = "s__xo_nrm__xsense__vds__"
        (found,) = run_ocp.excursions({base + "min": -11.005, base + "max": 0.0, base + "tout": 0.0}, 5.5)
        self.assertTrue(found["marginal"])
        self.assertIsNone(found["time_outside_s"])

    def test_sw_out_of_window_aggregates(self):
        found = run_ocp.excursions({"s__nrm__swmin": -1.01}, 3.3)
        point = {"corner": "tt", "temp": 27.0, "vin": 3.3, "excursions": found}
        (worst,) = ocp_record.aggregate_excursions([point])
        self.assertEqual((worst["inst"], worst["min_v"], worst["max_time_outside_s"]), ("nrm", -1.01, None))

    def test_standing_current_has_its_own_probe(self):
        ocp, hb = run_ocp.load_netlists()
        deck = run_ocp.point_deck("tt", 27.0, 3.3, ("a", "b"), ocp, hb)
        self.assertIn("m_i_q_st FIND i(viq)", deck)
        on_probe = [line.split()[0] for line in deck.splitlines() if "vina_st" in line.split()]
        self.assertEqual(on_probe, ["Viq", "Ir_st", "Ib_st", "Xo_st"])

    def test_off_pin_simulator_is_not_publishable(self):
        reports, logs = merge.load_record(FIRST)
        pins = run_ocp.toolchain_mod.load_pins(run_ocp.SIM_DIR)
        ocp_record.check_simulator(reports, [logs], pins)  # killed units are ignored
        for unit in reports["points"]["units"]:
            if unit["id"] == "pt-tt_27c_3p3v":
                unit["engine_version"] = "46"
        with self.assertRaises(SystemExit):
            ocp_record.check_simulator(reports, [logs], pins)

    def test_requested_draws_come_from_submitted_decks(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for tag, count in (("ocp", 7), ("mc", 3)):
                deck = run_ocp.mc_deck("tt", 27.0, 3.3, ("half_bridge_mm.spice", "ocp.spice"), count, 1000)
                (work / f"{tag}.spice").write_text(deck)
                request = {"decks": [{"id": "mc-tt_27c_3p3v", "deck": f"{tag}.spice"}]}
                (work / f"{tag}.request.json").write_text(json.dumps(request))
                self.assertEqual(merge.requested_draws(work, tag), count)

    def test_klt_version_preserves_successful_output(self):
        with mock.patch.object(ocp_record.subprocess, "check_output", return_value="klt 0.10.10\n"):
            self.assertEqual(ocp_record._klt_version(), "klt 0.10.10")

    def test_reprocessing_without_a_nominal_keeps_other_points(self):
        load = merge.load_record

        def without_nominal(bundle):
            reports, logs = load(bundle)
            logs["pt-tt_27c_3p3v"].update(status="error", log="")
            return reports, logs

        with tempfile.TemporaryDirectory() as tmp:
            experiment = Path(tmp)
            (experiment / "records").mkdir()
            for name in ("run_ocp.py", "ocp_record.py", "supplement.py", "merge.py"):
                (experiment / name).write_text("")
            (experiment / "corners").mkdir()
            (experiment / "corners" / FIRST.name).symlink_to(FIRST)
            with mock.patch.dict(os.environ, PATH=tmp), \
                    mock.patch.object(run_ocp, "EXPERIMENT", experiment), \
                    mock.patch.object(merge, "load_record", without_nominal):
                rid = merge.from_record(FIRST.name)
            self.assertNotEqual(rid, FIRST.name)
            bundle = experiment / "corners" / rid
            self.assertFalse((bundle / INCOMPLETE_MARKER).exists())
            self.assertEqual((experiment / "records" / "LATEST").read_text().strip(), rid)
            self.assertIn("klt on the record-writing host: `unknown`",
                          (experiment / "records" / f"{rid}.md").read_text())
            text = (bundle / "results.json").read_text()
            data = json.loads(text, parse_constant=self.fail)  # no NaN tokens
            self.assertEqual(data["klt"], "unknown")
            self.assertEqual(data["supersedes"], FIRST.name)
            self.assertEqual(sum(p["static"]["i_trip_a"] is not None for p in data["points"]), 31)
            self.assertIsNone(data["planted"][0]["predicted_a"])


if __name__ == "__main__":
    unittest.main()
