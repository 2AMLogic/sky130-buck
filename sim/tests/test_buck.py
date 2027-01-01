"""Hermetic unit tests for harness/buck.py: corner and voltage-domain wiring,
the config-driven grader, and the smoke runner.

No PDK and no ngspice: the model library is a synthetic text, the waveform
columns are synthetic, and the simulator is replaced. The negative controls
are a typo'd corner section, a planted gate overlap, a planted terminal
overvoltage, an unsettled run, a broken limits file and corner-blind models,
each of which must fail or come back as no value, never as a pass. The two
tests that need the pinned PDK or ngspice skip themselves without them.

Run: python3 -m unittest discover -s sim/tests -t sim/tests
"""

from __future__ import annotations

import io
import json
import math
import os
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import buck, buckmeas, cli
from harness.corners import CornerSelectionError
from harness.pdk import Pdk, PdkConfigError, PdkNotFound
from harness.runner import NgspiceMissing, PointResult, compose_deck
from harness.testbench import load as load_testbench
from harness.testbench import validate_netlist

FIVE = ("tt", "ff", "ss", "fs", "sf")
FAKE_LIB = "\n".join(
    f"* corner {name}\n.lib {name}\n.include corners/{name}.spice\n.endl {name}\n" for name in FIVE
)


def ls_logic(ph, t_ls_off, t_ls_on):
    """1 while the LS is on: falls through 0.5 at ``t_ls_off``, rises through
    0.5 at ``t_ls_on`` (1 ns edges)."""
    if ph < t_ls_off - 0.5e-9:
        return 1.0
    if ph < t_ls_off + 0.5e-9:
        return 1.0 - (ph - (t_ls_off - 0.5e-9)) / 1e-9
    if ph < t_ls_on - 0.5e-9:
        return 0.0
    if ph < t_ls_on + 0.5e-9:
        return (ph - (t_ls_on - 0.5e-9)) / 1e-9
    return 1.0


def hs_logic(ph, t_hs_on, t_hs_off):
    """1 while the HS is on: rises through 0.5 at ``t_hs_on``, falls through
    0.5 at ``t_hs_off`` (1 ns edges)."""
    if ph < t_hs_on - 0.5e-9:
        return 0.0
    if ph < t_hs_on + 0.5e-9:
        return (ph - (t_hs_on - 0.5e-9)) / 1e-9
    if ph < t_hs_off - 0.5e-9:
        return 1.0
    if ph < t_hs_off + 0.5e-9:
        return 1.0 - (ph - (t_hs_off - 0.5e-9)) / 1e-9
    return 0.0


