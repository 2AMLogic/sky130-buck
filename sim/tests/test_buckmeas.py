"""Hermetic unit tests for harness/buckmeas.py over synthetic waveforms.

No PDK, no ngspice: every waveform is built here with a known answer, and
every negative control is a planted fault the helper must refuse or report
as no value rather than pass.

Run: python3 -m unittest discover -s sim/tests -t sim/tests
"""

from __future__ import annotations

import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import buckmeas as bm

F_SW = 2.0e6
T = 1.0 / F_SW


def buck_columns(vin=3.3, *, cycles=60, duty=0.545, i_load=0.25, vrip=0.002, ring_v=0.0):
    """Synthetic periodic buck waveforms on a T/200 grid: square V(sw),
    triangular I(L) (peak-to-peak the ideal value) and Vout ripple
    (peak-to-peak ``vrip``), optionally an undying 36 kHz ring."""
    dt = T / 200.0
    dil = vin * duty * (1.0 - duty) / (3.3e-6 * F_SW)
    vdc = bm.ideal_vout(vin, duty, i_load, dcr=0.1, r_wire=0.1, wires=2, ron_hs=0.01, ron_ls=0.01)
    t, vout, il, vsw = [], [], [], []
    for k in range(cycles * 200 + 1):
        x = k * dt
        phase = x % T
        on = phase < duty * T
        tri = (phase / (duty * T) - 0.5) if on else (0.5 - (phase - duty * T) / ((1 - duty) * T))
        t.append(x)
        vsw.append(vin if on else 0.0)
        il.append(i_load + dil * tri)
        vout.append(vdc + vrip * tri + ring_v * math.sin(2 * math.pi * 36e3 * x))
    return t, vout, il, vsw


class WrdataTest(unittest.TestCase):
    NAMES = ("t", "a", "b")

    def test_both_layouts_parse_to_the_same_columns(self):
        singlescale = "0 1 10\n0.5 2 20\n1 3 30\n"
        default = "0 1 0 10\n0.5 2 0.5 20\n1 3 1 30\n"
        header = "x aa bb\n"
        for text in (singlescale, default, header + singlescale):
            data = bm.parse_wrdata(text, self.NAMES)
            self.assertEqual(
                data, {"t": [0.0, 0.5, 1.0], "a": [1.0, 2.0, 3.0], "b": [10.0, 20.0, 30.0]}
            )

    def test_malformed_input_is_refused(self):
        bad = {
            "no numeric rows": "just a header\n",
            "one row": "0 1 10\n",
            "wrong width": "0 1 10 99 98\n0.5 2 20 99 98\n",
            "ragged": "0 1 10\n0.5 2\n",
            "time not monotonic": "0 1 10\n1 2 20\n0.5 3 30\n",
            "nan sample": "0 1 10\n0.5 nan 20\n1 3 30\n",
            "inf sample": "0 1 10\n0.5 2 inf\n1 3 30\n",
            "nan time": "0 1 10\nnan 2 20\n1 3 30\n",
            "non-numeric value in a data row": "0 1 10\n0.5 2 x\n1 3 30\n",
            "header after the data": "0 1 10\n0.5 2 20\nx aa bb\n1 3 30\n",
        }
        for reason, text in bad.items():
            with self.subTest(reason=reason):
                with self.assertRaises(ValueError):
                    bm.parse_wrdata(text, self.NAMES)

    def test_a_rejected_row_is_named_by_line(self):
        with self.assertRaisesRegex(ValueError, r"line 3: non-finite value 'nan'"):
            bm.parse_wrdata("x aa bb\n0 1 10\n0.5 nan 20\n1 3 30\n", self.NAMES)
        with self.assertRaisesRegex(ValueError, r"line 2: non-numeric value 'oops'"):
            bm.parse_wrdata("0 1 10\n0.5 oops 20\n1 3 30\n", self.NAMES)

    def test_validate_columns_refuses_missing_ragged_and_non_finite(self):
        good = {"t": [0.0, 1.0], "a": [1.0, 2.0]}
        bm.validate_columns(good, ("t", "a"))
        with self.assertRaisesRegex(ValueError, "no column.*b"):
            bm.validate_columns(good, ("t", "a", "b"))
        with self.assertRaisesRegex(ValueError, "lengths differ"):
            bm.validate_columns({"t": [0.0, 1.0], "a": [1.0]}, ("t", "a"))
        with self.assertRaisesRegex(ValueError, r"'a'.*nan.*index 1"):
            bm.validate_columns({"t": [0.0, 1.0], "a": [1.0, float("nan")]}, ("t", "a"))

    def test_read_wrdata_names_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wave.txt"
            path.write_text("0 1 10\n0.5 2 20\n1 3 30\n")
            data = bm.read_wrdata(path, self.NAMES)
            self.assertEqual(data["a"], [1.0, 2.0, 3.0])
            path.write_text("nothing\n")
            with self.assertRaisesRegex(ValueError, "wave.txt"):
                bm.read_wrdata(path, self.NAMES)
            path.write_bytes(b"\xff")
            with self.assertRaisesRegex(ValueError, "wave.txt"):
                bm.read_wrdata(path, self.NAMES)
            with self.assertRaisesRegex(ValueError, "missing.txt"):
                bm.read_wrdata(Path(tmp) / "missing.txt", self.NAMES)


