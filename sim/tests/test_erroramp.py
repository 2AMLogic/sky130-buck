"""Unit tests for harness/erroramp.py (issue #28).

Hermetic: synthetic tables and the committed sources; no PDK and no ngspice
needed, except the netlist staleness gate (``klt netlist --check``), which
skips with its reason printed when klt, xschem or the sources are missing.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

SIM = Path(__file__).resolve().parents[1]
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

from harness import buck, erroramp  # noqa: E402
from harness.buckmeas import read_wrdata  # noqa: E402
from harness.corners import DuplicateArtifactError, build_grid  # noqa: E402
from harness.runner import parse_measurements  # noqa: E402
from harness.testbench import load  # noqa: E402


def ac_table(a0=1e4, fp=30.0, p2=5e5, n_per_dec=50):
    """v(out) over a log grid for a two-pole answer: DC gain ``a0``, dominant
    pole ``fp`` and a second pole ``p2``; the figures the test expects follow
    from the same formula (its unity-gain crossing solved by bisection)."""
    f = [10 ** (-3 + 12 * k / (n_per_dec * 12)) for k in range(n_per_dec * 12 + 1)]
    re, im = [], []
    for x in f:
        a = a0 / ((1 + 1j * x / fp) * (1 + 1j * x / p2))
        re.append(a.real)
        im.append(a.imag)
    return {"f": f, "re": re, "im": im}


def ac_answer(a0=1e4, fp=30.0, p2=5e5):
    """(unity-gain frequency, phase margin) of ``ac_table``'s formula."""
    def a(x):
        return a0 / ((1 + 1j * x / fp) * (1 + 1j * x / p2))
    lo, hi = 1.0, 1e12
    for _ in range(200):
        mid = math.sqrt(lo * hi)
        if abs(a(mid)) > 1.0:
            lo = mid
        else:
            hi = mid
    fu = math.sqrt(lo * hi)
    return fu, 180.0 + math.degrees(math.atan2(a(fu).imag, a(fu).real))


def sweep(values, **cols):
    table = {"vcm": values}
    table.update(cols)
    return table


class DesignDevicesTest(unittest.TestCase):
    def test_committed_netlist_is_the_pmos_input_error_amplifier(self):
        dev = erroramp.design_devices()
        m = dev["mosfets"]
        self.assertEqual(dev["ports"], ["VDD", "VSS", "INP", "INN", "OUT", "IBIAS"])
        self.assertEqual(m["XM1"]["nodes"]["g"], "INN")
        self.assertEqual(m["XM2"]["nodes"]["g"], "INP")
        self.assertEqual(m["XM1"]["model"], "sky130_fd_pr__pfet_01v8")
        self.assertEqual(m["XM3"]["model"], "sky130_fd_pr__nfet_01v8")
        self.assertEqual(m["XM1"]["finger_um"], 2.0)
        self.assertEqual(m["XM1"]["area_um2"], 720.0)
        self.assertEqual(m["XM5"]["m"], 4)
        self.assertEqual(dev["input_pair_area_um2"], 1440.0)
        self.assertAlmostEqual(dev["compensation"]["rz"]["ohm"], 4857.2, places=0)
        self.assertAlmostEqual(dev["compensation"]["cc"]["pf"], 5.038, places=2)

    def test_forbidden_instance_parameters_are_refused_by_name(self):
        text = erroramp.DESIGN_NETLIST.read_text().replace("L=10 W=7 nf=1 m=1", "L=10 W=7 nf=1 m=1 nrd=0.02", 1)
        with self.assertRaisesRegex(erroramp.BenchError, "XM3.*nrd"):
            erroramp.design_devices(text)

    def test_compensation_cards_use_their_own_multipliers(self):
        text = erroramp.DESIGN_NETLIST.read_text()
        text = text.replace("L=20 m=1", "L=20 m=2 nrd=1").replace("MF=1 m=1", "MF=3 m=2 nrd=1")
        comp = erroramp.design_devices(text)["compensation"]
        self.assertEqual(comp["rz"]["m"], 2)
        self.assertEqual(comp["cc"]["mf"], 3)

    def test_bare_parameter_raises_the_bench_error(self):
        text = erroramp.DESIGN_NETLIST.read_text().replace("L=20 m=1", "L=20 m=1 bare")
        with self.assertRaisesRegex(erroramp.BenchError, "^device parameter 'bare' is not name=value$"):
            erroramp.design_devices(text)

    def test_a_wrong_model_port_set_or_missing_part_is_refused(self):
        text = erroramp.DESIGN_NETLIST.read_text()
        with self.assertRaisesRegex(erroramp.BenchError, "pfet_01v8_lvt"):
            erroramp.design_devices(text.replace("XM1 d1 INN tail VDD sky130_fd_pr__pfet_01v8 ",
                                                 "XM1 d1 INN tail VDD sky130_fd_pr__pfet_01v8_lvt "))
        with self.assertRaisesRegex(erroramp.BenchError, "ports"):
            erroramp.design_devices(text.replace(".subckt error_amp VDD VSS INP INN OUT IBIAS",
                                                 ".subckt error_amp VDD VSS INP INN OUT"))
        with self.assertRaisesRegex(erroramp.BenchError, "XRz"):
            erroramp.design_devices("\n".join(l for l in text.splitlines() if not l.startswith("XRz")))


