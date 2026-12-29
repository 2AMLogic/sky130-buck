"""Current-limit bench (sim/ocp): netlist screen, planted edit and excursions."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(SIM / "ocp"))

import run_ocp  # noqa: E402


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
        inside = {base + "min": -1.0, base + "max": 0.0, base + "tout": 0.0}
        self.assertEqual(run_ocp.excursions(inside, 3.3), [])
        reverse = {base + "min": -1.0, base + "max": 0.5, base + "tout": 1e-9}
        (found,) = run_ocp.excursions(reverse, 3.3)
        self.assertEqual((found["run"], found["pair"], found["max_v"]), ("static", "vds", 0.5))


if __name__ == "__main__":
    unittest.main()
