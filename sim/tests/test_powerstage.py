"""Hermetic unit tests for harness/powerstage.py: the design netlist as the
DUT, the bench manifest, the gate-charge integral and its sign convention,
the stress grading with its negative controls, and the DR-0001 comparison.

No PDK and no ngspice: the waveform columns are synthetic. The two tests
that need klt, xschem and the pinned PDK (the committed netlist against its
schematic, and the drift negative control) skip themselves, with the reason
printed, when any is missing.

Run: python3 -m unittest discover -s sim/tests -t sim/tests
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import buck, powerstage, stressmeas

PARAMS = powerstage.load_bench().params
VIN = 3.3
VDRV = powerstage.vdrv_at(VIN, PARAMS)
EDGE, TPER, MARGIN = PARAMS["t_edge"], PARAMS["tper"], PARAMS["t_margin"]


def gate_ramp(t: float, start: float, v0: float, v1: float) -> float:
    """A trapezoid edge from v0 to v1 starting at ``start`` over ``EDGE``."""
    if t <= start:
        return v0
    if t >= start + EDGE:
        return v1
    return v0 + (v1 - v0) * (t - start) / EDGE


def synthetic_wave(q_hs_pc=150.0, q_ls_pc=50.0, ls_swing_v=None, t_step=0.025e-9):
    """Columns for every name in ``powerstage.WAVE_NAMES``: the committed
    stimulus (two periods of the bench's PWL) with ideal capacitive gates, so
    each edge carries exactly ``q_*_pc`` through its own driver in the sign
    the bench defines, and no current otherwise. ``ls_swing_v`` overrides the
    LS gate's on level (the planted overvoltage). The SW node follows the
    commanded state: the HS on level is VIN less a 50 mV drop, the LS on level
    +50 mV, the dead time a diode drop below ground."""
    vdrv = VDRV if ls_swing_v is None else ls_swing_v
    t = [k * t_step for k in range(int(PARAMS["t_stop"] / t_step) + 1)]
    cols = {name: [] for name in WAVE_NAMES if name != "t"}
    cols["t"] = t
    for x in t:
        phase = x % TPER
        gh = gate_ramp(phase, PARAMS["t_hs_on"], 0.0, -VDRV) if phase >= PARAMS["t_hs_on"] else (
            gate_ramp(phase, PARAMS["t_hs_off"], -VDRV, 0.0) if phase >= PARAMS["t_hs_off"] else 0.0)
        if phase < PARAMS["t_ls_off"]:
            gl = gate_ramp(phase, PARAMS["t_ls_on"], 0.0, vdrv)
        else:
            gl = gate_ramp(phase, PARAMS["t_ls_off"], vdrv, 0.0)
        hs_on, ls_on = gh < -VDRV / 2, gl > vdrv / 2
        sw = (VIN - 0.05) if hs_on else (0.05 if ls_on else -0.674)
        cols["v(sw)"].append(sw)
        cols["v(gh)"].append(VIN + gh)
        cols["v(gl)"].append(gl)
        cols["v(vin)"].append(VIN)
        cols["v(vss)"].append(0.0)
        # Driver currents: C * dV/dt, C from the charge and the swing.
        c_hs, c_ls = q_hs_pc * 1e-12 / VDRV, q_ls_pc * 1e-12 / vdrv
        dgh, dgl = _rates(phase)
        cols["i(gh)"].append(-c_hs * dgh)
        cols["i(gl)"].append(-c_ls * dgl)
        cols["i(vin)"].append(-0.25 if hs_on else 0.0)
        cols["i(vss)"].append(-0.25 if ls_on else 0.0)
    return cols


WAVE_NAMES = powerstage.WAVE_NAMES


def _rates(phase):
    def rate(start, lo, hi):
        if start <= phase < start + EDGE:
            return (hi - lo) / EDGE
        return 0.0
    dgh = rate(PARAMS["t_hs_on"], 0.0, -VDRV) + rate(PARAMS["t_hs_off"], -VDRV, 0.0)
    dgl = rate(PARAMS["t_ls_on"], 0.0, VDRV) + rate(PARAMS["t_ls_off"], VDRV, 0.0)
    return dgh, dgl


def make_op(id_hs=0.218, id_ls=0.232, vin=VIN, vdrv=VDRV):
    """The operating-point scalars the deck prints, at ``vin`` with the bench
    biases: the static HS-on instance at VIN - 50 mV, the LS-on at +50 mV."""
    op = {"id_hs_a": id_hs, "id_ls_a": id_ls,
          "v_vin_dc_hs": vin, "v_sw_dc_hs": vin - 0.05, "v_gh_dc_hs": vin - vdrv,
          "v_gl_dc_hs": 0.0, "v_vss_dc_hs": 0.0,
          "v_vin_dc_ls": vin, "v_sw_dc_ls": 0.05, "v_gh_dc_ls": vin, "v_gl_dc_ls": vdrv,
          "v_vss_dc_ls": 0.0,
          "vsw_ngspice_mean_v": 0.0, "vgl_ngspice_mean_v": 0.0}
    return op


def point(vin=VIN):
    from harness.corners import Corner, PvtPoint
    return PvtPoint(Corner("tt", ("tt",)), 27.0, vin)


class DesignGeometryTest(unittest.TestCase):
    def test_committed_netlist_is_the_sizing_of_dr0001(self):
        geo = powerstage.design_geometry()
        self.assertEqual(geo["hs"]["model"], "sky130_fd_pr__pfet_g5v0d10v5")
        self.assertEqual(geo["ls"]["model"], "sky130_fd_pr__nfet_g5v0d10v5")
        for tag, total in (("hs", 30000.0), ("ls", 10000.0)):
            g = geo[tag]
            self.assertEqual(g["l_um"], 0.5)
            self.assertAlmostEqual(g["finger_um"] * g["nf"] * g["m"], total)
            self.assertEqual(g["nodes"]["s"], g["nodes"]["b"], "bulk must be source-tied")
        self.assertEqual(geo["hs"]["nodes"], {"d": "SW", "g": "HG", "s": "VIN", "b": "VIN"})
        self.assertEqual(geo["ls"]["nodes"], {"d": "SW", "g": "LG", "s": "VGND", "b": "VGND"})
        # A port named gnd would be folded onto the global ground by ngspice.
        self.assertNotIn("GND", [p.upper() for p in geo["hs"]["subckt_ports"]])

    def test_forbidden_instance_parameters_are_refused_by_name(self):
        text = powerstage.DESIGN_NETLIST.read_text()
        for bad in ("nrd=1e-3", "ad=0.26", "ps=2.0"):
            with self.subTest(bad=bad):
                changed = text.replace("m=300", f"m=300 {bad}")
                with self.assertRaisesRegex(powerstage.BenchError, bad.split("=")[0]):
                    powerstage.design_geometry(changed)

    def test_missing_switch_or_untied_bulk_is_refused(self):
        text = powerstage.DESIGN_NETLIST.read_text()
        with self.assertRaises(powerstage.BenchError):
            powerstage.design_geometry("\n".join(l for l in text.splitlines() if not l.startswith("XLS")))
        with self.assertRaisesRegex(powerstage.BenchError, "bulk"):
            powerstage.design_geometry(text.replace("XLS SW LG VGND VGND", "XLS SW LG VGND VB"))

    def test_bare_parameter_raises_the_bench_error(self):
        text = powerstage.DESIGN_NETLIST.read_text().replace("m=300", "m=300 bare")
        with self.assertRaisesRegex(powerstage.BenchError, "^device parameter 'bare' is not name=value$"):
            powerstage.design_geometry(text)


class BenchTest(unittest.TestCase):
    def test_manifest_loads_as_a_characterization_with_gear(self):
        tb = powerstage.load_bench()
        self.assertTrue(tb.evidence.is_characterization)
        self.assertIn("method=gear", tb.options)
        self.assertEqual(tb.nominal_supply_v, 5.0)
        self.assertEqual(tb.supply_tolerance, 0.0)
        self.assertEqual(set(tb.corners), {"mos"})
        names = {a.split()[1] for a in tb.analyses if a.startswith("let m_")}
        for required in ("m_id_hs_a", "m_id_ls_a", "m_v_sw_dc_hs", "m_v_gl_dc_ls", "m_v_vin_dc_ls"):
            self.assertIn(required, names)
        self.assertIn(f"tran {PARAMS['t_step'] * 1e9:g}n {PARAMS['t_stop'] * 1e9:g}n 0 {PARAMS['t_step'] * 1e9:g}n",
                      tb.analyses)
        self.assertTrue(tb.analyses[-1].startswith(f"wrdata {powerstage.WAVE_FILENAME} "))
        for _, vector in powerstage.WAVE_VECTORS:
            self.assertIn(vector, tb.analyses[-1])
        self.assertEqual(len(powerstage.WAVE_VECTORS), 9)

    def test_vdrv_is_capped_at_five_volts_and_never_below_the_input(self):
        self.assertEqual([powerstage.vdrv_at(v, PARAMS) for v in (3.0, 3.3, 5.0, 5.5)], [3.0, 3.3, 5.0, 5.0])
        self.assertEqual(PARAMS["vdrv_max"], 5.0)
        self.assertEqual(PARAMS["plant_v"], 0.0)

    def test_windows_bracket_each_edge_and_miss_the_next(self):
        windows = powerstage.edge_windows(PARAMS)
        self.assertEqual(len(windows), 8)
        for w in windows:
            start = PARAMS[f"t_{w['edge']}"] + w["period"] * TPER
            self.assertEqual(w["t_start_s"], start - MARGIN)
            self.assertEqual(w["t_end_s"], start + EDGE + MARGIN)
        starts = sorted((PARAMS[f"t_{e}"], e) for e in powerstage.EDGES)
        for (a, _), (b, _) in zip(starts, starts[1:]):
            self.assertGreaterEqual(b - (a + EDGE), 2 * MARGIN, "a window would see the next edge")

    def test_grid_is_the_sixty_point_c_full(self):
        points = buck.build_pvt_grid(buck.PROCESS_CORNERS)
        self.assertEqual(len(points), 60)
        quick = buck._grid(buck.resolve_corners(list(buck.PROCESS_CORNERS)), powerstage.QUICK_SUBSET)
        self.assertEqual({(p.corner.name, p.temp_c, p.vdd) for p in quick},
                         {("tt", 27.0, 3.3), ("ss", 125.0, 3.0), ("ff", -40.0, 5.5)})


class GateChargeTest(unittest.TestCase):
    def test_each_driver_carries_its_own_charge_in_the_on_polarity(self):
        data = synthetic_wave(q_hs_pc=150.0, q_ls_pc=50.0)
        q = powerstage.gate_charges(data, PARAMS)
        for period in (0, 1):
            self.assertAlmostEqual(q["by_window"]["hs_on"][period]["hs"] * 1e12, 150.0, delta=1.0)
            self.assertAlmostEqual(q["by_window"]["hs_off"][period]["hs"] * 1e12, -150.0, delta=1.0)
            self.assertAlmostEqual(q["by_window"]["ls_on"][period]["ls"] * 1e12, 50.0, delta=0.4)
            self.assertAlmostEqual(q["by_window"]["ls_off"][period]["ls"] * 1e12, -50.0, delta=0.4)
            for other in ("ls_on", "ls_off"):
                self.assertAlmostEqual(q["by_window"][other][period]["hs"], 0.0, places=20)
            for other in ("hs_on", "hs_off"):
                self.assertAlmostEqual(q["by_window"][other][period]["ls"], 0.0, places=20)
            self.assertLess(abs(q["period_gate_residual_pc"][period]["hs"]), 1e-6)
            self.assertLess(abs(q["period_gate_residual_pc"][period]["ls"]), 1e-6)  # on and off edges carry equal charge

    def test_sign_convention_follows_the_driver_reference(self):
        data = synthetic_wave()
        # The HS driver is Vgh gh vin: i(Vgh) is positive while the gate falls.
        t = data["t"]
        k = t.index(next(x for x in t if PARAMS["t_hs_on"] + 0.4 * EDGE < x < PARAMS["t_hs_on"] + 0.6 * EDGE))
        self.assertGreater(data["i(gh)"][k], 0.0)
        self.assertGreater(powerstage.SWITCHES["hs"]["sign"] * data["i(gh)"][k], 0.0)
        k = t.index(next(x for x in t if PARAMS["t_ls_on"] + 0.4 * EDGE < x < PARAMS["t_ls_on"] + 0.6 * EDGE))
        self.assertLess(data["i(gl)"][k], 0.0)
        self.assertGreater(powerstage.SWITCHES["ls"]["sign"] * data["i(gl)"][k], 0.0)

    def test_window_integral_is_the_trapezoid_rule(self):
        t = [0.0, 1e-9, 2e-9, 3e-9]
        self.assertAlmostEqual(powerstage.window_integral(t, [0.0, 1.0, 1.0, 0.0], 0.0, 3e-9), 2e-9)


class StressAndMeasureTest(unittest.TestCase):
    def setUp(self):
        self.limits = powerstage.stress_rows(buck.load_limits())
        self.tb = powerstage.load_bench()

    def test_limit_rows_cover_six_devices_and_the_drive_cap(self):
        rows = self.limits
        for device in ("hs", "dchs_hs", "dcls_hs", "ls", "dchs_ls", "dcls_ls"):
            for term in ("vgs", "vgd", "vds"):
                self.assertEqual(rows[f"{device}_{term}_max_v"]["max"], 5.5 if term != "vds" else 11.0)
        for device in ("hs", "dchs_hs", "dcls_hs", "ls", "dchs_ls", "dcls_ls"):
            self.assertEqual(rows[f"{device}_gate_swing_v"], {"max": 5.0})

    def test_a_clean_point_passes_with_its_known_answer(self):
        data = synthetic_wave()
        data["v(sw)"] = [v for v in data["v(sw)"]]
        op = make_op()
        op["vsw_ngspice_mean_v"] = sum(data["v(sw)"]) / len(data["v(sw)"])
        res = powerstage.measure_point(point(), op, data, PARAMS, self.limits)
        self.assertEqual(res["status"], "ok", res["reason"])
        self.assertTrue(res["pass"], [n for n, c in res["checks"].items() if not c["pass"]])
        m = res["measurements"]
        self.assertAlmostEqual(m["ron_hs_ohm"], 0.05 / 0.218)
        self.assertAlmostEqual(m["ron_ls_ohm"], 0.05 / 0.232)
        self.assertAlmostEqual(m["ronw_hs_ohm_um"], m["ron_hs_ohm"] * 30000.0)
        self.assertAlmostEqual(m["q_hs_on_pc"], 150.0, delta=1.0)
        self.assertAlmostEqual(m["q_ls_off_pc"], 50.0, delta=0.4)
        self.assertAlmostEqual(m["hs_vgs_max_v"], VDRV)
        self.assertAlmostEqual(m["hs_vgd_max_v"], VIN + 0.674)
        self.assertAlmostEqual(m["ls_vds_max_v"], VIN - 0.05)
        self.assertAlmostEqual(m["dchs_hs_vgs_max_v"], VDRV)
        self.assertAlmostEqual(m["dchs_ls_vds_max_v"], VIN - 0.05)
        self.assertEqual(res["detail"]["vdrv_v"], VDRV)

    def test_planted_overvoltage_names_the_device_and_terminal(self):
        data = synthetic_wave(ls_swing_v=5.8)
        op = make_op(vdrv=5.8)
        res = powerstage.measure_point(point(5.5), op, data, PARAMS, self.limits)
        failed = {n: c for n, c in res["checks"].items() if not c["pass"]}
        self.assertIn("ls_vgs_max_v", failed)
        self.assertIn("ls_vgd_max_v", failed)
        self.assertIn("ls_gate_swing_v", failed)
        self.assertNotIn("hs_vgs_max_v", failed)
        self.assertAlmostEqual(failed["ls_vgs_max_v"]["value"], 5.8)
        self.assertIn("above max 5", failed["ls_gate_swing_v"]["reason"])
        self.assertFalse(res["pass"])

    def test_dead_time_undershoot_fails_the_hs_gate_drain_screen_at_high_vin(self):
        for vin, ok in ((3.3, True), (5.0, False), (5.5, False)):
            with self.subTest(vin=vin):
                op = make_op(vin=vin, vdrv=powerstage.vdrv_at(vin, PARAMS))
                data = synthetic_wave()
                for name in ("v(vin)", "v(gh)"):
                    data[name] = [v + (vin - VIN) for v in data[name]]
                data["v(sw)"] = [v + (vin - VIN) if v > 1.0 else v for v in data["v(sw)"]]
                op["vsw_ngspice_mean_v"] = sum(data["v(sw)"]) / len(data["v(sw)"])
                res = powerstage.measure_point(point(vin), op, data, PARAMS, self.limits)
                failed = {n for n, c in res["checks"].items() if not c["pass"]}
                self.assertEqual("hs_vgd_max_v" in failed, not ok, failed)
                if not ok:
                    self.assertEqual(failed, {"hs_vgd_max_v"}, failed)
                self.assertTrue(res["checks"]["hs_gate_swing_v"]["pass"])
                self.assertTrue(res["checks"]["ls_gate_swing_v"]["pass"])

    def test_without_a_waveform_the_point_fails_and_reports_its_resistance(self):
        res = powerstage.measure_point(point(), make_op(), None, PARAMS, self.limits)
        self.assertEqual(res["status"], "error")
        self.assertIsNone(res["measurements"]["q_hs_on_pc"])
        self.assertIsNotNone(res["measurements"]["ron_hs_ohm"])
        self.assertFalse(res["pass"])

    def test_a_waveform_that_disagrees_with_the_simulator_fails(self):
        data = synthetic_wave()
        op = make_op()
        res = powerstage.measure_point(point(), op, data, PARAMS, self.limits)
        self.assertFalse(res["checks"]["waveform_vsw_mean_err_v"]["pass"])


class Dr0001ComparisonTest(unittest.TestCase):
    def test_signed_difference_and_worst_transition_retained(self):
        res = [{"point": {"corner": "tt", "temp_c": 27.0, "vdd": 3.3}, "status": "ok", "measurements": {
            "ron_hs_ohm": 0.2294, "ron_ls_ohm": 0.2156, "ronw_hs_ohm_um": 6882.0, "ronw_ls_ohm_um": 2156.0,
            "q_hs_on_pc": 150.0, "q_hs_off_pc": 156.3, "q_ls_on_pc": 49.3, "q_ls_off_pc": 49.3}}]
        rows = powerstage.compare_dr0001(res)
        by = {(r["switch"], r["quantity"]): r for r in rows if r["corner"] == "tt"}
        self.assertAlmostEqual(by[("hs", "ron_ohm")]["pct_diff"], 100 * (0.2294 - 0.23) / 0.23)
        self.assertAlmostEqual(by[("hs", "qg_pc")]["measured"], 156.3)
        self.assertAlmostEqual(by[("hs", "qg_pc")]["pct_diff"], 100 * (156.3 - 200.0) / 200.0)
        self.assertAlmostEqual(by[("ls", "qg_pc")]["measured"], 49.3)
        self.assertNotIn(("hs", "qg_pc"), {(r["switch"], r["quantity"]) for r in rows
                                          if r["corner"] == "ss"})
        missing = [r for r in rows if r["corner"] == "ss"]
        self.assertTrue(all(r["pct_diff"] is None for r in missing))


class FleetSubmissionTest(unittest.TestCase):
    """The shared `klt sim` transport, with the subprocess stubbed."""

    def submit(self, code, stdout, on_stderr=None):
        proc = subprocess.CompletedProcess([], code, stdout, "x" * 5000 + "boom")
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(powerstage.subprocess, "run", return_value=proc) as run:
            root = Path(tmp)
            try:
                return powerstage.submit_klt_sim([{"id": "a"}], "sky130A", root / "r.json", root / "out",
                                                 root / "report.json", 600, KeyError, on_stderr)
            finally:
                self.request = json.loads((root / "r.json").read_text())
                self.argv = run.call_args.args[0]

    def test_exits_with_a_report_return_it(self):
        for code in (0, 3, 4):
            self.assertEqual(self.submit(code, '{"units": []}'), {"units": []})
        self.assertIs(self.request["options"]["require_pdk_match"], True)
        self.assertEqual(self.request["batch"], {"capacity_wait_s": 600})
        self.assertEqual(self.argv[self.argv.index("--wait-for-capacity") + 1], "600")

    def test_other_exits_raise_the_bench_error_after_the_callback(self):
        seen = []
        with self.assertRaises(KeyError) as caught:
            self.submit(1, "", seen.append)
        self.assertIn("klt sim exited 1 without a report", str(caught.exception))
        self.assertIn("boom", str(caught.exception))
        self.assertLess(len(str(caught.exception)), 4200)
        self.assertEqual(len(seen), 1)


class CommittedNetlistTest(unittest.TestCase):
    """The staleness gate of the committed netlist: `klt netlist --check`."""

    def setUp(self):
        self.klt = shutil.which("klt")
        self.xschem = shutil.which("xschem")
        self.repo = powerstage.SIM_DIR.parent
        self.schematic = self.repo / "design/half_bridge/half_bridge.sch"
        self.netlist = self.repo / "design/half_bridge/half_bridge.spice"
        if not (self.klt and self.xschem and self.schematic.is_file() and self.netlist.is_file()):
            self.skipTest("klt netlist gate: klt, xschem or the committed sources are not installed")

    def check(self, schematic, *extra):
        return subprocess.run(
            [self.klt, "netlist", str(schematic), "-o", str(self.netlist), "--block", "--pdk", "sky130A",
             "--rcfile", str(self.repo / "design/xschemrc"), "--relative-paths", "--canonical-wrap",
             "--check", *extra],
            capture_output=True, text=True, check=False, cwd=self.repo)

    def test_committed_netlist_matches_its_schematic_from_any_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "half_bridge.sch"
            shutil.copyfile(self.schematic, copy)
            done = self.check(copy)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_changed_schematic_without_regeneration_is_drifted(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "half_bridge.sch"
            copy.write_text(self.schematic.read_text().replace("mult=300", "mult=301"))
            done = self.check(copy)
        self.assertEqual(done.returncode, 3, done.stdout + done.stderr)
        self.assertIn("drifted", done.stdout)
        self.assertIn("m=301", done.stdout)


class CommittedRecordTest(unittest.TestCase):
    def test_the_record_and_its_bundle_are_complete_and_on_the_pins(self):
        records = sorted((powerstage.SIM_DIR / "powerstage/records").glob("*.md"))
        if not records:
            self.skipTest("no committed powerstage record")
        text = records[-1].read_text()
        bundle = powerstage.SIM_DIR / "powerstage/corners" / records[-1].stem
        report = json.loads((bundle / "klt-sim-report.json").read_text())
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["unit_count"], 60)
        worker = report["environment"]["remote"]["worker_environment"]
        self.assertEqual(worker["pdk"]["stamp_text"],
                         "open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7")
        self.assertEqual(worker["pdk_stamp_comparison"]["status"], "match")
        self.assertEqual({str(u["engine_version"]) for u in report["units"]}, {"47"})
        self.assertEqual(len(list(bundle.glob("*.log"))), 60)
        self.assertEqual(len(list(bundle.glob("wave-*.txt.gz"))), 60)
        self.assertIn("**Status**: fail", text)
        self.assertIn("### DR-0001 §4.1 comparison", text)
        self.assertEqual(text.count("| fail |"), 30, "the VIN 5.0 and 5.5 V points fail the VGD screen")
        self.assertNotIn("/home/", text)
        self.assertNotIn("/home/", (bundle / "tt_27c_3.30v.spice").read_text())


if __name__ == "__main__":
    unittest.main()