class AcMetricsTest(unittest.TestCase):
    def test_a_two_pole_answer_reads_back_its_figures(self):
        t = ac_table()
        fu, pm = ac_answer()
        m = erroramp.ac_metrics(t["f"], t["re"], t["im"])
        self.assertAlmostEqual(m["a0_db"], 80.0, places=2)
        self.assertAlmostEqual(m["fp1_hz"] / 30.0, 1.0, places=2)
        self.assertAlmostEqual(m["gbw_hz"] / fu, 1.0, places=3)
        self.assertAlmostEqual(m["pm_deg"], pm, places=1)
        self.assertAlmostEqual(m["a0_phase_deg"], 0.0, places=1)

    def test_no_unity_crossing_is_no_value_not_a_number(self):
        t = ac_table(a0=0.5, fp=1.0, p2=1e3)
        m = erroramp.ac_metrics(t["f"], t["re"], t["im"])
        self.assertIsNone(m["gbw_hz"])
        self.assertIsNone(m["pm_deg"])

    def test_a_non_increasing_sweep_is_refused(self):
        with self.assertRaises(ValueError):
            erroramp.ac_metrics([1.0, 1.0], [1.0, 1.0], [0.0, 0.0])


class RangeTest(unittest.TestCase):
    def test_input_range_needs_both_the_cmrr_and_the_tail_current(self):
        x = [0.2 + 0.005 * k for k in range(221)]  # 0.2 .. 1.3 V
        out1 = [0.9] * len(x)
        out2 = [0.9 + (0.02 * 1e-3 if 0.4 <= v <= 1.1 else 0.02 * 0.5) for v in x]
        itail = [4e-6 * (1.0 if v <= 0.7 else max(0.0, 1.0 - (v - 0.7) / 0.02 * 0.1)) for v in x]
        r = erroramp.input_range(sweep(x, out1=out1, out2=out2, itail=itail, tail1=x, d21=x), 0.01, 1.8)
        self.assertAlmostEqual(r["icmr_lo_v"], 0.4 - 0.0025, places=4)
        self.assertAlmostEqual(r["icmr_hi_v"], 0.72 - 0.0025, places=4)
        self.assertAlmostEqual(r["icmr_cmrr_hi_v"], 1.1 + 0.0025, places=4)
        self.assertTrue(r["tap_ok"])

    def test_a_range_open_at_a_sweep_end_is_reported_as_none(self):
        x = [0.2 + 0.005 * k for k in range(221)]
        r = erroramp.input_range(sweep(x, out1=[0.9] * len(x), out2=[0.90002] * len(x), itail=[4e-6] * len(x),
                                       tail1=x, d21=x), 0.01, 1.8)
        self.assertIsNone(r["icmr_lo_v"])
        self.assertIsNone(r["icmr_hi_v"])

    def test_cmrr_needs_two_regulated_probes_on_each_range_and_at_the_tap(self):
        x = [0.2 + 0.005 * k for k in range(221)]
        mid_rail = 1.71 / 2
        # The 180 kΩ shunt replay, then cases with only one probe out of regulation.
        for out1, out2 in ((0.713528, 0.713704), (0.86501, 0.86499), (0.86499, 0.86501)):
            with self.subTest(out1=out1, out2=out2):
                table = sweep(x, out1=[mid_rail if v < 0.58 else out1 for v in x],
                              out2=[mid_rail if v < 0.58 else out2 for v in x], itail=[4e-6] * len(x))
                r = erroramp.input_range(table, 0.01, 1.71)
                self.assertFalse(r["tap_ok"])
                self.assertIsNone(r["cmrr_at_tap_db"])
                for key in ("icmr_hi_v", "icmr_cmrr_hi_v", "icmr_hi_30db_v", "icmr_hi_50db_v"):
                    self.assertAlmostEqual(r[key], 0.5775)

    def test_output_range_by_the_tracking_slope(self):
        cmd = [k * 0.01 for k in range(0, 191)]  # 0 .. 1.9 V commanded
        out = [min(v, 1.795) if v >= 0.02 else 0.02 for v in cmd]
        vshift = [v - 0.6 for v in cmd]
        table = {"vshift": vshift, "vout": out,
                 "n_vds": out, "n_vgs": [0.55] * len(out), "n_vth": [0.5] * len(out),
                 "p_vds": [1.8 - v for v in out], "p_vgs": [1.05] * len(out), "p_vth": [1.035] * len(out)}
        r = erroramp.output_range(table)
        self.assertAlmostEqual(r["swing_lo_v"], 0.025, places=6)
        self.assertAlmostEqual(r["swing_hi_v"], 1.785, places=6)
        self.assertAlmostEqual(r["swing_reg_hi_v"], 1.805, places=6)
        self.assertAlmostEqual(r["swing_sat_hi_v"], 1.785, places=6)