def smoke_columns(
    vin=3.3, *, cycles=50, overlap_s=0.0, spike_v=None, ring_v=0.0, ron_hs=180.0, ron_ls=55.0,
    probe_connected=True,
):
    """Synthetic columns for every name in ``buck.WAVE_NAMES``: the ideal
    buck (square switch node, triangular ripple, the commanded dead time at
    the 50 % points) and the 5 V probe on its divider load, on a T/1000 grid
    so every 1 ns edge spans two samples. ``overlap_s`` delays the LS turn-off
    (shoot-through with the HS turn-on), ``spike_v`` plants one overvoltage
    sample on the probe switch node mid-way through an HS on-time,
    ``ring_v`` an undying 36 kHz ring on Vout, and the on-resistances set the
    probe levels. ``probe_connected=False`` removes both probe devices: the
    node then only sees the divider and rests at half the rail."""
    p = buck.smoke_params()
    f, duty, i_load = p["f_sw"], p["duty"], p["i_load"]
    t_per = 1.0 / f
    dil = vin * duty * (1 - duty) / (p["l_ind"] * f)
    vdc = buckmeas.ideal_vout(
        vin, duty, i_load, dcr=p["dcr"], r_wire=p["r_wire"], wires=int(p["wires"]),
        ron_hs=p["ron_hs"], ron_ls=p["ron_ls"],
    )
    rail = min(vin, p["v_probe_max"])
    r = p["r_probe"]
    # The committed deck keeps both divider legs (Rn pv-sw2, Rp sw2-0) loaded
    # at all times, so the conducting device is shunted by one r_probe leg.
    par_hs, par_ls = ron_hs * r / (ron_hs + r), ron_ls * r / (ron_ls + r)
    hs_level, ls_level = rail * r / (r + par_hs), rail * par_ls / (par_ls + r)
    t_ls_off, t_hs_on = p["t_edge"] / 2 + overlap_s, p["t_dead"] + p["t_edge"] / 2
    t_hs_off = duty * t_per + p["t_dead"] + p["t_edge"] / 2
    t_ls_on = duty * t_per + 2 * p["t_dead"] + p["t_edge"] / 2
    v1v8 = p["vdd_1v8"]
    spike_at = (cycles // 2) * t_per + 100e-9
    cols = {name: [] for name in buck.WAVE_NAMES}
    for k in range(cycles * 1000 + 1):
        x = k * (t_per / 1000.0)
        ph = x % t_per
        hs, ls = hs_logic(ph, t_hs_on, t_hs_off), ls_logic(ph, t_ls_off, t_ls_on)
        on = ph < duty * t_per
        tri = (
            (ph / (duty * t_per) - 0.5) if on
            else (0.5 - (ph - duty * t_per) / ((1 - duty) * t_per))
        )
        vsw = vin if hs > 0.5 else (0.0 if ls > 0.5 else -0.7)
        il = i_load + dil * tri
        vout = vdc + 0.002 * tri + ring_v * math.sin(2 * math.pi * 36e3 * x)
        if hs > 0.5 and ls > 0.5:
            sw2 = (hs_level + ls_level) / 2
        else:
            sw2 = hs_level if hs > 0.5 else (ls_level if ls > 0.5 else rail / 2)
        if not probe_connected:
            sw2 = rail / 2
        if spike_v is not None and abs(x - spike_at) < 1e-15:
            sw2 = spike_v
        row = (
            x, vout, il, vsw, vin, il if hs > 0.5 else 0.0, v1v8 * hs, v1v8 * ls,
            rail, sw2, rail * (1 - hs), rail * ls,
        )
        for name, value in zip(buck.WAVE_NAMES, row):
            cols[name].append(value)
    return cols


def fake_pdk(tmp: Path) -> Pdk:
    lib = tmp / "sky130.lib.spice"
    lib.write_text(FAKE_LIB)
    return Pdk(name="sky130", path=tmp, variant="sky130A", source="test", model_lib_rel=lib.name)


class CornerWiringTest(unittest.TestCase):
    def test_lib_sections_and_the_include_form(self):
        text = (
            "* header\n.lib tt\n.include a\n.endl tt\n.LIB ss\n.endl ss\n"
            ".library \"models.lib\" ff\n.lib fs\n"
        )
        self.assertEqual(buck.lib_sections(text), {"tt", "ss", "fs"})

    def test_missing_corner_section_is_named(self):
        self.assertEqual(buck.missing_corner_sections(FAKE_LIB, FIVE), [])
        self.assertEqual(buck.missing_corner_sections(FAKE_LIB.replace("ff", "ff_x"), FIVE), ["ff"])
        self.assertEqual(buck.missing_corner_sections("", ("tt",)), ["tt"])

    def test_pinned_library_declares_the_five_corners(self):
        try:
            pdk = buck.find_pdk(buck.SIM_DIR)
        except PdkNotFound as exc:
            self.skipTest(f"pinned sky130 PDK not installed: {exc}")
        self.assertEqual(buck.missing_corner_sections(pdk.model_lib.read_text(), FIVE), [])

    def test_pvt_grid_is_the_full_factorial_in_a_stable_order(self):
        points = buck.build_pvt_grid()
        self.assertEqual(len(points), 5 * 3 * 4)
        self.assertEqual(len({p.corner_id for p in points}), 60)
        self.assertEqual([p.corner.name for p in points[:4]], ["tt"] * 4)
        self.assertEqual([p.vdd for p in points[:4]], [3.0, 3.3, 5.0, 5.5])
        self.assertEqual(sorted({p.temp_c for p in points}), [-40.0, 27.0, 125.0])
        self.assertEqual(points[0].corner_id, "tt_-40c_3.00v")
        self.assertEqual(points[-1].corner_id, "sf_125c_5.50v")

    def test_quick_subset_and_its_negative_controls(self):
        points = buck.build_pvt_grid(subset=buck.QUICK_SUBSET)
        self.assertEqual(
            [p.corner_id for p in points],
            ["tt_27c_3.30v", "ff_125c_5.50v", "ss_-40c_3.00v", "ss_27c_3.30v"],
        )
        self.assertEqual(buck.quick_subset(("tt",)), (("tt", 27.0, 3.3),))
        self.assertIsNone(buck.quick_subset(("fs",)))
        with self.assertRaises(ValueError):
            buck.build_pvt_grid(subset=(("tt", 27.0, 4.0),))
        with self.assertRaises(CornerSelectionError):
            buck.build_pvt_grid(("mos", "nope"))

    def test_smoke_selection_resolves_the_names_once_for_grid_and_sections(self):
        resolved, points, subset = buck.smoke_selection(buck.PROCESS_CORNERS, quick=True)
        self.assertEqual([c.name for c in resolved], list(FIVE))
        self.assertEqual(subset, buck.QUICK_SUBSET)
        self.assertEqual([p.corner_id for p in points],
                         ["tt_27c_3.30v", "ff_125c_5.50v", "ss_-40c_3.00v", "ss_27c_3.30v"])
        self.assertEqual(buck.smoke_selection(("mos", "tt", "ss"), True),
                         (resolved, points, subset))
        resolved, points, subset = buck.smoke_selection(("fs",), quick=True)
        self.assertEqual([c.name for c in resolved], ["fs"])
        self.assertIsNone(subset)
        self.assertEqual(points, buck.build_pvt_grid(("fs",)))
        self.assertEqual(len(points), 3 * 4)
        _, points, subset = buck.smoke_selection(buck.PROCESS_CORNERS, quick=False)
        self.assertIsNone(subset)
        self.assertEqual(len(points), 60)
        with self.assertRaises(CornerSelectionError):
            buck.smoke_selection(("tt", "nope"), quick=True)

    def test_voltage_domains_follow_the_readme(self):
        self.assertEqual(buck.VOLTAGE_DOMAINS["vin"]["range_v"], (3.0, 5.5))
        self.assertEqual(buck.VOLTAGE_DOMAINS["vin"]["swept_as"], "vdd_val")
        self.assertEqual(buck.VOLTAGE_DOMAINS["vdd"]["nominal_v"], 1.8)
        self.assertIn("5 V-rated", buck.VOLTAGE_DOMAINS["vin"]["device_class"])

    def test_toolchain_pins_load(self):
        pins = buck.toolchain_mod.load_pins(buck.SIM_DIR)
        self.assertEqual(pins["pdk_version"], "open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7")
        self.assertGreaterEqual(pins["ngspice_min_major"], 1)


class DeckWiringTest(unittest.TestCase):
    def test_composed_deck_carries_corner_temperature_vin_and_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdk = fake_pdk(Path(tmp))
            tb = buck.smoke_testbench()
            points = buck.build_pvt_grid(subset=(("tt", -40.0, 3.0), ("ss", 125.0, 5.5)))
            decks = [
                compose_deck(tb, pdk, pt, num_threads=1, extra_subckts=buck.lc_fixture)
                for pt in points
            ]
            tt, ss = decks
            self.assertIn(f'.lib "{Path(tmp) / "sky130.lib.spice"}" tt', tt)
            self.assertIn(f'.lib "{Path(tmp) / "sky130.lib.spice"}" ss', ss)
            self.assertIn(".temp -40.0", tt)
            self.assertIn(".param vdd_val=3.0", tt)
            self.assertIn(".temp 125.0", ss)
            self.assertIn(".param vdd_val=5.5", ss)
            self.assertIn(f'.include "{buck.LC_FIXTURE.resolve()}"', tt)
            self.assertIn(f'.include "{buck.SMOKE_NETLIST.resolve()}"', tt)
            self.assertIn("set num_threads=1", tt)
            self.assertIn(".param vdd_1v8=1.8", tt)

    def test_fragment_passes_the_fragment_discipline(self):
        tb = buck.smoke_testbench()
        validate_netlist(tb)
        self.assertEqual(buck.reserved_param_collisions(tb.params), [])
        text = tb.netlist.read_text()
        self.assertIn("sky130_fd_pr__pfet_g5v0d10v5", text)
        self.assertIn("sky130_fd_pr__nfet_g5v0d10v5", text)
        self.assertEqual(text.count("bond_wire l="), 3 * int(tb.params["wires"]))
        self.assertIn(".param vin={vdd_val}", text)
        self.assertNotIn("sky130_fd_pr__nfet_01v8", text)
        self.assertIn(".subckt ext_ind", buck.LC_FIXTURE.read_text())
        self.assertIn(".subckt ext_cap", buck.LC_FIXTURE.read_text())
        self.assertIn(".subckt bond_wire", buck.LC_FIXTURE.read_text())

    def test_probe_pins_follow_the_model_and_the_measurement_nodes(self):
        # sky130_fd_pr__pfet_g5v0d10v5 / nfet_g5v0d10v5 declare "d g s b".
        # measure_point takes the HS source from v(pv), its drain from v(sw2)
        # and its gate from v(gh2); the LS source is ground. The instances
        # must connect those nodes to those pins.
        pins = {}
        for line in buck.SMOKE_NETLIST.read_text().splitlines():
            parts = line.split()
            if parts and parts[0] in ("Xhs2", "Xls2"):
                pins[parts[0]] = parts[1:6]
        self.assertEqual(pins["Xhs2"], ["sw2", "gh2", "pv", "pv", "sky130_fd_pr__pfet_g5v0d10v5"])
        self.assertEqual(pins["Xls2"], ["sw2", "gl2", "0", "0", "sky130_fd_pr__nfet_g5v0d10v5"])
        try:
            pdk = buck.find_pdk(buck.SIM_DIR)
        except PdkNotFound as exc:
            self.skipTest(f"pinned sky130 PDK not installed: {exc}")
        for model in buck.PROBE_MODELS.values():
            found = list(pdk.path.rglob(f"{model}.spice"))
            if found:
                self.assertRegex(found[0].read_text(), r"\.subckt\s+\S+\s+d\s+g\s+s\s+b\b")

    def test_control_block_exports_every_waveform_vector(self):
        analyses = buck.smoke_testbench().analyses
        self.assertTrue(analyses[0].startswith("tran 2.5e-09 0.0002 0.00015 2.5e-09"))
        self.assertEqual(analyses[1], "let iin = -i(Vsrc)")
        self.assertEqual(analyses[2], "set wr_singlescale")
        wrdata = analyses[3].split()
        self.assertEqual(wrdata[:2], ["wrdata", buck.WAVE_FILENAME])
        self.assertEqual(wrdata[2:], [vector for _, vector in buck.WAVE_VECTORS])
        self.assertFalse(any(vector.startswith("-") for vector in wrdata[2:]))
        self.assertEqual(buck.WAVE_NAMES[0], "t")

    def test_missing_fixture_is_refused(self):
        with mock.patch.object(buck, "LC_FIXTURE", buck.SIM_DIR / "nope.spice"):
            with self.assertRaises(FileNotFoundError):
                buck.lc_fixture(None)


class LimitsTest(unittest.TestCase):
    def setUp(self):
        self.limits = buck.smoke_limits(buck.load_limits())

    def write(self, tmp: Path, raw: str) -> Path:
        path = tmp / "limits.json"
        path.write_text(raw)
        return path

    def test_committed_file_grades_a_good_and_a_planted_point(self):
        rows = self.limits
        for name in ("vout_rel_err", "efficiency", "fsw_rel_err", "ripple_pp_v", "dead_time_min_s",
                     "dead_time_max_s", "gate_overlap_s", "probe_overlap_s", "ron_hs_probe_ohm",
                     "ron_ls_probe_ohm"):
            self.assertIn(name, rows)
        for tag in ("hs", "ls"):
            for terminal in ("vgs", "vgd", "vds"):
                bound = 11.0 if terminal == "vds" else 5.5
                self.assertEqual(rows[f"{tag}_{terminal}_max_v"], {"max": bound})
        good = {name: 0.0 for name in rows}
        good.update(efficiency=0.97, dead_time_min_s=3e-9, dead_time_max_s=3e-9, gate_overlap_s=0.0,
                    probe_overlap_s=0.0, hs_vds_max_v=3.6, ron_hs_probe_ohm=180.0,
                    ron_ls_probe_ohm=55.0)
        self.assertTrue(all(c["pass"] for c in buck.grade(good, rows).values()))
        planted = dict(good, hs_vgd_max_v=5.6)
        checks = buck.grade(planted, rows)
        self.assertFalse(checks["hs_vgd_max_v"]["pass"])
        self.assertEqual(checks["hs_vgd_max_v"]["reason"], "above max 5.5")
        self.assertTrue(checks["hs_vgs_max_v"]["pass"])
        short = buck.grade(dict(good, dead_time_min_s=1e-9), rows)
        self.assertFalse(short["dead_time_min_s"]["pass"])
        overlapped = buck.grade(dict(good, gate_overlap_s=1e-10), rows)
        self.assertFalse(overlapped["gate_overlap_s"]["pass"])

    def test_missing_or_non_finite_value_never_passes(self):
        no_value = {"efficiency": None, "vout_rel_err": float("nan"), "hs_vgs_max_v": True}
        checks = buck.grade(no_value, self.limits)
        self.assertEqual({n for n, c in checks.items() if c["pass"]}, set())
        self.assertEqual(checks["efficiency"]["reason"], "no value measured")
        self.assertEqual(checks["vout_rel_err"]["reason"], "no value measured")

    def test_bound_is_inclusive(self):
        rows = {"a": {"max": 5.5}, "b": {"min": 2e-9}}
        self.assertTrue(buck.grade({"a": 5.5, "b": 2e-9}, rows)["a"]["pass"])
        self.assertFalse(buck.grade({"a": 5.5001, "b": 1e-9}, rows)["a"]["pass"])
        self.assertFalse(buck.grade({"a": 5.5, "b": 1e-9}, rows)["b"]["pass"])

    def test_unmeasured_limit_row_fails_and_unlimited_measurement_is_untouched(self):
        checks = buck.grade({"efficiency": 0.97}, self.limits)
        self.assertEqual(sum(1 for c in checks.values() if c["pass"]), 1)
        self.assertFalse(checks["ripple_pp_v"]["pass"])
        self.assertFalse(checks["ron_hs_probe_ohm"]["pass"])
        self.assertEqual(checks["ron_hs_probe_ohm"]["reason"], "no value measured")
        self.assertNotIn("pout_w", checks)

    def test_device_without_configured_limits_cannot_pass(self):
        with self.assertRaises(buck.LimitsError):
            buck.terminal_rows("sky130_fd_pr__nfet_01v8", "core", buck.load_limits())

    def test_non_finite_constants_are_refused_with_the_bare_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            for constant in ("NaN", "Infinity", "-Infinity"):
                with self.subTest(constant=constant):
                    raw = '{"smoke_ideal_buck": {"a": {"max": %s}}}' % constant
                    with self.assertRaises(buck.LimitsError) as caught:
                        buck.load_limits(self.write(Path(tmp), raw))
                    self.assertEqual(
                        str(caught.exception),
                        f"non-finite JSON constant {constant} is not allowed",
                    )

    def test_non_finite_constants_in_a_manifest_are_refused_by_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp).resolve() / "tb.json"
            for constant in ("NaN", "Infinity", "-Infinity"):
                with self.subTest(constant=constant):
                    manifest.write_text('{"params": {"a": %s}}' % constant)
                    with self.assertRaises(ValueError) as caught:
                        load_testbench(manifest)
                    self.assertEqual(
                        str(caught.exception),
                        f"{manifest}: non-finite JSON constant {constant} is not allowed",
                    )

    def test_broken_limits_files_are_refused_by_name(self):
        bad = {
            "duplicate key": (
                '{"smoke_ideal_buck": {"a": {"max": 1}}, "smoke_ideal_buck": {"a": {"max": 2}}}'),
            "min above max": '{"smoke_ideal_buck": {"a": {"min": 2, "max": 1}}}',
            "unknown bound": '{"smoke_ideal_buck": {"a": {"maximum": 1}}}',
            "no bound": '{"smoke_ideal_buck": {"a": {"_note": "x"}}}',
            "non-numeric": '{"smoke_ideal_buck": {"a": {"max": "5 V"}}}',
            "nan": '{"smoke_ideal_buck": {"a": {"max": NaN}}}',
            "terminal missing": '{"terminal_model_validity_v": {"m": {"vgs": 5.5, "vgd": 5.5}}}',
            "terminal negative": (
                '{"terminal_model_validity_v": {"m": {"vgs": -5.5, "vgd": 5.5, "vds": 11}}}'),
            "not an object": '{"smoke_ideal_buck": [1, 2]}',
        }
        with tempfile.TemporaryDirectory() as tmp:
            for reason, raw in bad.items():
                with self.subTest(reason=reason):
                    with self.assertRaises(buck.LimitsError):
                        buck.load_limits(self.write(Path(tmp), raw))
            with self.assertRaises(buck.LimitsError):
                buck.load_limits(Path(tmp) / "missing.json")
        with self.assertRaises(buck.LimitsError):
            buck.smoke_limits({"other": {"a": {"max": 1}}})


