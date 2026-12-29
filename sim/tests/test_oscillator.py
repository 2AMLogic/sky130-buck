"""Oscillator bench: netlist gate, deck composition and waveform reduction.

No PDK or ngspice needed; the netlist gate skips without klt and xschem.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness import oscillator as osc  # noqa: E402

REPO = osc.SIM_DIR.parent


def synthetic(period: float = 500e-9, vin: float = 3.3, *, stop_at: float | None = None,
              reset: bool = True) -> dict[str, list[float]]:
    """An ideal clock (10 ns pulses from 2 us) and a sawtooth of 0.1 x VIN."""
    wave: dict[str, list[float]] = {n: [] for n in ("t", "clk", "ramp", "ivd", "ivi")}
    for i in range(int(osc.T_STOP_S / 1e-9) + 1):
        t = i * 1e-9
        phase = (t - 2e-6) % period
        running = t >= 2e-6 and (stop_at is None or t < stop_at)
        wave["t"].append(t)
        wave["clk"].append(1.8 if running and phase < 10e-9 else 0.0)
        if not running:
            y = 0.0
        elif reset:
            y = 0.0 if phase < 20e-9 else 0.1 * vin * (phase - 20e-9) / (period - 20e-9)
        else:
            y = 0.1 * vin
        wave["ramp"].append(y)
        wave["ivd"].append(-30e-6)
        wave["ivi"].append(-1e-6)
    return wave


class ReductionTest(unittest.TestCase):
    def test_a_clean_waveform_passes_and_reads_back(self):
        r = osc.measure(synthetic(), 3.3)
        self.assertEqual([k for k, ok in r["checks"].items() if not ok], [])
        self.assertAlmostEqual(r["f_hz"], 2e6, delta=100)
        self.assertAlmostEqual(r["i_vddc_a"], 30e-6, delta=1e-9)
        self.assertAlmostEqual(r["i_vin_a"], 1e-6, delta=1e-10)
        self.assertAlmostEqual(r["ramp_swing_per_vin"], 0.1, delta=0.001)
        self.assertLess(r["t_startup_s"], 2.6e-6)

    def test_an_oscillation_that_stops_fails_startup(self):
        r = osc.measure(synthetic(stop_at=8e-6), 3.3)
        self.assertFalse(r["checks"]["startup_sustained"])

    def test_no_oscillation_fails_every_check(self):
        r = osc.measure(synthetic(stop_at=0.0), 3.3)
        self.assertIsNone(r["f_hz"])
        self.assertFalse(any(r["checks"].values()))

    def test_a_ramp_that_never_resets_fails_the_reset_check(self):
        r = osc.measure(synthetic(reset=False), 3.3)
        self.assertFalse(r["checks"]["ramp_reset"])


class TerminalTest(unittest.TestCase):
    DEVICES = [{"name": "XN", "d": "a", "g": "b", "s": "VGND", "b": "VGND", "model": "nfet_01v8"}]

    def test_excursions_are_split_by_polarity(self):
        meas = {"t0_vds_min": -0.1, "t0_vds_max": 2.0, "t0_vgs_min": 0.0, "t0_vgs_max": 1.8}
        t = osc.terminals(meas, self.DEVICES)
        self.assertEqual([e["pair"] for e in t["over"]], ["vds"])
        self.assertEqual([e["value"] for e in t["reverse"]], [-0.1])
        self.assertEqual(t["missing"], 0)

    def test_an_unprinted_pair_is_counted_missing(self):
        self.assertEqual(osc.terminals({}, self.DEVICES)["missing"], 2)


class QualificationTest(unittest.TestCase):
    def test_a_lead_within_twice_the_step_change_is_unresolved(self):
        self.assertFalse(osc.selection_resolved({"margin_hz": 170.0, "step_delta_hz": 160.0}))
        self.assertTrue(osc.selection_resolved({"margin_hz": 2630.0, "step_delta_hz": 260.0}))
        self.assertFalse(osc.selection_resolved({"margin_hz": 2630.0, "step_delta_hz": None}))

    def test_a_gap_near_the_limit_is_provisional_on_either_side(self):
        bound = osc.gap_bound_hz({"a": {"step_delta_hz": 260.0}, "b": {"step_delta_hz": 690.0}})
        self.assertEqual(bound, 1380.0)
        self.assertTrue(osc.gap_provisional(39606.0, bound))
        self.assertTrue(osc.gap_provisional(40853.0, bound))
        self.assertFalse(osc.gap_provisional(41884.0, bound))
        self.assertTrue(osc.gap_provisional(41884.0, None))

    def test_the_largest_gap_is_taken_between_frequency_neighbours(self):
        self.assertEqual(osc.largest_gap_codes({0: 1.0, 1: 5.0, 2: 2.0}), (2, 1))

    def test_an_extremum_is_conditional_only_if_no_resolved_section_reaches_it(self):
        rows = [{"section": "ss", "x": 3.2}, {"section": "fs", "x": 3.2001}, {"section": "fs", "x": 4.13}]
        self.assertTrue(osc.extremum_is_conditional(rows, "x", 4.13, {"fs"}))
        self.assertFalse(osc.extremum_is_conditional(rows, "x", 3.2001, {"fs"}))

    def test_reverse_excursions_are_counted_by_pair_and_case_kind(self):
        results = [{"case": {"kind": "grid"}, "terminals": {"reverse": [{"pair": "vds"}, {"pair": "vgs"}]}},
                   {"case": {"kind": "code"}, "terminals": {"reverse": [{"pair": "vbs"}]}}]
        self.assertEqual(osc.reverse_counts(results, osc.TERMINAL_KINDS), {"vds": 1, "vgs": 1, "vbs": 0})
        self.assertEqual(osc.reverse_counts(results, ("code", "fault")), {"vds": 0, "vgs": 0, "vbs": 1})


class DesignTest(unittest.TestCase):
    def test_vin_reaches_only_the_ramp_resistor(self):
        cards = [l for l in osc.DESIGN_NETLIST.read_text().splitlines()
                 if l.startswith("X") and "VIN" in l.split()[1:5]]
        self.assertEqual([c.split()[0] for c in cards], ["XRR"])

    def test_the_ramp_node_is_switched_by_a_5v_device(self):
        by_name = {d["name"]: d for d in osc.mos_devices(osc.DESIGN_NETLIST.read_text())}
        self.assertEqual(by_name["XMRR"]["model"], "nfet_g5v0d10v5")

    def test_fault_netlists_each_change_one_card(self):
        text = osc.DESIGN_NETLIST.read_text()
        for name, netlist in osc.fault_netlists(text).items():
            changed = sum(a != b for a, b in zip(text.splitlines(), netlist.splitlines()))
            self.assertEqual(changed, 0 if name == "oscillator.spice" else 1, name)

    def test_grid_covers_c_full_at_each_selected_code(self):
        cases = osc.grid_cases({s: 16 for s in osc.SECTIONS})
        self.assertEqual(sum(c["kind"] == "grid" for c in cases), 60)
        self.assertEqual(len({c["id"] for c in cases}), len(cases))
        self.assertEqual(len({c["id"] for c in osc.code_cases()}), 162)


class CommittedNetlistTest(unittest.TestCase):
    def test_committed_netlist_matches_its_schematic(self):
        klt = shutil.which("klt")
        if not (klt and shutil.which("xschem")):
            self.skipTest("klt netlist gate: klt or xschem is not installed")
        proc = subprocess.run(
            [klt, "netlist", str(REPO / "design/oscillator/oscillator.sch"), "-o", str(osc.DESIGN_NETLIST),
             "--block", "--pdk", "sky130A", "--rcfile", str(REPO / "design/xschemrc"),
             "--relative-paths", "--canonical-wrap", "--check"], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