class MeasurePointTest(unittest.TestCase):
    def point(self):
        return erroramp.PvtPoint(corner=erroramp.resolve_corners(["tt"])[0], temp_c=27.0, vdd=1.8)

    def op(self, **over):
        base = {"vos_v": -2e-4, "idd_a": 8.9e-6, "ibias_a": 1e-6, "icmr_rows": 221.0, "swing_rows": 191.0,
                "vout_v": 0.6, "vd1_v": 0.67, "vd2_v": 0.64, "vtail_v": 1.53}
        for tag in erroramp.OP_TAGS:
            base.update({f"{tag}_vds_v": -0.8, f"{tag}_vgs_v": -0.93, f"{tag}_vth_v": -1.07})
        base.update(over)
        return base

    def tables(self, cmrr_hi=1.3, tail_hi=1.3, vdd=1.8):
        x = [0.2 + 0.005 * k for k in range(221)]
        out1 = [vdd / 2] * len(x)
        out2 = [vdd / 2 + (0.02 * 1e-3 if v <= cmrr_hi else 0.005) for v in x]
        itail = [4e-6 if v <= tail_hi else 3e-6 for v in x]
        ac = ac_table()
        cmd = [k * 0.01 for k in range(191)]
        out = [min(v, 1.79) if v >= 0.02 else 0.02 for v in cmd]
        swing = {"vshift": [v - 0.6 for v in cmd], "vout": out, "vd2": out,
                 "n_vds": out, "n_vgs": [0.55] * len(out), "n_vth": [0.5] * len(out),
                 "p_vds": [1.8 - v for v in out], "p_vgs": [1.05] * len(out), "p_vth": [1.03] * len(out)}
        return {"ac": ac, "icmr": sweep(x, out1=out1, out2=out2, itail=itail, tail1=x, d21=x), "swing": swing}

    def test_a_clean_point_passes_and_carries_the_allocation_rows(self):
        params = {"dv_cm": 0.01}
        res = erroramp.measure_point(self.point(), self.op(), self.tables(), params, erroramp.allocation_rows())
        self.assertEqual(res["status"], "ok", res["reason"])
        self.assertTrue(res["pass"], res["checks"])
        m = res["measurements"]
        self.assertAlmostEqual(m["vos_mv"], -0.2, places=6)
        self.assertAlmostEqual(m["isupply_ua"], 8.9, places=6)
        self.assertAlmostEqual(m["a0_db"], 80.0, places=2)
        self.assertAlmostEqual(m["pm_deg"], ac_answer()[1], places=1)
        self.assertEqual(m["icmr_includes_tap"], 1.0)
        self.assertAlmostEqual(m["input_sat_margin_v"], 0.8 - 0.14, places=6)
        self.assertEqual(set(res["checks"]), set(erroramp.GRADED))

    def test_a_range_that_misses_the_tap_fails_the_point(self):
        res = erroramp.measure_point(self.point(), self.op(), self.tables(tail_hi=0.59), {"dv_cm": 0.01},
                                     erroramp.allocation_rows())
        self.assertEqual(res["status"], "ok")
        self.assertFalse(res["pass"])
        self.assertEqual(res["measurements"]["icmr_includes_tap"], 0.0)
        self.assertFalse(res["checks"]["icmr_includes_tap"]["pass"])

    def test_the_supply_current_row_is_the_dr0001_allocation(self):
        res = erroramp.measure_point(self.point(), self.op(idd_a=12.5e-6), self.tables(), {"dv_cm": 0.01},
                                     erroramp.allocation_rows())
        self.assertFalse(res["checks"]["isupply_graded_ua"]["pass"])
        self.assertEqual(res["checks"]["isupply_graded_ua"]["max"], 12.0)

    def test_minus_40_current_is_reported_and_not_graded(self):
        cold = erroramp.PvtPoint(corner=erroramp.resolve_corners(["ss"])[0], temp_c=-40.0, vdd=1.71)
        res = erroramp.measure_point(cold, self.op(idd_a=13e-6), self.tables(vdd=cold.vdd), {"dv_cm": 0.01},
                                     erroramp.allocation_rows())
        self.assertTrue(res["pass"], res["checks"])
        self.assertAlmostEqual(res["measurements"]["isupply_ua"], 13.0, places=6)
        self.assertNotIn("isupply_graded_ua", res["measurements"])
        cmp = erroramp.compare_allocations([res])
        self.assertIsNone(cmp["isupply_ua"]["max"])
        self.assertAlmostEqual(cmp["isupply_ua"]["report_only_max"], 13.0, places=6)

    def test_report_only_current_must_still_be_measured_and_finite(self):
        cold = erroramp.PvtPoint(erroramp.resolve_corners(["sf"])[0], -40.0, 1.71)
        for bad_value in (None, math.nan, math.inf):
            with self.subTest(value=bad_value):
                op = self.op()
                if bad_value is None:
                    del op["idd_a"]
                else:
                    op["idd_a"] = bad_value
                res = erroramp.measure_point(cold, op, self.tables(vdd=cold.vdd), {"dv_cm": 0.01},
                                             erroramp.allocation_rows())
                self.assertEqual(res["status"], "error")
                self.assertFalse(res["pass"])
                self.assertIn("isupply_ua", res["reason"])

    def test_tap_summary_distinguishes_pass_miss_and_missing_sweep(self):
        results = []
        for corner, tail_hi in (("tt", 1.0), ("ff", 0.59), ("sf", 1.0)):
            point = erroramp.PvtPoint(erroramp.resolve_corners([corner])[0], 27.0, 1.8)
            tables = self.tables(tail_hi=tail_hi)
            if corner == "sf":
                del tables["icmr"]
            results.append(erroramp.measure_point(point, self.op(), tables, {"dv_cm": 0.01},
                                                  erroramp.allocation_rows()))
        points = {r["point"]["corner_id"]: r for r in results}
        summary = erroramp._tap_summary(erroramp.compare_allocations(results), points)
        self.assertIn("Measured inside 1, measured outside 1, unmeasured 1", summary)
        self.assertIn("Tap outside at ff_27c_1.80v", summary)
        self.assertIn("Missing valid measurements at sf_27c_1.80v", summary)

    def test_a_range_below_the_tap_still_reports_its_upper_limit(self):
        res = erroramp.measure_point(self.point(), self.op(), self.tables(tail_hi=0.5751), {"dv_cm": 0.01},
                                     erroramp.allocation_rows())
        self.assertEqual(res["measurements"]["icmr_includes_tap"], 0.0)
        self.assertAlmostEqual(res["measurements"]["icmr_hi_v"], 0.5775, places=6)
        self.assertAlmostEqual(erroramp.compare_allocations([res])["tap_margin_hi_v"], -0.0225, places=6)

    def test_a_truncated_or_gapped_sweep_is_an_error(self):
        for name, cut in (("icmr", slice(0, 76)), ("icmr", slice(1, None)), ("swing", slice(0, 100)),
                          ("ac", slice(0, 100))):
            tables = self.tables()
            tables[name] = {k: v[cut] for k, v in tables[name].items()}
            res = erroramp.measure_point(self.point(), self.op(), tables, {"dv_cm": 0.01},
                                         erroramp.allocation_rows())
            self.assertEqual(res["status"], "error", (name, cut))
            self.assertFalse(res["pass"])
            self.assertIn("does not cover", res["reason"])

    def test_without_tables_the_point_fails_on_the_missing_sweeps(self):
        res = erroramp.measure_point(self.point(), self.op(), None, {}, erroramp.allocation_rows(),
                                     table_error="ac.txt was not written")
        self.assertEqual(res["status"], "error")
        self.assertIn("ac.txt", res["reason"])
        self.assertIsNone(res["measurements"]["a0_db"])

    def test_an_unregulated_buffer_is_an_error_not_a_result(self):
        res = erroramp.measure_point(self.point(), self.op(vos_v=1.2), self.tables(), {"dv_cm": 0.01},
                                     erroramp.allocation_rows())
        self.assertEqual(res["status"], "error")
        self.assertIn("regulate", res["reason"])

    def test_compare_allocations_keeps_the_worst_point_and_the_misses(self):
        params = {"dv_cm": 0.01}
        good = erroramp.measure_point(self.point(), self.op(), self.tables(), params, erroramp.allocation_rows())
        hot = erroramp.PvtPoint(corner=erroramp.resolve_corners(["ff"])[0], temp_c=125.0, vdd=1.89)
        bad = erroramp.measure_point(hot, self.op(idd_a=13e-6, ibias_a=1e-6),
                                     self.tables(cmrr_hi=0.7, vdd=hot.vdd), params, erroramp.allocation_rows())
        cmp = erroramp.compare_allocations([good, bad])
        self.assertAlmostEqual(cmp["isupply_ua"]["max"], 13.0, places=6)
        self.assertAlmostEqual(cmp["isupply_ua"]["left_for_buffer_ua"], -1.0, places=6)
        self.assertEqual(cmp["isupply_ua"]["max_at"], hot.corner_id)
        self.assertAlmostEqual(cmp["icmr_hi_v"]["min"], 0.7025, places=4)
        self.assertAlmostEqual(cmp["tap_margin_hi_v"], 0.7025 - 0.6, places=4)
        self.assertIsNone(good["measurements"]["icmr_hi_v"], "the good point's range is open at the sweep end")
        self.assertEqual({(m["corner_id"], m["check"]) for m in cmp["misses"]}, {(hot.corner_id, "isupply_graded_ua")})