class GradedPointResultsTest(unittest.TestCase):
    def test_failed_point_keeps_artifacts_and_uses_graded_diagnostics(self):
        point = buck.build_pvt_grid()[0]
        base = Path("/experiment")
        raw = PointResult(
            point, "failed", measurements={"current": 0.2}, missing=["voltage"],
            seconds=1.5, deck="run.spice", log="run.log", message="missing voltage",
            deck_path=base / "corners/run.spice", log_path=base / "corners/run.log",
        )
        row = buck._result(point, {"power": None}, {}, {}, status="error", reason="incomplete waveform")

        graded, = buck.graded_point_results([row], [raw])

        self.assertEqual(graded.as_dict(base), {
            **point.as_dict(), "status": "error", "measurements": {"power": None},
            "seconds": 1.5, "deck": "corners/run.spice", "log": "corners/run.log",
            "message": "incomplete waveform",
        })
        self.assertIsNot(graded.measurements, row["measurements"])
        self.assertEqual(raw.status, "failed")
        self.assertEqual(raw.measurements, {"current": 0.2})
        self.assertEqual(raw.missing, ["voltage"])
        self.assertEqual(raw.message, "missing voltage")


class ProbeRonTest(unittest.TestCase):
    def test_deembeds_the_shunt_leg(self):
        # 242.06 ohm device || 1 kohm leg = 194.9 ohm seen at the node.
        r_par = 242.06 * 1000.0 / (242.06 + 1000.0)
        self.assertAlmostEqual(buck.probe_ron(1000.0, r_par), 242.06, delta=1e-6)

    def test_no_value_when_the_parallel_value_leaves_no_device(self):
        for r_par in (0.0, -1.0, 500.0, 1000.0, 1500.0):
            self.assertIsNone(buck.probe_ron(1000.0, r_par))
        # Just below half the leg is a resolved device, Ron just below the leg.
        self.assertLess(buck.probe_ron(1000.0, 499.0), 1000.0)


class MeasurePointTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.limits = buck.smoke_limits(buck.load_limits())
        cls.params = buck.smoke_params()

    def point(self, corner="tt", temp=27.0, vin=3.3):
        return buck.build_pvt_grid(subset=((corner, temp, vin),))[0]

    def test_synthetic_point_passes_with_its_known_answer(self):
        r = buck.measure_point(smoke_columns(), self.params, self.point(), self.limits)
        self.assertTrue(r["pass"], json.dumps(r["checks"], indent=1))
        m = r["measurements"]
        self.assertAlmostEqual(m["vout_mean_v"], 1.746, delta=0.002)
        self.assertLess(m["vout_rel_err"], 2e-3)
        self.assertTrue(0.95 < m["efficiency"] < 0.99, m["efficiency"])
        self.assertAlmostEqual(m["pout_w"], 0.25 * m["vout_mean_v"])
        self.assertAlmostEqual(m["fsw_hz"], 2e6, delta=2.0)
        self.assertAlmostEqual(m["ripple_pp_v"], 0.002, delta=4e-5)
        self.assertAlmostEqual(m["dead_time_min_s"], 3e-9, delta=1e-12)
        self.assertAlmostEqual(m["dead_time_max_s"], 3e-9, delta=1e-12)
        self.assertEqual(m["gate_overlap_s"], 0.0)
        self.assertAlmostEqual(m["ron_hs_probe_ohm"], 180.0, delta=0.5)
        self.assertAlmostEqual(m["ron_ls_probe_ohm"], 55.0, delta=0.5)
        self.assertAlmostEqual(m["hs_vgs_max_v"], 3.3)
        self.assertEqual(r["ungraded"], sorted(r["ungraded"]))
        self.assertNotIn("ron_hs_probe_ohm", r["ungraded"])
        self.assertIn("pout_w", r["ungraded"])

    def test_probe_rail_is_capped_at_the_highest_vin(self):
        r = buck.measure_point(smoke_columns(5.5), self.params, self.point(vin=5.5), self.limits)
        self.assertTrue(r["pass"], r["checks"])
        self.assertAlmostEqual(r["measurements"]["hs_vgs_max_v"], 5.0)
        self.assertLessEqual(r["measurements"]["hs_vgd_max_v"], 5.5)

    def test_planted_shoot_through_fails(self):
        r = buck.measure_point(
            smoke_columns(overlap_s=5e-9), self.params, self.point(), self.limits
        )
        self.assertFalse(r["pass"])
        failed = {n for n, c in r["checks"].items() if not c["pass"]}
        self.assertEqual(failed, {"gate_overlap_s", "probe_overlap_s", "dead_time_max_s"})
        self.assertGreater(r["measurements"]["gate_overlap_s"], 0.5e-9)
        self.assertGreater(r["measurements"]["dead_time_max_s"], 400e-9)
        self.assertTrue(r["checks"]["dead_time_min_s"]["pass"])

    def test_overlap_between_saved_samples_fails_both_gate_measures(self):
        # Index 40006 is 3.0 ns into a cycle, between the LS turn-off and the
        # HS turn-on. The probe LS drive is left above its threshold across
        # the HS turn-on edge, a 104 ps overlap that no saved sample shows.
        cols = smoke_columns()
        cols["v(gl2)"][40006:40008] = [1.65, 0.6]
        r = buck.measure_point(cols, self.params, self.point(), self.limits)
        self.assertFalse(r["pass"])
        self.assertAlmostEqual(r["measurements"]["probe_overlap_s"], 104e-12, delta=5e-12)
        self.assertFalse(r["checks"]["probe_overlap_s"]["pass"])
        self.assertTrue(r["checks"]["gate_overlap_s"]["pass"])
        # The same on the logic drives: LS held on until 0.2 V at 4.0 ns.
        cols = smoke_columns()
        cols["v(gl)"][40006:40009] = [1.8, 1.8, 0.2]
        r = buck.measure_point(cols, self.params, self.point(), self.limits)
        self.assertFalse(r["pass"])
        self.assertGreater(r["measurements"]["gate_overlap_s"], 0.1e-9)
        self.assertFalse(r["checks"]["gate_overlap_s"]["pass"])
        self.assertTrue(r["checks"]["probe_overlap_s"]["pass"])

    def test_non_finite_or_incomplete_waveforms_are_refused_not_graded(self):
        for planted in (float("nan"), float("inf")):
            with self.subTest(planted=planted):
                cols = smoke_columns(spike_v=planted)
                with self.assertRaisesRegex(ValueError, "non-finite"):
                    buck.measure_point(cols, self.params, self.point(), self.limits)
        cols = smoke_columns()
        cols["v(out)"][100] = float("nan")
        with self.assertRaisesRegex(ValueError, "v\\(out\\)"):
            buck.measure_point(cols, self.params, self.point(), self.limits)
        cols = smoke_columns()
        del cols["v(sw2)"]
        with self.assertRaisesRegex(ValueError, "no column"):
            buck.measure_point(cols, self.params, self.point(), self.limits)
        cols = smoke_columns()
        cols["v(sw2)"].pop()
        with self.assertRaisesRegex(ValueError, "lengths differ"):
            buck.measure_point(cols, self.params, self.point(), self.limits)

    def test_disconnected_probe_has_no_resistance_and_fails(self):
        r = buck.measure_point(
            smoke_columns(probe_connected=False), self.params, self.point(), self.limits
        )
        self.assertIsNone(r["measurements"]["ron_hs_probe_ohm"])
        self.assertIsNone(r["measurements"]["ron_ls_probe_ohm"])
        failed = {n for n, c in r["checks"].items() if not c["pass"]}
        self.assertIn("ron_hs_probe_ohm", failed)
        self.assertIn("ron_ls_probe_ohm", failed)
        self.assertFalse(r["pass"])

    def test_planted_terminal_overvoltage_fails_only_that_check(self):
        r = buck.measure_point(smoke_columns(spike_v=6.2), self.params, self.point(), self.limits)
        self.assertFalse(r["pass"])
        failed = {n for n, c in r["checks"].items() if not c["pass"]}
        self.assertEqual(failed, {"hs_vgd_max_v", "ls_vgd_max_v"})
        self.assertAlmostEqual(r["measurements"]["hs_vgd_max_v"], 6.2)
        self.assertAlmostEqual(r["measurements"]["ls_vgd_max_v"], 6.2)
        self.assertTrue(r["checks"]["ls_vds_max_v"]["pass"])

    def test_unsettled_run_has_no_value_and_fails_every_check(self):
        r = buck.measure_point(smoke_columns(ring_v=0.05), self.params, self.point(), self.limits)
        self.assertEqual(r["status"], "not_settled")
        self.assertEqual(r["measurements"], {})
        self.assertFalse(r["pass"])
        self.assertEqual(sum(1 for c in r["checks"].values() if c["pass"]), 0)

    def test_corner_spread_detects_corner_blind_models(self):
        def result(corner, value):
            point = {"corner": corner, "temp_c": 27.0, "vdd": 3.3}
            return {"point": point, "measurements": {"ron": value}}

        blind = buck.corner_spread([result("tt", 1.0), result("ss", 1.0)], "ron")[0]
        self.assertEqual(blind["spread_rel"], 0.0)
        self.assertLess(blind["spread_rel"], buck.MIN_CORNER_SPREAD)
        live = buck.corner_spread([result("tt", 1.0), result("ss", 1.04)], "ron")[0]
        self.assertAlmostEqual(live["spread_rel"], 0.04 / 1.02)
        self.assertEqual(buck.corner_spread([result("tt", 1.0)], "ron"), [])
        self.assertEqual(buck.corner_spread([result("tt", None)], "ron"), [])