class WindowTest(unittest.TestCase):
    def test_mean_of_a_ramp_over_a_partial_window(self):
        t = [0.0, 1.0, 2.0, 3.0, 4.0]
        y = [1.0, 3.0, 5.0, 7.0, 9.0]
        self.assertAlmostEqual(bm.window_mean(t, y, 1.0, 2.0), 4.0)
        self.assertAlmostEqual(bm.window_mean(t, y, 0.5, 2.5), 4.0)
        self.assertAlmostEqual(bm.window_mean(t, y, 1.25, 1.75), 4.0)

    def test_window_outside_the_data_is_an_error(self):
        t = [0.0, 1.0, 2.0]
        y = [0.0, 1.0, 2.0]
        for t0, t1 in ((-1.0, 1.0), (1.0, 3.0), (1.0, 1.0), (2.0, 1.0)):
            with self.subTest(window=(t0, t1)):
                with self.assertRaises(ValueError):
                    bm.window_mean(t, y, t0, t1)

    def test_average_power_dc_and_ac(self):
        t = [0.0, 1.0, 2.0, 3.0]
        self.assertAlmostEqual(bm.average_power(t, [5.0] * 4, [2.0] * 4, 0.5, 2.5), 10.0)
        self.assertAlmostEqual(bm.average_power(t, [5.0] * 4, [-2.0] * 4, 0.5, 2.5), -10.0)
        n = 4000
        tt = [k / n for k in range(n + 1)]
        v = [math.sin(2 * math.pi * x) for x in tt]
        i = [math.cos(2 * math.pi * x) for x in tt]
        self.assertAlmostEqual(bm.average_power(tt, v, i, 0.0, 1.0), 0.0, places=6)

    def test_efficiency_undefined_is_none(self):
        self.assertIsNone(bm.efficiency(0.4, 0.0))
        self.assertIsNone(bm.efficiency(0.4, -1.0))
        self.assertIsNone(bm.efficiency(None, 1.0))
        self.assertIsNone(bm.efficiency(0.4, None))
        self.assertIsNone(bm.efficiency(float("inf"), 1.0))
        self.assertAlmostEqual(bm.efficiency(0.9, 1.0), 0.9)