class OffsetMcTest(unittest.TestCase):
    def test_the_units_are_n_draws_and_their_same_seed_controls(self):
        units = erroramp.mc_points(300, 1)
        self.assertEqual(len(units), 600)
        self.assertEqual([u[0] for u in units[:3]], ["mm_1", "mm_2", "mm_3"])
        self.assertEqual(units[0][1].name, "tt_mm")
        self.assertEqual(units[300][1].name, "tt")
        self.assertEqual([u[2] for u in units[:300]], [u[2] for u in units[300:]])

    def test_a_cohort_that_did_not_vary_fails(self):
        flat = [-2e-4] * 300
        varied = [-2e-4 + 1e-6 * (k - 150) for k in range(300)]
        self.assertFalse(erroramp.mc_checks(flat, flat, 300)["enabled_distinct"]["pass"])
        self.assertTrue(all(c["pass"] for c in erroramp.mc_checks(varied, flat, 300).values()))
        self.assertFalse(erroramp.mc_checks(varied, varied, 300)["control_spread_v"]["pass"])
        self.assertFalse(erroramp.mc_checks(varied, flat[:-1], 300)["control_n"]["pass"])

    def test_statistics_use_the_sample_standard_deviation(self):
        s = erroramp.mc_statistics([-1e-3, 0.0, 1e-3, 3e-3])
        self.assertEqual(s["n"], 4)
        self.assertAlmostEqual(s["mean_v"], 7.5e-4, places=12)
        self.assertAlmostEqual(s["s_v"], math.sqrt(8.75e-6 / 3), places=12)
        self.assertAlmostEqual(s["s3_v"], 3 * math.sqrt(8.75e-6 / 3), places=12)
        self.assertAlmostEqual(s["abs_mean_plus_s3_v"], 7.5e-4 + 3 * math.sqrt(8.75e-6 / 3), places=12)
        self.assertEqual(erroramp.mc_statistics([1e-3])["s_v"], None)

    def test_the_deck_seeds_the_rng_ahead_of_the_circuit(self):
        class _Pdk:
            name, variant, version = "sky130", "sky130A", "x"
            model_lib = Path("/nonexistent/sky130.lib.spice")
            model_lib_rel = "libs.tech/combined/sky130.lib.spice"
            design_include = None

        from harness.testbench import Testbench
        tb = Testbench(directory=erroramp.TB_DIR, name="t", netlist=erroramp.TB_DIR / "erroramp.spice",
                       analyses=("op",), measure={"vos_v": "v(out) - v(inp)"}, params={"vcm": 0.6})
        text = erroramp.mc_deck(tb, _Pdk(), erroramp.resolve_corners(["tt_mm"])[0], 7, 27.0, 1.8)
        self.assertIn("\n.option rndseed=7\n.temp 27.0\n", text)
        self.assertIn(".lib \"/nonexistent/sky130.lib.spice\" tt_mm", text)
        self.assertIn("error_amp.spice", text)


