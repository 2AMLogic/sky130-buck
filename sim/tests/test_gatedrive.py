"""Hermetic unit tests for harness/gatedrive.py: the netlists as the DUT, the
voltage-domain rule, the dead-time/overlap/charge measures on synthetic
waveforms, the signed-window check, the negative-control transform and the
deck set. The one test that needs klt, xschem and the pinned PDK (the
committed driver netlist against its schematic) skips itself when any is
missing.

Run: python3 -m unittest discover -s sim/tests -t sim/tests
"""

from __future__ import annotations

import datetime
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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

    def test_stuck_on_switches_overlap_but_do_not_commutate(self):
        waves = synthetic(8e-9)
        waves["hg"] = [0] * len(waves["t"])
        waves["lg"] = [VIN] * len(waves["t"])
        edge = gatedrive.commutation(waves, self.vth, gatedrive.CMD_RISE, "hs")
        self.assertGreater(edge["overlap_s"], 0)
        self.assertFalse(edge["valid"])
        point = {"integrity_ok": False, "periods": [{"rise": edge, "fall": edge}]}
        self.assertFalse(gatedrive.overlap_failed(point))


class PeriodTest(unittest.TestCase):
    def test_late_change_and_startup_peak_survive_analysis(self):
        vin = 5.5
        t = [k * 1e-9 for k in range(round(gatedrive.TSTOP / 1e-9) + 1)]
        data = {name: [0.0] * len(t) for name in gatedrive.WAVE_NAMES}
        data["t"], data["vin"] = t, [vin] * len(t)
        for k, time in enumerate(t):
            index, phase = divmod(time - gatedrive.T_RISE, gatedrive.TPER)
            phase_ns = phase * 1e9
            hs_drive = 5.35 if index == 0 else 5.2 if index == 4 else 4.9
            data["hg"][k] = vin - (hs_drive if 10 < phase_ns < 260 else 0)
            data["lg"][k] = 5.0 if phase_ns < 5 or phase_ns > 270 else 0.0
            data["vssh"][k] = vin - hs_drive
            data["i_vin"][k] = -0.001 if index == 4 else -0.0005
        spec = {"id": "synthetic", "corner": "tt", "vin": vin, "load": 0, "tag": ""}
        probe = {"vg": [0, 2], "i_ls": [0, 40e-6], "i_hs": [0, 40e-6]}
        result = gatedrive.analyze(spec, probe, data, {}, [])
        self.assertEqual(result["integrity_failures"], [])
        self.assertAlmostEqual(result["startup"]["hs_drive_max_v"], 5.35)
        self.assertAlmostEqual(result["periods"][1]["hs_drive_max_v"], 4.9)
        self.assertAlmostEqual(result["periods"][4]["hs_drive_max_v"], 5.2)
        self.assertIn("hs_drive_max_v", result["varying"])
        self.assertIn("p_drive_w", result["varying"])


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
    good = {"w0_vds_lo": 0.0, "w0_vds_hi": 5.0, "w0_vgs_lo": 0.0, "w0_vgs_hi": 5.0,
            "w0_vds_lo_at": 0.0, "w0_vds_hi_at": 2e-9, "w0_vgs_lo_at": 1e-9, "w0_vgs_hi_at": 0.0}

    def test_inside_the_window(self):
        _, excursions = gatedrive.signed_windows(self.good, self.device)
        self.assertEqual(excursions, [])

    def test_signed_excursions_are_listed(self):
        _, got = gatedrive.signed_windows(dict(self.good, w0_vds_lo=-0.6, w0_vgs_hi=5.7), self.device)
        self.assertEqual([(x["pair"], x["bound"]) for x in got], [("vds", "min"), ("vgs", "max")])
        self.assertAlmostEqual(got[0]["excess_v"], 0.6)

    def test_sub_millivolt_excursion_is_preserved_with_its_time(self):
        minima, excursions = gatedrive.signed_windows(dict(self.good, w0_vgs_lo=-0.000497067), self.device)
        self.assertEqual(minima["XN"]["vgs"]["min_v"], -0.000497067)
        self.assertEqual(excursions[0]["excess_v"], 0.000497067)
        self.assertEqual(excursions[0]["at_s"], 1e-9)

    def test_missing_trace_is_not_a_pass(self):
        with self.assertRaises(gatedrive.BenchError):
            gatedrive.signed_windows({}, self.device)


class RunTest(unittest.TestCase):
    def test_missing_simulator_is_an_error(self):
        with (patch.object(gatedrive.buck, "resolve_environment", side_effect=gatedrive.buck.SmokeSkip("ngspice")),
              patch.object(sys, "stderr", io.StringIO()) as stderr):
            self.assertEqual(gatedrive.run_gatedrive(), 1)
            self.assertIn("error: ngspice", stderr.getvalue())

    def test_missing_decks_keep_diagnostics_and_never_update_latest(self):
        specs = [{"id": "first"}, {"id": "second"}]
        started = datetime.datetime.now(datetime.timezone.utc)
        with tempfile.TemporaryDirectory() as temp:
            experiment = Path(temp)
            records = experiment / "records"
            records.mkdir()
            latest = records / "LATEST"
            latest.write_text("existing\n")
            have = {"first": (experiment, "")}
            point = {"id": "first", "tag": "", "integrity_ok": True}
            for raw in ({}, have):
                with (self.subTest(raw=raw), patch.object(gatedrive, "EXPERIMENT_DIR", experiment),
                      patch.object(gatedrive, "_read", return_value=point)):
                    status = gatedrive.finish_run(experiment, specs, raw, [], {}, started, True, io.StringIO())
                    self.assertEqual(status, 1)
                    errors = json.loads((experiment / "incomplete.json").read_text())["errors"]
                    self.assertIn("second: did not complete", errors)
                    self.assertEqual(latest.read_text(), "existing\n")
                    self.assertEqual(list(records.iterdir()), [latest])

    def test_renderer_error_does_not_leave_a_record(self):
        started = datetime.datetime.now(datetime.timezone.utc)
        meta = {"git": {"short": "abcdef0"}}
        with tempfile.TemporaryDirectory() as temp, patch.object(gatedrive, "EXPERIMENT_DIR", Path(temp)):
            with self.assertRaisesRegex(gatedrive.BenchError, "needs the main deck grid"):
                gatedrive.publish_record(Path(temp), [], {}, [], meta, started)
            self.assertFalse((Path(temp) / "records").exists())
            markers = list(Path(temp).glob("corners/*/INCOMPLETE*"))
            self.assertEqual(len(markers), 1)
            self.assertIn("needs the main deck grid", markers[0].read_text())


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
