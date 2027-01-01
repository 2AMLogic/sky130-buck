"""Hermetic unit tests for harness/gatedrive.py: the netlists as the DUT, the
voltage-domain rule, the dead-time/overlap/charge measures on synthetic
waveforms, the signed-window check, the negative-control transform and the
deck set. The netlist and checkpoint integration tests skip themselves
when the required tools are missing.

Run: python3 -m unittest discover -s sim/tests -t sim/tests
"""

from __future__ import annotations

import datetime
import gzip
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
from harness.pdk import Pdk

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
        self.assertAlmostEqual(r["edge_on_10_s"], gatedrive.CMD_RISE + 8.4e-9, delta=1e-12)
        self.assertAlmostEqual(r["edge_on_90_s"], gatedrive.CMD_RISE + 11.6e-9, delta=1e-12)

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
    def trace(self, overlap=False):
        vin = 5.5
        t = [k * 1e-9 for k in range(round(gatedrive.TSTOP / 1e-9) + 1)]
        data = {name: [0.0] * len(t) for name in gatedrive.WAVE_NAMES}
        data["t"], data["vin"] = t, [vin] * len(t)
        for k, time in enumerate(t):
            index, phase = divmod(time - gatedrive.T_RISE, gatedrive.TPER)
            phase_ns = phase * 1e9
            hs_drive = 5.35 if index == 0 else 5.2 if index == 4 else 4.9
            data["hg"][k] = vin - (hs_drive if 10 < phase_ns < 260 else 0)
            data["lg"][k] = 5.0 if phase_ns < (15 if overlap else 5) or phase_ns > 270 else 0.0
            data["vssh"][k] = vin - hs_drive
            data["i_vin"][k] = -0.001 if index == 4 else -0.0005
        spec = {"id": "synthetic", "corner": "tt", "vin": vin, "load": 0, "tag": ""}
        probe = {"vg": [0, 2], "i_ls": [0, 40e-6], "i_hs": [0, 40e-6]}
        return spec, probe, data

    def test_late_change_and_startup_peak_survive_analysis(self):
        spec, probe, data = self.trace()
        result = gatedrive.analyze(spec, probe, data, {}, [])
        self.assertEqual(result["integrity_failures"], [])
        self.assertAlmostEqual(result["startup"]["hs_drive_max_v"], 5.35)
        self.assertAlmostEqual(result["periods"][1]["hs_drive_max_v"], 4.9)
        self.assertAlmostEqual(result["periods"][4]["hs_drive_max_v"], 5.2)
        self.assertIn("hs_drive_max_v", result["varying"])
        self.assertIn("p_drive_w", result["varying"])

    @staticmethod
    def extrema_lines(devices):
        # Give each indexed probe a distinct voltage, as in ngspice's
        # separate full-precision print and MIN_AT/MAX_AT output.
        for i, device in enumerate(devices):
            for pair in ("vgs", "vds", "vbs"):
                if device[pair[1]] != device[pair[2]]:
                    for bound in ("lo", "hi"):
                        name = f"m_w{i}_{pair}_{bound}"
                        yield f"{name} = {i / 100}"
                        yield f"{name}_at = 2e-9 with= 0"

    def test_control_uses_staged_probe_order_and_verified_extrema_only(self):
        spec, probe, data = self.trace(overlap=True)
        spec.update(tag="nodt", temp=27, tstep=gatedrive.TSTEP)
        with (tempfile.TemporaryDirectory() as temp,
              patch.object(gatedrive.buckmeas, "read_wrdata", side_effect=[probe, data] * 2)):
            work = Path(temp)
            inputs = gatedrive.stage_inputs(work / "decks")
            deck = gatedrive.compose_deck(spec, "lib", inputs)
            devices = inputs.devices["gate_driver_nodt.spice"]
            measurements = list(self.extrema_lines(devices))
            unit_dir = work / spec["id"]
            unit_dir.mkdir()
            output = unit_dir / "extrema.txt"
            output.write_text("\n".join(measurements))
            stale = "\n".join(f"{line.split()[0]} = 1e-9" for line in measurements)
            (unit_dir / "stdout.bin").write_text(stale)
            unit = {"status": "pass", "id": spec["id"], "stdout": "stdout.bin", "resumed": True}
            raw = gatedrive.collected_units(work, {"units": [unit]})

            lines = gatedrive.DRIVER.read_text().splitlines()
            a, b = [i for i, line in enumerate(lines) if line.startswith(("XM_LS_N1 ", "XM_SHUNT "))]
            lines[a], lines[b] = lines[b], lines[a]
            edited = work / "edited.spice"
            edited.write_text("\n".join(lines))
            with patch.object(gatedrive, "DRIVER", edited):
                self.assertEqual(gatedrive.compose_deck(spec, "lib", inputs), deck)
                rows, errors = gatedrive.collect_results([spec], raw, inputs)
            self.assertEqual(errors, [])
            extrema = rows[0]["device_extrema"]
            for i, device in enumerate(devices):
                if device["name"] in ("XM_LS_N1", "XM_SHUNT"):
                    self.assertEqual(extrema[device["name"]]["vgs"]["max_v"], i / 100)
                    self.assertEqual(extrema[device["name"]]["vgs"]["max_at_s"], 2e-9)

            output.write_text("\n".join(measurements[:-1]))
            rows, errors = gatedrive.collect_results([spec], raw, inputs)
            self.assertEqual(rows, [])
            self.assertIn("extrema.txt", errors[0])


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

    def test_control_measures_the_gates_on_the_planted_copy(self):
        spec = gatedrive.make_specs(False, True)[0]
        with tempfile.TemporaryDirectory() as temp:
            inputs = gatedrive.stage_inputs(Path(temp) / "decks")
        devices = inputs.devices["gate_driver.spice"]
        planted = inputs.devices["gate_driver_nodt.spice"]
        deck = gatedrive.compose_deck(spec, "lib", inputs)
        changed = [i for i, d in enumerate(devices) if d["g"] in ("xdrv.hg_ok", "xdrv.lg_ok")]
        self.assertEqual(len(changed), 4)
        for i in changed:
            self.assertEqual(planted[i]["g"], "vdrv")
            if planted[i]["s"] == "vdrv":
                self.assertNotIn(f"m_w{i}_vgs", deck)  # tied pair
            else:
                self.assertIn(f"let pair_v = v(vdrv)-0\nlet m_w{i}_vgs_lo", deck)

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

    def test_gate_limit_is_signed_inclusive_and_keeps_small_excesses(self):
        extrema = {"XHS": {"vgs": {"min_v": -5.00001, "min_at_s": 1e-9}},
                   "XLS": {"vgs": {"max_v": 5.0, "max_at_s": 2e-9}}}
        hs, = gatedrive.drive_excursions(extrema)
        self.assertEqual((hs["device"], hs["value_v"], hs["at_s"]), ("XHS", 5.00001, 1e-9))
        extrema["XHS"]["vgs"]["min_v"] = -5.0
        extrema["XLS"]["vgs"]["max_v"] = 5.00002
        ls, = gatedrive.drive_excursions(extrema)
        self.assertEqual((ls["device"], ls["value_v"], ls["at_s"]), ("XLS", 5.00002, 2e-9))

    def test_reverse_intervals_include_trace_boundaries_and_peak_gate_state(self):
        data = {"t": [0, 1, 2, 3, 4], "vin": [3] * 5, "sw": [-0.5, 0.5, 3.5, 2.5, -0.1],
                "hg": [3] * 5, "lg": [3, 0, 0, 0, 3], "id_ls": [-0.2] * 5, "id_hs": [0] * 5,
                "i_dls": [0] * 5, "i_dhs": [0, 0, 0.25, 0, 0]}
        vth = {"hs": 1, "ls": 1}
        first, last = gatedrive.reverse_intervals(data, vth, "ls")
        self.assertEqual((first["start_s"], first["duration_s"], first["peak_vds_v"]), (0, 0.5, -0.5))
        self.assertTrue(first["gate_on_at_peak"])
        self.assertEqual(first["channel_abs_at_peak_a"], 0.2)
        self.assertEqual(last["start_s"] + last["duration_s"], 4)
        high, = gatedrive.reverse_intervals(data, vth, "hs")
        self.assertAlmostEqual(high["start_s"], 1 + 2.5 / 3)
        self.assertAlmostEqual(high["duration_s"], 2 / 3)
        self.assertEqual(high["peak_vds_v"], 0.5)
        self.assertFalse(high["gate_on_at_peak"])
        self.assertEqual(high["standin_diode_at_peak_a"], 0.25)