class SelectionAndSnapshotTest(unittest.TestCase):
    def test_full_dev_grid_order(self):
        resolved = erroramp.resolve_corners(erroramp.PROCESS_CORNERS)
        points = buck._grid(resolved, None, supplies=erroramp.VDDC_POINTS_V)
        expected_ids = [
            f"{corner}_{temp}c_{vdd:.2f}v"
            for corner in ("tt", "ff", "ss", "fs", "sf")
            for temp in (-40, 27, 125)
            for vdd in (1.71, 1.80, 1.89)
        ]
        self.assertEqual([(p.index, p.corner_id) for p in points], list(enumerate(expected_ids)))

    def test_every_selected_corner_has_a_quick_point(self):
        expected = {
            "tt": (4, "tt_27c_1.80v"), "ff": (8, "ff_125c_1.89v"), "ss": (0, "ss_-40c_1.71v"),
            "fs": (4, "fs_27c_1.80v"), "sf": (4, "sf_27c_1.80v"),
        }
        for name in erroramp.PROCESS_CORNERS:
            with self.subTest(corner=name):
                resolved = erroramp.resolve_corners([name])
                points = buck._grid(resolved, erroramp.quick_subset(resolved), supplies=erroramp.VDDC_POINTS_V)
                self.assertEqual([(p.index, p.corner_id) for p in points], [expected[name]])

    def test_dev_subset_validation(self):
        resolved = erroramp.resolve_corners(["tt"])
        supplies = erroramp.VDDC_POINTS_V
        self.assertEqual(buck._grid(resolved, (), supplies=supplies), [])
        with self.assertRaisesRegex(ValueError, r"subset point\(s\) outside the grid") as caught:
            buck._grid(resolved, (("tt", 27.0, 3.3),), supplies=supplies)
        self.assertIn(f"{supplies} V", str(caught.exception))
        with self.assertRaises(DuplicateArtifactError):
            buck._grid(resolved, (), supplies=(*supplies, 1.80))

    def test_the_deck_includes_the_retained_copy_not_the_live_netlist(self):
        copy = erroramp.DESIGN_NETLIST
        with tempfile.TemporaryDirectory() as tmp:
            retained = Path(tmp) / "design_error_amp.spice"
            shutil.copyfile(copy, retained)
            line = erroramp.design_include(None, netlist=retained)[0]
        self.assertIn(str(retained.resolve()), line)
        self.assertNotIn(str(copy.resolve()), line)