class EdgeTest(unittest.TestCase):
    def test_crossings_both_ways_and_lerp(self):
        t = [0.0, 1.0, 2.0, 3.0, 4.0]
        y = [0.0, 2.0, 2.0, 0.0, 4.0]
        self.assertAlmostEqual(bm.crossings(t, y, 1.0, True)[0], 0.5)
        self.assertAlmostEqual(bm.crossings(t, y, 1.0, False)[0], 2.5)
        self.assertEqual(bm.crossings(t, y, 1.0, True, t_from=3.0), [3.25])
        self.assertAlmostEqual(bm.lerp_crossing(0.0, 4.0, 0.0, 8.0, 6.0), 3.0)

    def test_cycle_floor(self):
        self.assertAlmostEqual(bm.cycle_floor(3.5 * T, F_SW), 3 * T)
        self.assertAlmostEqual(bm.cycle_floor(3.0 * T, F_SW), 3 * T)
        self.assertAlmostEqual(bm.cycle_floor(10.0 * T + 1e-15, F_SW, t_clk0=0.0), 10 * T)


class RippleAndFrequencyTest(unittest.TestCase):
    def test_ripple_over_whole_cycles(self):
        t, vout, _, _ = buck_columns(vrip=0.002, cycles=30)
        r = bm.periodic_ripple(t, vout, F_SW, t[-1], cycles=20)
        self.assertAlmostEqual(r["pp_v"], 0.002, delta=0.002 * 0.02)
        self.assertEqual(len(r["per_cycle_pp_v"]), 20)
        self.assertAlmostEqual(r["t_start_s"], t[-1] - 20 * T)
        with self.assertRaises(ValueError):
            bm.periodic_ripple(t, vout, F_SW, t[-1], cycles=0)

    def test_frequency_from_a_square_switch_node(self):
        t, _, _, vsw = buck_columns(cycles=40)
        ringing = [v + (0.3 if (x % T) < T / 200 else 0.0) for v, x in zip(vsw, t)]
        r = bm.switching_frequency(t, ringing, 3.3, t[0], t[-1])
        self.assertTrue(r["available"])
        self.assertAlmostEqual(r["hz"], F_SW, delta=F_SW * 1e-9)

    def test_too_few_cycles_is_no_value(self):
        t, _, _, vsw = buck_columns(cycles=5)
        r = bm.switching_frequency(t, vsw, 3.3, t[0], t[-1], min_cycles=10)
        self.assertFalse(r["available"])
        self.assertIsNone(r["hz"])
        self.assertIn("need >= 10", r["reason"])


class SettleTest(unittest.TestCase):
    def test_periodic_run_is_settled_on_the_last_window(self):
        t, vout, il, _ = buck_columns(cycles=60)
        st = bm.settle(t, vout, il, F_SW)
        self.assertTrue(st["settled"], st)
        self.assertAlmostEqual(st["measure_window_s"][0], t[-1] - 20 * T)
        self.assertAlmostEqual(st["measure_window_s"][1], t[-1])
        self.assertLess(st["mean_vout_delta_rel"], 1e-9)

    def test_undying_ring_is_not_settled(self):
        t, vout, il, _ = buck_columns(cycles=60, ring_v=0.05)
        st = bm.settle(t, vout, il, F_SW)
        self.assertFalse(st["settled"])
        self.assertAlmostEqual(st["measure_window_s"][0], t[-1] - 20 * T)
        self.assertGreater(st["mean_vout_delta_rel"], st["mean_tol"])
        self.assertIn("tolerances", st["reason"])

    def test_short_run_is_not_settled(self):
        t, vout, il, _ = buck_columns(cycles=30)
        st = bm.settle(t, vout, il, F_SW)
        self.assertFalse(st["settled"])
        self.assertIn("shorter", st["reason"])


class IdealVoutTest(unittest.TestCase):
    def test_hand_computed_answer(self):
        ideal = bm.ideal_vout(
            3.3, 0.545, 0.25, dcr=0.1, r_wire=0.1, wires=2, ron_hs=0.01, ron_ls=0.01
        )
        self.assertAlmostEqual(ideal, 0.545 * 3.3 - 0.25 * 0.21)
        self.assertAlmostEqual(ideal, 1.746)
        lossless = bm.ideal_vout(5.0, 1.0, 0.0, dcr=0, r_wire=0, wires=1, ron_hs=0, ron_ls=0)
        self.assertAlmostEqual(lossless, 5.0)


if __name__ == "__main__":
    unittest.main()