class CornerGapsTest(unittest.TestCase):
    @staticmethod
    def result(corner, value, temp=27.0, vdd=3.3):
        point = {"corner": corner, "temp_c": temp, "vdd": vdd}
        return {"point": point, "measurements": {} if value is None else {"ron": value}}

    def test_a_missing_value_in_a_comparable_group_is_a_gap(self):
        gaps = buck.corner_gaps([self.result("tt", None), self.result("ss", None)], "ron")
        self.assertEqual(gaps, [{"temp_c": 27.0, "vin_v": 3.3, "unmeasured": ["ss", "tt"]}])
        gaps = buck.corner_gaps([self.result("tt", 1.0), self.result("ss", None)], "ron")
        self.assertEqual(gaps[0]["unmeasured"], ["ss"])
        nan = self.result("ss", float("nan"))
        self.assertEqual(buck.corner_gaps([self.result("tt", 1.0), nan], "ron")[0]["unmeasured"],
                         ["ss"])

    def test_a_single_corner_selection_and_complete_data_are_not_gaps(self):
        self.assertEqual(buck.corner_gaps([self.result("tt", None)], "ron"), [])
        self.assertEqual(buck.corner_gaps([self.result("tt", 1.0), self.result("ss", 2.0)], "ron"),
                         [])
        other_vin = [self.result("tt", None), self.result("ss", None, vdd=5.0)]
        self.assertEqual(buck.corner_gaps(other_vin, "ron"), [])


