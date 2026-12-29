"""Hermetic unit tests for harness/gatedrive.py: the netlists as the DUT, the
voltage-domain rule, the dead-time/overlap/charge measures on synthetic
waveforms, the signed-window check, the negative-control transform and the
deck set. The one test that needs klt, xschem and the pinned PDK (the
committed driver netlist against its schematic) skips itself when any is
missing.

Run: python3 -m unittest discover -s sim/tests -t sim/tests
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import gatedrive

REPO = Path(__file__).resolve().parents[2]
VIN = 3.3


def ramp(t, start, a, b, width=4e-9):
    return a if t <= start else b if t >= start + width else a + (b - a) * (t - start) / width


def synthetic(dead_s):
    """One rising command: the LS gate falls, then the HS gate falls (turns
    on) so that their mid-swing crossings are ``dead_s`` apart. Each channel
    carries 0.1 A while its gate drive is above mid-swing."""
    cmd = gatedrive.CMD_RISE
    t = [cmd - 20e-9 + k * 0.1e-9 for k in range(1500)]
    lg = [ramp(x, cmd, VIN, 0.0) for x in t]
    hg = [ramp(x, cmd + dead_s, VIN, 0.0) for x in t]
    half = VIN / 2
    return {"t": t, "lg": lg, "hg": hg, "vin": [VIN] * len(t),
            "fwd_hs": [0.1 if VIN - g > half else 0.0 for g in hg],
            "fwd_ls": [0.1 if g > half else 0.0 for g in lg]}


class CommutationTest(unittest.TestCase):
    vth = {"hs": VIN / 2, "ls": VIN / 2}

    def test_dead_time_has_no_overlap_and_no_charge(self):
        r = gatedrive.commutation(synthetic(8e-9), self.vth, gatedrive.CMD_RISE, "hs")
        self.assertAlmostEqual(r["dead_s"], 8e-9, delta=1e-12)
        self.assertEqual(r["overlap_s"], 0.0)
        self.assertLess(r["q_hi_c"], 1e-15)
        self.assertAlmostEqual(r["edge_on_s"], 3.2e-9, delta=1e-11)

    def test_overlap_is_found_and_carries_charge(self):
        r = gatedrive.commutation(synthetic(-3e-9), self.vth, gatedrive.CMD_RISE, "hs")
        self.assertAlmostEqual(r["dead_s"], -3e-9, delta=1e-12)
        self.assertAlmostEqual(r["overlap_s"], 3e-9, delta=1e-11)
        self.assertAlmostEqual(r["q_hi_c"], 0.3e-9, delta=0.02e-9)


class NetlistTest(unittest.TestCase):
    def setUp(self):
        self.text = gatedrive.DRIVER.read_text()
        self.devices = gatedrive.parse_devices(self.text)

    def test_low_voltage_devices_see_only_logic_nets(self):
        self.assertTrue(any(d["model"].endswith("_01v8") for d in self.devices))
        self.assertEqual(gatedrive.voltage_domain_violations(self.devices), [])

    def test_a_low_voltage_device_on_a_gate_is_reported(self):
        bad = [dict(d) for d in self.devices if d["model"].endswith("_01v8")][:1]
        bad[0]["g"] = "HG"
        self.assertEqual(gatedrive.voltage_domain_violations(bad), [f"{bad[0]['name']}.g on HG"])

    def test_plant_removes_only_the_interlock(self):
        planted = gatedrive.plant_no_deadtime(self.text)
        changed = [(a, b) for a, b in zip(self.text.splitlines(), planted.splitlines()) if a != b]
        self.assertTrue(changed)
        for a, _ in changed:
            self.assertTrue(a.startswith(("XM_NDH_", "XM_NDL_")), a)
        with self.assertRaises(gatedrive.BenchError):
            gatedrive.plant_no_deadtime(planted)

    @unittest.skipUnless(shutil.which("klt") and shutil.which("xschem")
                         and (Path.home() / ".ciel" / "sky130A").is_dir(),
                         "needs klt, xschem and the pinned PDK")
    def test_committed_netlist_matches_the_schematic(self):
        env = dict(os.environ, PDK_ROOT=str(Path.home() / ".ciel"))
        proc = subprocess.run(
            ["klt", "netlist", "design/gate_driver/gate_driver.sch", "-o", "design/gate_driver/gate_driver.spice",
             "--check", "--block", "--pdk", "sky130A", "--rcfile", "design/xschemrc", "--relative-paths",
             "--canonical-wrap"], cwd=REPO, env=env, capture_output=True, text=True, timeout=600, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


class WindowTest(unittest.TestCase):
    device = [{"name": "XN", "model": "sky130_fd_pr__nfet_g5v0d10v5", "d": "a", "g": "b", "s": "0", "b": "0"}]
    good = {"w0_vds_lo": 0.0, "w0_vds_hi": 5.0, "w0_vgs_lo": 0.0, "w0_vgs_hi": 5.0}

    def test_inside_the_window(self):
        self.assertEqual(gatedrive.excursions(self.good, self.device), [])

    def test_signed_excursions_are_listed(self):
        got = gatedrive.excursions(dict(self.good, w0_vds_lo=-0.6, w0_vgs_hi=5.7), self.device)
        self.assertEqual([(x["pair"], x["bound"]) for x in got], [("vds", "min"), ("vgs", "max")])
        self.assertAlmostEqual(got[0]["excess_v"], 0.6)

    def test_missing_trace_is_not_a_pass(self):
        with self.assertRaises(gatedrive.BenchError):
            gatedrive.excursions({}, self.device)


class DeckSetTest(unittest.TestCase):
    def test_grid_covers_c_full_and_the_loads(self):
        specs = gatedrive.make_specs(False, False)
        main = [s for s in specs if not s["tag"]]
        self.assertEqual(len(main), 60 * len(gatedrive.LOADS_A))
        self.assertIn(0.25, gatedrive.LOADS_A)
        self.assertIn(-0.25, gatedrive.LOADS_A)
        self.assertEqual(len({s["id"] for s in specs}), len(specs))


if __name__ == "__main__":
    unittest.main()