class ExcerptTest(unittest.TestCase):
    def test_worst_hs_ignores_controls_and_refinements_and_keeps_period(self):
        def row(tag, widths):
            return {"id": "deck" + tag, "tag": tag,
                    "periods": [{"number": i, "rise": {"edge_on_s": w}} for i, w in enumerate(widths, 1)]}

        key, p = gatedrive.worst_hs([row("nodt", [30]), row("fine", [20]), row("", [1, 2, 10, 3])])
        self.assertEqual((key, p["number"]), ("deck", 3))

    def test_excerpt_brackets_endpoint_samples_and_reproduces_crossings(self):
        cmd = gatedrive.CMD_RISE + 2 * gatedrive.TPER
        times = [cmd + ns * 1e-9 for ns in (-30, -6, -4, 10, 15, 80, 99, 101, 130)]
        hg = [5, 5, 5, 5, 1, 0.5, 0.5, 0.5, 0.5]
        with tempfile.TemporaryDirectory() as tmp:
            src, dest = Path(tmp) / "wave.txt", Path(tmp) / "excerpt.gz"
            with src.open("w") as fh:
                for t, gate in zip(times, hg):
                    print(t, 0, gate, *([0] * (len(gatedrive.WAVE_NAMES) - 3)), file=fh)
            gatedrive._excerpt(src, dest, (cmd,))
            with gzip.open(dest, "rt") as fh:
                saved = gatedrive.buckmeas.parse_wrdata(fh.read(), gatedrive.WAVE_NAMES)
        self.assertEqual(len(saved["t"]), len(times) - 2)
        start, end = cmd - gatedrive.EDGE_PRE, cmd + gatedrive.EDGE_POST
        self.assertLess(saved["t"][0], start)
        self.assertGreater(saved["t"][-1], end)
        before = gatedrive.edge_crossings(*gatedrive._slice(times, hg, start, end))
        after = gatedrive.edge_crossings(*gatedrive._slice(saved["t"], saved["hg"], start, end))
        for a, b in zip(before, after):
            self.assertAlmostEqual(a, b, delta=1e-18)


class CheckpointTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pdk = Pdk("sky130", self.root, "sky130A", "test", "models.lib")
        (self.root / "SOURCES").write_text("revision A\n")
        self.pdk.model_lib.write_text("library")
        self.spec = gatedrive.make_specs(True, False)[0]

    def launch(self, name, prior=None):
        work = self.root / name
        work.mkdir()
        inputs = gatedrive.stage_inputs(work / "decks")
        return gatedrive.run_klt(self.pdk, [self.spec], inputs, work, "local-parallel", 600,
                                 resume=prior, pdk_version=self.pdk.version)

    def interrupted_run(self):
        # Stop at launch, before a report exists. Completed units must
        # already be bound to the PDK that produced them.
        prior = self.root / "first"
        with (patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("klt", 1)),
              self.assertRaises(subprocess.TimeoutExpired)):
            self.launch("first")
        deck, = json.loads((prior / "gatedrive.request.json").read_text())["decks"]
        self.assertIn(gatedrive.LOCAL_PDK, deck["inputs"])
        self.assertEqual(json.loads((prior / gatedrive.LOCAL_PDK).read_text())["version"], "revision A")
        self.assertEqual(set(deck["outputs"]), {"wave.txt", "vth.txt", "extrema.txt"})
        lines = (prior / deck["deck"]).read_text().splitlines()
        probes = [line for line in lines if line.startswith(("print m_", "meas tran m_"))]
        self.assertTrue(probes)
        self.assertTrue(all(line.endswith(" >> extrema.txt") for line in probes))
        unit = prior / "klt-sim" / deck["id"]
        unit.mkdir(parents=True)
        (unit / "unit.json").write_text("checkpoint")
        return prior

    def test_resume_refuses_changed_or_unrecorded_pdk_before_copying_units(self):
        prior = self.interrupted_run()
        for case in ("revision", "library", "missing"):
            with self.subTest(case=case), patch.object(subprocess, "run") as launch:
                (self.root / "SOURCES").write_text("revision B" if case == "revision" else "revision A")
                self.pdk.model_lib.write_text("different" if case == "library" else "library")
                if case == "missing":
                    (prior / gatedrive.LOCAL_PDK).unlink()
                with self.assertRaisesRegex(gatedrive.BenchError, "checkpoint PDK provenance"):
                    self.launch(case, prior)
                launch.assert_not_called()
                self.assertFalse((self.root / case / "klt-sim").exists())

    def test_matching_checkpoint_is_passed_to_klt_for_verification(self):
        prior = self.interrupted_run()
        with (patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("klt", 1)) as launch,
              self.assertRaises(subprocess.TimeoutExpired)):
            self.launch("next", prior)
        self.assertIn("--resume", launch.call_args.args[0])
        for name in ("first", "next"):
            unit = self.root / name / "klt-sim" / self.spec["id"]
            self.assertEqual((unit / "unit.json").read_text(), "checkpoint")

    @unittest.skipUnless(shutil.which("klt") and shutil.which("ngspice"), "needs klt and ngspice")
    def test_klt_reuses_intact_unit_and_reruns_stale_extrema(self):
        # Exercise klt's real unit.json and output hashes without the PDK.
        circuit = """* checkpoint test
V1 a 0 1
R1 a 0 1k
.control
tran 1n 10n
wrdata vth.txt v(a)
wrdata wave.txt v(a)
let m_w0_vgs_hi = vecmax(v(a))
print m_w0_vgs_hi > extrema.txt
meas tran m_w0_vgs_hi_at MAX_AT v(a) >> extrema.txt
.endc
.end
"""
        with patch.object(gatedrive, "compose_deck", return_value=circuit):
            raw, _ = self.launch("first")
            output = raw[self.spec["id"]] / "extrema.txt"
            expected = output.read_text()
            _, intact = self.launch("intact", self.root / "first")
            self.assertTrue(intact["units"][0]["resumed"])
            output.write_text("m_w0_vgs_hi = 2\nm_w0_vgs_hi_at = 1e-9\n")
            raw, repaired = self.launch("repaired", self.root / "first")
            self.assertFalse(repaired["units"][0]["resumed"])
            self.assertEqual((raw[self.spec["id"]] / "extrema.txt").read_text(), expected)

    def test_resume_refuses_different_request_before_copying_outputs(self):
        (self.root / "gatedrive.request.json").write_text('{"backend":"batch"}')
        with self.assertRaisesRegex(gatedrive.BenchError, "checkpoint request differs"):
            self.launch("new", self.root)
        self.assertFalse((self.root / "new" / "klt-sim").exists())

    def test_resume_requires_local_parallel_and_pinned_environment(self):
        for kwargs in ({"backend": "batch"}, {"backend": "local-parallel", "allow_toolchain_drift": True}):
            with self.subTest(kwargs=kwargs), patch.object(sys, "stderr", io.StringIO()) as stderr:
                self.assertEqual(gatedrive.run_gatedrive(resume="unused", **kwargs), 2)
                self.assertIn("--resume", stderr.getvalue())