class FakeEnvironment:
    """Patches that replace the smoke's environment: the PDK (a synthetic
    library and the given ``lib_text``), the simulator (``run_point`` returns
    a :class:`PointResult` of ``status``) and the waveform reader
    (``make_columns(vin, corner)`` for each point). ``out`` and ``err``
    collect what the run prints; ``resolve_corners`` is wrapped, not
    replaced, so a test can count the run's corner resolutions. Used as a
    context manager."""

    def __init__(self, tmp, *, make_columns=None, status="ok", message="", lib_text=None):
        self.tmp = Path(tmp)
        self.make_columns, self.status, self.message = make_columns, status, message
        self.lib_text = FAKE_LIB if lib_text is None else lib_text
        self.out, self.err = io.StringIO(), io.StringIO()
        self.run_point = None
        self.resolve_corners = None

    def __enter__(self):
        self.stack = ExitStack()
        self.stack.enter_context(mock.patch("sys.stderr", self.err))
        pdk = fake_pdk(self.tmp)
        (self.tmp / "sky130.lib.spice").write_text(self.lib_text)
        env = (pdk, "ngspice-47", {"conforms": True})
        self.stack.enter_context(mock.patch.object(buck, "resolve_environment", return_value=env))
        self.resolve_corners = self.stack.enter_context(mock.patch.object(
            buck, "resolve_corners", wraps=buck.resolve_corners))
        self.run_point = self.stack.enter_context(mock.patch.object(
            buck, "run_point",
            side_effect=lambda tb, pdk, point, workdir, **kw: PointResult(
                point=point, status=self.status, message=self.message)))
        if self.make_columns is not None:
            self.stack.enter_context(mock.patch.object(
                buck.buckmeas, "read_wrdata", side_effect=self._read))
        return self

    def _read(self, path, names):
        corner, _, tail = Path(path).parent.name.partition("_")
        return self.make_columns(vin=float(tail.rsplit("_", 1)[1].rstrip("v")), corner=corner)

    def __exit__(self, *exc):
        self.stack.close()