class CommittedNetlistTest(unittest.TestCase):
    """The staleness gate of the committed netlist: `klt netlist --check`."""

    def setUp(self):
        self.klt = shutil.which("klt")
        self.xschem = shutil.which("xschem")
        self.repo = erroramp.SIM_DIR.parent
        self.schematic = self.repo / "design/error_amp/error_amp.sch"
        self.netlist = self.repo / "design/error_amp/error_amp.spice"
        if not (self.klt and self.xschem and self.schematic.is_file() and self.netlist.is_file()):
            self.skipTest("klt netlist gate: klt, xschem or the committed sources are not installed")

    def check(self, schematic):
        return subprocess.run(
            [self.klt, "netlist", str(schematic), "-o", str(self.netlist), "--block", "--pdk", "sky130A",
             "--rcfile", str(self.repo / "design/xschemrc"), "--relative-paths", "--canonical-wrap", "--check"],
            capture_output=True, text=True, check=False, cwd=self.repo)

    def test_committed_netlist_matches_its_schematic(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "error_amp.sch"
            shutil.copyfile(self.schematic, copy)
            done = self.check(copy)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_changed_schematic_without_regeneration_is_drifted(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "error_amp.sch"
            copy.write_text(self.schematic.read_text().replace("mult=4", "mult=5", 1))
            done = self.check(copy)
        self.assertEqual(done.returncode, 3, done.stdout + done.stderr)
        self.assertIn("drifted", done.stdout)


class LatestRecordTest(unittest.TestCase):
    """The newest records against their own declared cohort and raw results,
    with no expectation about the verdict."""

    def read_record(self, root, record_id=None):
        if record_id is None:
            record_id = (root / "records/LATEST").read_text().strip()
        bundle = root / "corners" / record_id
        text = (root / "records" / f"{record_id}.md").read_text()
        self.assertNotIn("/home/", text)
        tb = load(bundle / "frozen")
        self.assertIn(f"**Manifest SHA-256**: `{tb.manifest_sha256}`", text)
        self.assertIn(f"**Netlist fragment SHA-256**: `{tb.netlist_sha256}`", text)
        dut = (bundle / "design_error_amp.spice").read_bytes()
        self.assertIn(hashlib.sha256(dut).hexdigest(), text)
        backend = re.search(r"^- \*\*Backend\*\*: (\w+)$", text, re.M).group(1)
        self.assertIn(backend, ("local", "batch"))
        report = None
        if backend == "batch":
            report = json.loads((bundle / "klt-sim-report.json").read_text())
            self.assertEqual(report["backend"], backend)
            worker = report["environment"]["remote"]["worker_environment"]
            self.assertEqual(worker["pdk_stamp_comparison"]["status"], "match")
        return bundle, tb, report, text

    def test_the_characterization_record_follows_from_its_raw_results(self):
        self.check_characterization(SIM / "error_amp")

    def check_characterization(self, root):
        bundle, tb, report, text = self.read_record(root)
        axes = dict(re.findall(r"^  - (Process|Temperature|Supply): (.+)$", text, re.M))
        points = build_grid(erroramp.resolve_corners(axes["Process"].split(", ")),
                            [float(t.removesuffix(" C")) for t in axes["Temperature"].split(", ")],
                            [float(v.removesuffix(" V")) for v in axes["Supply"].split(", ")])
        ids = [p.corner_id for p in points]
        self.assertIn(f"Requested matrix coverage: {len(points)} points requested", text)
        self.assertCountEqual((p.stem for p in bundle.glob("*.log")), ids)
        if report is not None:
            self.assertCountEqual((u["id"] for u in report["units"]), ids)
        # Match each grid row to its own evidence, including measured misses and errors.
        grid_rows = re.findall(r"^\| (\w+ [-\d.]+ °C [\d.]+ V) \|.* \| (\w+) \|$", text, re.M)
        self.assertCountEqual((label for label, _ in grid_rows),
                              (f"{p.corner.name} {p.temp_c:g} °C {p.vdd:.2f} V" for p in points))
        verdicts = dict(grid_rows)
        for point in points:
            with self.subTest(point=point.corner_id):
                verdict = verdicts[f"{point.corner.name} {point.temp_c:g} °C {point.vdd:.2f} V"]
                self.assertTrue((bundle / f"{point.corner_id}.spice").is_file())
                if verdict in ("failed", "timeout"):
                    self.assertIn(f"- `{point.corner_id}` {verdict}: log", text)
                    continue
                tables = {}
                for name, columns in (("ac", erroramp.AC_NAMES), ("swing", erroramp.SWING_NAMES),
                                      ("icmr", erroramp.ICMR_NAMES)):
                    path = bundle / f"{name}-{point.corner_id}.txt"
                    if path.is_file():
                        tables[name] = read_wrdata(path, columns)
                op = parse_measurements((bundle / f"{point.corner_id}.log").read_text())
                res = erroramp.measure_point(point, op, tables, tb.params, erroramp.allocation_rows())
                expected = res["status"]
                if expected == "ok":
                    expected = "pass" if res["pass"] else "fail"
                self.assertEqual(verdict, expected, res["reason"])
        statuses = set(verdicts.values())
        status = "characterized"
        if statuses - {"pass", "fail"}:
            status = "error"
        elif "fail" in statuses:
            status = "fail"
        self.assertIn(f"**Status**: {status}", text)

    def test_published_480um_characterization_covers_the_full_dev_grid(self):
        _, _, report, _ = self.read_record(SIM / "error_amp", "20261228-200332-9175576")
        points = build_grid(erroramp.resolve_corners(["tt", "ss", "ff", "sf", "fs"]),
                            [-40, 27, 125], [1.71, 1.80, 1.89])
        self.assertEqual(report["unit_count"], 45)
        self.assertCountEqual((u["id"] for u in report["units"]), (p.corner_id for p in points))

    def test_local_subset_record_validates_after_the_live_inputs_change(self):
        # Feed the nine retained sf simulations through the local record writer.
        source = SIM / "error_amp/corners/20261228-200332-9175576"

        def replay(tb, pdk, point, workdir, *, log_dir, extra_subckts, **_):
            deck = log_dir / f"{point.corner_id}.spice"
            deck.write_text(erroramp.compose_deck(tb, pdk, point, extra_subckts=extra_subckts))
            log = log_dir / f"{point.corner_id}.log"
            shutil.copyfile(source / log.name, log)
            for name in ("ac", "swing", "icmr"):
                shutil.copyfile(source / f"{name}-{point.corner_id}.txt", workdir / f"{name}.txt")
            return erroramp.PointResult(point=point, status="ok", measurements=parse_measurements(log.read_text()),
                                        deck=deck.name, log=log.name, deck_path=deck, log_path=log)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "error_amp"
            bench = root / "testbench"
            shutil.copytree(source / "frozen", bench)
            pdk = erroramp.Pdk("sky130", Path(tmp), "sky130A", "test fixture", "models.spice")
            pdk.model_lib.write_text(".lib sf\n.endl sf\n")
            env = (pdk, "fixture replay", {"conforms": True})
            output = io.StringIO()
            with (patch.object(erroramp, "TB_DIR", bench),
                  patch.object(erroramp, "DESIGN_NETLIST", source / "design_error_amp.spice"),
                  patch.object(erroramp, "run_point", replay),
                  patch.object(erroramp.buck, "resolve_environment", return_value=env),
                  redirect_stderr(output)):
                rc = erroramp.run_erroramp(backend="local", corners=["sf"], out=output)
            self.assertEqual(rc, 0, output.getvalue())
            with (patch.object(erroramp, "TB_DIR", root / "other_bench"),
                  patch.object(erroramp, "DESIGN_NETLIST", root / "other_design.spice")):
                self.check_characterization(root)

    def test_the_offset_record_follows_from_its_declared_cohort(self):
        bundle, _, report, text = self.read_record(SIM / "error_amp_offset")
        self.assertIsNotNone(report, "the offset cohort runs on the batch backend")
        samples = json.loads((bundle / "samples.json").read_text())
        n = int(re.search(r"N = (\d+) requested draws", text).group(1))
        seed0 = int(re.search(r"seeds (\d+)", text).group(1))
        self.assertEqual(report["unit_count"], 2 * n)
        for key, prefix in (("enabled", "mm"), ("control", "ctrl")):
            raw = [parse_measurements((bundle / f"{prefix}_{s}.log").read_text())["vos_v"]
                   for s in range(seed0, seed0 + n)]
            self.assertEqual(raw, samples[key])
        checks = erroramp.mc_checks(samples["enabled"], samples["control"], n)
        status = "characterized" if all(c["pass"] for c in checks.values()) else "fail"
        self.assertIn(f"**Status**: {status}", text)


class SupersededRecordTest(unittest.TestCase):
    def test_the_characterization_record_and_its_bundle_are_complete_and_on_the_pins(self):
        records = [erroramp.SIM_DIR / "error_amp/records/20261228-184414-2e8455c.md"]
        text = records[-1].read_text()
        bundle = erroramp.SIM_DIR / "error_amp/corners" / records[-1].stem
        report = json.loads((bundle / "klt-sim-report.json").read_text())
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["unit_count"], 45)
        worker = report["environment"]["remote"]["worker_environment"]
        self.assertEqual(worker["pdk"]["stamp_text"], "open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7")
        self.assertEqual(worker["pdk_stamp_comparison"]["status"], "match")
        self.assertEqual({str(u["engine_version"]) for u in report["units"]}, {"47"})
        self.assertEqual(len(list(bundle.glob("*.log"))), 45)
        for name in ("ac", "swing", "icmr"):
            self.assertEqual(len(list(bundle.glob(f"{name}-*.txt"))), 45)
        self.assertIn("**Experiment**: error_amp", text)
        self.assertIn("### Comparison with the DR-0001 allocations", text)
        self.assertEqual(text.count("| pass |"), 44)
        self.assertEqual(text.count("| fail |"), 1)
        self.assertIn("tap outside", text)
        self.assertIn("sf -40 °C 1.71 V", text)
        self.assertNotIn("/home/", text)
        self.assertNotIn("/home/", (bundle / "tt_27c_1.80v.spice").read_text())

    def test_the_offset_record_and_its_bundle_are_complete_and_on_the_pins(self):
        records = [erroramp.SIM_DIR / "error_amp_offset/records/20261228-184240-2e8455c.md"]
        text = records[-1].read_text()
        bundle = erroramp.SIM_DIR / "error_amp_offset/corners" / records[-1].stem
        report = json.loads((bundle / "klt-sim-report.json").read_text())
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["unit_count"], 600)
        worker = report["environment"]["remote"]["worker_environment"]
        self.assertEqual(worker["pdk_stamp_comparison"]["status"], "match")
        samples = json.loads((bundle / "samples.json").read_text())
        self.assertEqual(len(samples["enabled"]), 300)
        self.assertEqual(len(samples["control"]), 300)
        self.assertEqual(max(samples["control"]) - min(samples["control"]), 0.0)
        self.assertGreater(len(set(samples["enabled"])), 290)
        self.assertIn("**Experiment**: error_amp_offset", text)
        self.assertIn("| N completed | 300 | 300 |", text)
        self.assertNotIn("/home/", text)


if __name__ == "__main__":
    unittest.main()
