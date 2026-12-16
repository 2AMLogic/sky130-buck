"""Hermetic unit tests for harness/stressmeas.py over synthetic waveforms.

No PDK, no ngspice: gate drives and half-bridge node voltages are built here
with known dead times and terminal voltages; the negative controls are
planted shoot-through, a planted switch-node overvoltage and waveforms with
no transition at all, each of which must come back as a failure or as no
value, never as a pass.

Run: python3 -m unittest discover -s sim/tests -t sim/tests
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import stressmeas as sm

PER = 500e-9
DT = 50e-12
VDD = 5.0
EDGE = 1e-9


def ls_voltage(x, t_ls_off, t_ls_on, level):
    """LS on-voltage: high, falling through 50 % at ``t_ls_off``, low, rising
    through 50 % at ``t_ls_on``, high to the end of the period."""
    if x < t_ls_off - EDGE / 2:
        return level
    if x < t_ls_off + EDGE / 2:
        return level * (1.0 - (x - (t_ls_off - EDGE / 2)) / EDGE)
    if x < t_ls_on - EDGE / 2:
        return 0.0
    if x < t_ls_on + EDGE / 2:
        return level * ((x - (t_ls_on - EDGE / 2)) / EDGE)
    return level


def hs_voltage(x, t_hs_on, t_hs_off, level):
    """HS on-voltage: low, rising through 50 % at ``t_hs_on``, high, falling
    through 50 % at ``t_hs_off``."""
    if x < t_hs_on - EDGE / 2:
        return 0.0
    if x < t_hs_on + EDGE / 2:
        return level * ((x - (t_hs_on - EDGE / 2)) / EDGE)
    if x < t_hs_off - EDGE / 2:
        return level
    if x < t_hs_off + EDGE / 2:
        return level * (1.0 - (x - (t_hs_off - EDGE / 2)) / EDGE)
    return 0.0


def gate_waveforms(td_ls_hs=3e-9, td_hs_ls=3e-9, n=4, dt=DT, level=VDD):
    """On-voltages of a half bridge over ``n`` periods. Per period: the LS is
    on at the start and turns off at 20 ns; the HS turns on ``td_ls_hs``
    later (50 % points), stays on for 180 ns; the LS turns back on
    ``td_hs_ls`` after the HS turns off. A negative dead time is
    shoot-through."""
    t, hs, ls = [], [], []
    for k in range(round(n * PER / dt) + 1):
        x = k * dt
        base = x - (x % PER)
        t_ls_off = base + 20e-9
        t_hs_on = t_ls_off + td_ls_hs
        t_hs_off = base + 200e-9
        t_ls_on = t_hs_off + td_hs_ls
        t.append(x)
        hs.append(hs_voltage(x, t_hs_on, t_hs_off, level))
        ls.append(ls_voltage(x, t_ls_off, t_ls_on, level))
    return t, hs, ls


class GateDriveTest(unittest.TestCase):
    def test_polarity_by_device_kind(self):
        self.assertEqual(sm.gate_drive([2.0, 3.0], [1.0, 1.0], "nmos"), [1.0, 2.0])
        self.assertEqual(sm.gate_drive([2.0, 3.0], [1.0, 1.0], "pmos"), [-1.0, -2.0])
        with self.assertRaises(ValueError):
            sm.gate_drive([2.0], [1.0], "bjt")


class DeadTimeTest(unittest.TestCase):
    def measure(self, t, hs, ls, vth=VDD / 2):
        return sm.dead_time(t, hs, ls, vth, vth, PER, 4 * PER)

    def test_known_dead_times_without_overlap(self):
        r = self.measure(*gate_waveforms(3e-9, 4e-9))
        self.assertEqual(r["overlap_s"], 0.0)
        self.assertEqual(r["n_pairs"], [3, 3])
        self.assertAlmostEqual(r["min_s"], 3e-9, delta=1e-12)
        self.assertAlmostEqual(r["max_s"], 4e-9, delta=1e-12)
        self.assertAlmostEqual(r["td_hs_off_to_ls_on_s"][0], 4e-9, delta=1e-12)

    def test_shoot_through_overlaps_and_mispairs_to_the_next_cycle(self):
        t, hs, ls = gate_waveforms(-3e-9, 3e-9)
        r = self.measure(t, hs, ls)
        self.assertGreater(r["overlap_s"], 1e-9)
        self.assertAlmostEqual(r["max_s"], PER - 3e-9, delta=1e-12)
        self.assertGreater(r["max_s"], 6e-9)

    def test_overlap_between_saved_samples_is_counted(self):
        # Linear 1 ns ramps saved only at their ends: HS on-voltage 1.8 -> 0.6
        # crosses 0.9 V at 0.75 ns, LS 0.6 -> 1.8 at 0.25 ns, so both are on
        # from 0.25 to 0.75 ns although no saved sample has both on.
        t = [0.0, 1e-9, 2e-9]
        hs, ls = [1.8, 0.6, 0.6], [0.6, 1.8, 1.8]
        r = sm.dead_time(t, hs, ls, 0.9, 0.9, 0.0, 2e-9)
        self.assertAlmostEqual(r["overlap_s"], 0.5e-9, delta=1e-15)

    def test_overlap_follows_each_devices_own_threshold(self):
        t = [0.0, 1e-9]
        # HS 1.8 -> 0.0 is above 1.5 until 1/6 ns; LS 0 -> 1.8 above 0.9 from 0.5 ns: no overlap.
        r = sm.dead_time(t, [1.8, 0.0], [0.0, 1.8], 1.5, 0.9, 0.0, 1e-9)
        self.assertEqual(r["overlap_s"], 0.0)
        # With LS above 0.18 from 0.1 ns the two overlap from 0.1 to 1/6 ns.
        r = sm.dead_time(t, [1.8, 0.0], [0.0, 1.8], 1.5, 0.18, 0.0, 1e-9)
        self.assertAlmostEqual(r["overlap_s"], 1e-9 / 6 - 0.1e-9, delta=1e-15)

    def test_threshold_moves_the_answer(self):
        lo = self.measure(*gate_waveforms(3e-9, 3e-9), vth=0.5)
        hi = self.measure(*gate_waveforms(3e-9, 3e-9), vth=4.5)
        self.assertAlmostEqual(lo["min_s"], 2.2e-9, delta=1e-12)
        self.assertAlmostEqual(hi["min_s"], 3.8e-9, delta=1e-12)
        self.assertNotEqual(lo["td_hs_off_to_ls_on_s"][0], hi["td_hs_off_to_ls_on_s"][0])

    def test_no_transition_is_no_value(self):
        n = 1000
        flat = [0.0] * n
        r = self.measure([k * DT for k in range(n)], flat, flat)
        self.assertEqual(r["n_pairs"], [0, 0])
        self.assertIsNone(r["min_s"])
        self.assertIsNone(r["max_s"])
        self.assertEqual(r["overlap_s"], 0.0)


class TerminalMappingTest(unittest.TestCase):
    def test_terminals_are_named_by_source_drain_gate_with_distinct_values(self):
        # A PMOS high side: source on the 3.3 V rail, drain at the switch
        # node (0.5 V), gate low. Vgs, Vgd and Vds all differ, so a swapped
        # source/drain or gate/drain pair shows up as the wrong number.
        t = [0.0, 1.0]
        peaks = sm.terminal_peaks(t, [3.3, 3.3], [0.5, 0.5], [0.0, 0.0])
        self.assertAlmostEqual(peaks["vgs"]["signed_v"], -3.3)
        self.assertAlmostEqual(peaks["vgd"]["signed_v"], -0.5)
        self.assertAlmostEqual(peaks["vds"]["signed_v"], -2.8)
        swapped = sm.terminal_peaks(t, [0.5, 0.5], [3.3, 3.3], [0.0, 0.0])
        self.assertAlmostEqual(swapped["vgs"]["abs_v"], 0.5)
        self.assertAlmostEqual(swapped["vgd"]["abs_v"], 3.3)

    def test_a_non_finite_sample_is_refused_not_dropped_from_the_peak(self):
        with self.assertRaisesRegex(ValueError, "non-finite"):
            sm.terminal_peaks([0.0, 1.0, 2.0], [0.0] * 3, [1.0, float("nan"), 1.0], [0.0] * 3)


class OnLevelTest(unittest.TestCase):
    def test_edges_are_excluded_and_short_runs_ignored(self):
        y = [0.1, 0.5, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 7.0, 0.0, 9.9]
        on = [False, False] + [True] * 9 + [False, True]
        self.assertAlmostEqual(sm.on_level(y, on), 5.0)
        self.assertIsNone(sm.on_level([1.0, 1.0, 1.0], [True, True, True]))
        self.assertIsNone(sm.on_level([1.0], [False]))
        with self.assertRaises(ValueError):
            sm.on_level([1.0, 2.0], [True])


class TerminalTest(unittest.TestCase):
    def test_voltages_and_peaks_with_sign_and_time(self):
        t = [0.0, 1.0, 2.0]
        source, drain, gate = [5.0, 5.0, 5.0], [0.2, 4.8, -0.3], [5.0, 0.0, 5.3]
        v = sm.terminal_voltages(source, drain, gate)
        for got, want in zip(v["vgs"], [0.0, -5.0, 0.3]):
            self.assertAlmostEqual(got, want)
        for got, want in zip(v["vds"], [-4.8, -0.2, -5.3]):
            self.assertAlmostEqual(got, want)
        for got, want in zip(v["vgd"], [4.8, -4.8, 5.6]):
            self.assertAlmostEqual(got, want)
        peaks = sm.terminal_peaks(t, source, drain, gate)
        self.assertEqual(peaks["vgs"]["abs_v"], 5.0)
        self.assertEqual(peaks["vgs"]["signed_v"], -5.0)
        self.assertEqual(peaks["vgs"]["t_s"], 1.0)
        self.assertEqual(peaks["vgd"]["abs_v"], 5.6)
        self.assertEqual(peaks["vgd"]["t_s"], 2.0)
        self.assertEqual(peaks["vds"]["abs_v"], 5.3)

    def test_length_mismatch_is_an_error(self):
        with self.assertRaises(ValueError):
            sm.terminal_peaks([0.0, 1.0], [0.0, 1.0], [0.0, 1.0], [0.0])

    def test_planted_switch_node_overvoltage_is_the_peak(self):
        n = 400
        t = [k * DT for k in range(n)]
        vin, gnd, gh, gl = [5.0] * n, [0.0] * n, [5.0] * n, [0.0] * n
        sw = [0.0] * n
        peaks = sm.terminal_peaks(t, vin, sw, gh)
        self.assertAlmostEqual(peaks["vds"]["abs_v"], 5.0)
        self.assertLessEqual(max(p["abs_v"] for p in peaks.values()), 5.5)
        sw[n // 2] = 6.3
        peaks = sm.terminal_peaks(t, gnd, sw, gl)
        self.assertAlmostEqual(peaks["vds"]["abs_v"], 6.3)
        self.assertGreater(peaks["vds"]["abs_v"], 5.5)


if __name__ == "__main__":
    unittest.main()