class RunSmokeTest(unittest.TestCase):
    """The runner with the simulator replaced, so the whole path from grid to
    verdict runs without ngspice. ``run_smoke`` returns the exit code and the
    fake environment (its captured output, stderr and ``run_point`` mock)."""

    def run_smoke(self, **options):
        with tempfile.TemporaryDirectory() as tmp, FakeEnvironment(tmp, **options) as env:
            rc = buck.run_smoke(workdir=Path(tmp) / "ws", out=env.out)
        return rc, env

    def test_passes_and_reports_corner_switching(self):
        def by_corner(vin, corner):
            return smoke_columns(vin, ron_hs=180.0 if corner == "tt" else 195.0)

        rc, env = self.run_smoke(make_columns=by_corner)
        text = env.out.getvalue()
        self.assertEqual(rc, 0, text)
        self.assertIn("4/4 points passed", text)
        self.assertIn("grid: 4 point(s) of tt, ff, ss, fs, sf x -40, 27, 125C x "
                      "3, 3.3, 5, 5.5V (quick subset)", text)
        self.assertIn("PASS: smoke bench graded end to end", text)
        self.assertIn("corner switching (ron_hs_probe_ohm", text)
        self.assertIn("over ss, tt (8.000 %)", text)
        self.assertEqual(env.err.getvalue(), "")

    def test_corner_blind_models_fail_the_run(self):
        rc, env = self.run_smoke(make_columns=lambda vin, corner: smoke_columns(vin))
        self.assertEqual(rc, 1)
        self.assertIn("4/4 points passed", env.out.getvalue())
        self.assertIn("over ss, tt (0.000 %)", env.out.getvalue())
        self.assertIn("FAIL: smoke bench", env.out.getvalue())
        self.assertIn("corner sections are not taking effect", env.err.getvalue())

    def test_a_failed_point_fails_the_run(self):
        def spiked(vin, corner):
            return smoke_columns(vin, spike_v=6.2, ron_hs=180.0 if corner == "tt" else 195.0)

        rc, env = self.run_smoke(make_columns=spiked)
        self.assertEqual(rc, 1)
        self.assertIn("FAIL hs_vgd_max_v = 6.2 (above max 5.5)", env.out.getvalue())
        self.assertIn("FAIL ls_vgd_max_v = 6.2 (above max 5.5)", env.out.getvalue())
        self.assertIn("0/4 points passed", env.out.getvalue())
        self.assertEqual(env.err.getvalue(), "")

    def test_a_simulator_failure_is_reported_not_graded(self):
        rc, env = self.run_smoke(status="failed", message="ngspice exit 1")
        self.assertEqual(rc, 1)
        self.assertIn("FAIL  failed: ngspice exit 1", env.out.getvalue())
        self.assertIn("0/4 points passed", env.out.getvalue())
        self.assertEqual(env.run_point.call_count, 4)

    def test_an_unreadable_waveform_is_an_error_not_a_pass(self):
        rc, env = self.run_smoke()
        self.assertEqual(rc, 1)
        self.assertIn("FAIL  error: ", env.out.getvalue())
        self.assertIn("wave.txt", env.out.getvalue())
        self.assertIn("0/4 points passed", env.out.getvalue())

    def test_disconnected_probe_fails_the_run(self):
        rc, env = self.run_smoke(
            make_columns=lambda vin, corner: smoke_columns(vin, probe_connected=False)
        )
        self.assertEqual(rc, 1)
        self.assertIn("0/4 points passed", env.out.getvalue())
        self.assertIn("FAIL ron_hs_probe_ohm = no value (no value measured)", env.out.getvalue())
        self.assertNotIn("PASS: smoke bench", env.out.getvalue())

    def test_missing_resistances_fail_the_comparison_even_when_every_point_passes(self):
        # Take the on-resistance rows out of the limits: every point passes,
        # yet the TT and SS points share a temperature and VIN and have no
        # resistance to compare, which must not read as "compared".
        graded = buck.smoke_limits

        def no_ron_rows(limits):
            rows = graded(limits)
            return {k: v for k, v in rows.items() if not k.startswith("ron_")}

        with tempfile.TemporaryDirectory() as tmp, FakeEnvironment(
            tmp, make_columns=lambda vin, corner: smoke_columns(vin, probe_connected=False)
        ) as env, mock.patch.object(buck, "smoke_limits", side_effect=no_ron_rows):
            rc = buck.run_smoke(workdir=Path(tmp) / "ws", out=env.out)
        self.assertEqual(rc, 1)
        self.assertIn("4/4 points passed", env.out.getvalue())
        self.assertIn("corner comparison is missing data", env.err.getvalue())
        self.assertIn("ron_hs_probe_ohm at 27C 3.3V has no value for ss, tt", env.err.getvalue())
        self.assertNotIn("not checked", env.out.getvalue())
        self.assertIn("FAIL: smoke bench", env.out.getvalue())

    def test_a_single_corner_selection_is_not_checked_and_passes(self):
        with tempfile.TemporaryDirectory() as tmp, FakeEnvironment(
            tmp, make_columns=lambda vin, corner: smoke_columns(vin)
        ) as env:
            rc = buck.run_smoke(corners=("tt",), workdir=Path(tmp) / "ws", out=env.out)
        self.assertEqual(rc, 0, env.out.getvalue())
        self.assertIn("1/1 points passed", env.out.getvalue())
        self.assertIn("no two process corners share a temperature and VIN", env.out.getvalue())
        self.assertEqual(env.err.getvalue(), "")

    def test_non_finite_waveform_sample_is_an_error_not_a_pass(self):
        rc, env = self.run_smoke(make_columns=lambda vin, corner: smoke_columns(
            vin, spike_v=float("nan"), ron_hs=180.0 if corner == "tt" else 195.0))
        self.assertEqual(rc, 1)
        self.assertIn("FAIL  error: ", env.out.getvalue())
        self.assertIn("non-finite", env.out.getvalue())
        self.assertIn("0/4 points passed", env.out.getvalue())

    def test_library_without_a_corner_section_is_refused_before_simulating(self):
        rc, env = self.run_smoke(lib_text=FAKE_LIB.replace(".lib ss\n", ""))
        self.assertEqual(rc, 1)
        env.run_point.assert_not_called()
        self.assertIn("declares no .lib section(s) ss", env.err.getvalue())
        self.assertNotIn("scratch workspace", env.out.getvalue())

    def test_library_without_an_unsampled_corner_section_is_refused_before_simulating(self):
        rc, env = self.run_smoke(lib_text=FAKE_LIB.replace(".lib fs\n", ""))
        self.assertEqual(rc, 1)
        env.run_point.assert_not_called()
        self.assertIn("declares no .lib section(s) fs", env.err.getvalue())
        self.assertNotIn("scratch workspace", env.out.getvalue())

    def test_a_corner_outside_the_quick_subset_runs_its_full_grid(self):
        with tempfile.TemporaryDirectory() as tmp, FakeEnvironment(
            tmp, make_columns=lambda vin, corner: smoke_columns(vin)
        ) as env:
            rc = buck.run_smoke(corners=("fs",), workdir=Path(tmp) / "ws", out=env.out)
        text = env.out.getvalue()
        self.assertEqual(rc, 0, text)
        self.assertIn("grid: 12 point(s) of fs x -40, 27, 125C x 3, 3.3, 5, 5.5V\n", text)
        self.assertNotIn("(quick subset)", text)
        self.assertEqual(env.run_point.call_count, 12)
        self.assertIn("12/12 points passed", text)

    def test_the_corner_selection_is_resolved_once(self):
        cases = ((True, buck.PROCESS_CORNERS, 4), (False, buck.PROCESS_CORNERS, 60),
                 (True, ("fs",), 12))
        for quick, corners, expected in cases:
            with self.subTest(quick=quick, corners=corners):
                with tempfile.TemporaryDirectory() as tmp, FakeEnvironment(tmp) as env:
                    buck.run_smoke(quick=quick, corners=corners,
                                   workdir=Path(tmp) / "ws", out=env.out)
                self.assertEqual(env.resolve_corners.call_count, 1)
                self.assertEqual(env.run_point.call_count, expected)