class RunTest(unittest.TestCase):
    def test_missing_simulator_is_an_error(self):
        with (patch.object(gatedrive.buck, "resolve_environment", side_effect=gatedrive.buck.SmokeSkip("ngspice")),
              patch.object(sys, "stderr", io.StringIO()) as stderr):
            self.assertEqual(gatedrive.run_gatedrive(), 1)
            self.assertIn("error: ngspice", stderr.getvalue())

    def test_missing_decks_keep_diagnostics_and_never_update_latest(self):
        specs = [{"id": "first", "tag": ""}, {"id": "second", "tag": ""}]
        started = datetime.datetime.now(datetime.timezone.utc)
        with tempfile.TemporaryDirectory() as temp:
            experiment = Path(temp)
            records = experiment / "records"
            records.mkdir()
            latest = records / "LATEST"
            latest.write_text("existing\n")
            have = {"first": experiment}
            inputs = gatedrive.stage_inputs(experiment / "decks")
            point = {"id": "first", "tag": "", "integrity_ok": True}
            for raw in ({}, have):
                with (self.subTest(raw=raw), patch.object(gatedrive, "EXPERIMENT_DIR", experiment),
                      patch.object(gatedrive, "_read", return_value=point)):
                    status = gatedrive.finish_run(experiment, specs, raw, inputs, {}, started, True, io.StringIO())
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

    def test_controls_and_refinements_match_the_original_spot_points(self):
        specs = gatedrive.make_specs(False, False)
        controls = [s for s in specs if s["tag"] == "nodt"]
        self.assertEqual(controls, gatedrive.make_specs(False, True))
        self.assertEqual(len(controls), 15)
        fine = [s for s in specs if s["tag"] == "fine"]
        self.assertEqual(len(fine), 6)
        self.assertTrue(all(s["tstep"] == 0.05e-9 for s in fine))
        spots = {s["id"] for s in gatedrive.make_specs(True, False)}
        self.assertEqual({s["id"].removesuffix("_fine") for s in fine}, spots)
        self.assertEqual({s["id"].removesuffix("_nodt") for s in controls if abs(s["load"]) == .25}, spots)


if __name__ == "__main__":
    unittest.main()