class RunnerGateTest(unittest.TestCase):
    SKIP_PDK = "simulation stage -- the pinned sky130 PDK was not found"

    def test_skips_with_an_explicit_reason_without_pdk_or_ngspice(self):
        out = io.StringIO()
        found_nowhere = PdkNotFound("Looked for sky130 variant 'sky130A' in: nowhere")
        with mock.patch.object(buck, "find_pdk", side_effect=found_nowhere):
            rc = buck.run_smoke(out=out)
        self.assertEqual(rc, 0)
        self.assertIn(f"SKIP: {self.SKIP_PDK}", out.getvalue())
        self.assertIn("nowhere", out.getvalue())
        self.assertNotIn("scratch workspace", out.getvalue())
        out = io.StringIO()
        with mock.patch.object(buck, "find_pdk", side_effect=PdkNotFound("nope")), \
                mock.patch.object(buck, "run_point") as run_point, \
                mock.patch("sys.stderr", io.StringIO()):
            rc = buck.run_smoke(require_pdk=True, out=out)
        self.assertEqual(rc, 1)
        self.assertIn(f"FAIL: {self.SKIP_PDK}", out.getvalue())
        run_point.assert_not_called()
        out = io.StringIO()
        nowhere = Pdk(name="sky130", path=Path("/nonexistent"), variant="sky130A", source="test",
                      model_lib_rel="sky130.lib.spice")
        no_ngspice = NgspiceMissing("ngspice not found on PATH")
        with mock.patch.object(buck, "find_pdk", return_value=nowhere), \
                mock.patch.object(buck, "ngspice_version", side_effect=no_ngspice):
            rc = buck.run_smoke(out=out)
        self.assertEqual(rc, 0)
        self.assertIn("SKIP: simulation stage -- ngspice is not on PATH", out.getvalue())

    def test_malformed_pdk_configuration_fails_and_is_not_a_skip(self):
        for require_pdk in (False, True):
            err, out = io.StringIO(), io.StringIO()
            bad = PdkConfigError("bad pdk.json")
            with mock.patch.object(buck, "find_pdk", side_effect=bad), \
                    mock.patch("sys.stderr", err), \
                    mock.patch.object(buck, "run_point") as run_point:
                rc = buck.run_smoke(require_pdk=require_pdk, out=out)
            self.assertEqual(rc, 1)
            self.assertIn("invalid PDK configuration: bad pdk.json", err.getvalue())
            self.assertNotIn("SKIP", out.getvalue())
            run_point.assert_not_called()

    def test_a_real_malformed_pdk_json_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "pdk.json").write_text("{bad}")
            err, out = io.StringIO(), io.StringIO()
            with mock.patch.object(buck, "SIM_DIR", Path(tmp)), mock.patch("sys.stderr", err):
                rc = buck.run_smoke(workdir=Path(tmp) / "ws", out=out)
        self.assertEqual(rc, 1)
        self.assertIn("invalid PDK configuration", err.getvalue())
        self.assertNotIn("SKIP", out.getvalue())

    def test_toolchain_drift_refuses_with_exit_3(self):
        err, out = io.StringIO(), io.StringIO()
        drift = buck.SmokeRefused("toolchain drift: pdk", exit_code=3)
        with mock.patch.object(buck, "resolve_environment", side_effect=drift), \
                mock.patch("sys.stderr", err), mock.patch.object(buck, "run_point") as run_point:
            rc = buck.run_smoke(out=out)
        self.assertEqual(rc, 3)
        self.assertIn("toolchain drift: pdk", err.getvalue())
        self.assertNotIn("scratch workspace", out.getvalue())
        run_point.assert_not_called()

    def test_bad_corner_selection_is_exit_2_before_anything_else(self):
        err, out = io.StringIO(), io.StringIO()
        with mock.patch.object(buck, "resolve_environment") as env, mock.patch("sys.stderr", err):
            rc = buck.run_smoke(corners=("tt", "nope"), out=out)
        self.assertEqual(rc, 2)
        self.assertIn("unknown corner 'nope'", err.getvalue())
        env.assert_not_called()
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(cli.main(["smoke", "--corners", "nope"]), 2)


class LiveSmokeTest(unittest.TestCase):
    def test_smoke_runs_with_the_pinned_pdk_or_skips_without_it(self):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, mock.patch("sys.stderr", io.StringIO()):
            rc = buck.run_smoke(quick=True, workdir=Path(tmp), out=out)
        text = out.getvalue()
        self.assertEqual(rc, 0, text)
        if "SKIP: simulation stage" in text:
            # Report the skip as a skip: the live run did not happen, and an
            # "ok" here would read as a graded simulation.
            self.skipTest(text.strip().splitlines()[0])
        self.assertIn("PASS: smoke bench graded end to end", text)
        self.assertIn("4/4 points passed", text)
        self.assertIn("corner switching (ron_ls_probe_ohm", text)


if __name__ == "__main__":
    unittest.main()
