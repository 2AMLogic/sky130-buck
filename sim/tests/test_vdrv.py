"""Tests for the VDRV-clamp benches (sim/harness/vdrv.py), with optional
single-point checks against the pinned PDK and ngspice. They read the
committed design netlist so an incompatible edit fails before recording."""

from __future__ import annotations

import cmath
import csv
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness import (buck, cli, runner, vdrv, vdrv_compare, vdrv_events, vdrv_margins, vdrv_ramps,
                     vdrv_ready)
from harness.corners import PvtPoint
from harness.pdk import Pdk
from harness.report import analyze_results, matrix_conformance
from harness.runner import PointResult, compose_deck
from harness.testbench import FORBIDDEN_DIRECTIVES, directive_kind, freeze, validate_netlist


def _lines(block: str) -> list[str]:
    return [ln for ln in block.splitlines() if ln.strip() and not ln.lstrip().startswith("*")]


class DutTests(unittest.TestCase):
    def test_design_netlist_is_an_includable_block(self) -> None:
        block = vdrv.dut_block()
        self.assertTrue(block.startswith("** klt-netlist-inputs:"))
        self.assertIn(f".subckt {vdrv.DUT_SUBCKT} ", block)
        self.assertTrue(block.rstrip().endswith(".ends"))
        self.assertNotIn("\n.end\n", block)
        self.assertEqual(block, vdrv.DUT_PATH.read_text(encoding="utf-8"))

    def test_every_mosfet_is_5v_and_parsed(self) -> None:
        devices = vdrv.mos_devices()
        names = [d["name"] for d in devices]
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("xm_pass", names)
        for dev in devices:
            self.assertIn(dev["kind"], ("nfet", "pfet"))
        self.assertIn(
            f"XM_PASS {' '.join(devices[[d['name'] for d in devices].index('xm_pass')][k] for k in 'dgsb')}"
            " sky130_fd_pr__pfet_g5v0d10v5",
            vdrv.dut_block(),
        )
        # no core device anywhere in the DUT
        self.assertNotIn("_01v8", vdrv.dut_block())

    def test_sha256_tracks_the_file(self) -> None:
        import hashlib
        self.assertEqual(vdrv.dut_sha256(), hashlib.sha256(vdrv.dut_block().encode()).hexdigest())


class PortOrderTests(unittest.TestCase):
    """The bench must bind each DUT pin to the node of the same name: a
    positional swap forces the supply onto the clamp's output."""

    def test_instance_order_is_the_subckt_order(self) -> None:
        header = next(ln for ln in vdrv.dut_block().splitlines()
                      if ln.startswith(f".subckt {vdrv.DUT_SUBCKT} "))
        ports = [p.lower() for p in header.split()[2:]]
        for slug, build in vdrv.EXPERIMENTS.items():
            with self.subTest(slug=slug):
                body = build().captured_netlist().decode().split(".ends\n", 1)[1]
                xdut = next(ln for ln in body.splitlines() if ln.startswith("Xdut "))
                self.assertEqual(xdut.split()[1:-1], ["0" if p == "vgnd" else p for p in ports])
                self.assertIn("\nVvin vin 0 ", "\n" + body)

    def test_ports_follow_a_reorder_and_refuse_a_rename(self) -> None:
        self.assertEqual(vdrv.dut_ports(".subckt vdrv_clamp VIN VGND VDRV VREF\n.ends\n"),
                         ("vin", "vgnd", "vdrv", "vref"))
        with self.assertRaises(ValueError):
            vdrv.dut_ports(".subckt vdrv_clamp VOUT VREF VIN VGND\n.ends\n")

    def test_mosfet_parse_fails_closed(self) -> None:
        good = "XA d g s b sky130_fd_pr__nfet_g5v0d10v5 L=1\n+ W=2\n"
        self.assertEqual([d["name"] for d in vdrv.mos_devices(good)], ["xa"])
        for bad in ("XB d g s b sky130_fd_pr__nfet_01v8 L=1\n", "M1 d g s b model L=1\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                vdrv.mos_devices(good + bad)


class FragmentTests(unittest.TestCase):
    def test_fragment_is_the_dut_verbatim_then_stimulus(self) -> None:
        dut = vdrv.dut_block().rstrip("\n")
        for slug, build in vdrv.EXPERIMENTS.items():
            with self.subTest(slug=slug):
                tb = build()
                text = tb.captured_netlist().decode()
                self.assertTrue(text.startswith(dut + "\n"))
                self.assertEqual(text.count(".subckt "), 1)

    def test_fragment_discipline(self) -> None:
        for slug, build in vdrv.EXPERIMENTS.items():
            with self.subTest(slug=slug):
                tb = build()
                validate_netlist(tb)  # raises on a forbidden directive or reserved param
                body = tb.captured_netlist().decode().split(".ends\n", 1)[1]
                for line in _lines(body):
                    self.assertNotIn(directive_kind(line.split()[0]), FORBIDDEN_DIRECTIVES)

    def test_measurements_and_checks_agree(self) -> None:
        for slug, build in vdrv.EXPERIMENTS.items():
            with self.subTest(slug=slug):
                tb = build()
                self.assertTrue(tb.measure)
                for name, expr in tb.measure.items():
                    self.assertTrue(name.replace("_", "").isalnum(), name)
                    self.assertEqual(name, name.lower())
                    self.assertTrue(expr.strip())
                self.assertEqual(len(tb.measure), len(set(tb.measure)))
                # every check names a measurement the bench takes (a row
                # nothing measures would be skipped silently by the grader)
                self.assertTrue(set(tb.checks) <= set(tb.measure), set(tb.checks) - set(tb.measure))
                self.assertGreaterEqual(len(tb.checks), 4 * 2 * len(vdrv.mos_devices()))

    def test_control_block_reads_measurements_in_order(self) -> None:
        # the runner's own `let m_<name> = <expression>` lines come after the
        # analyses, so each expression must name a meas id or a vector the
        # analyses created before any `meas`
        for slug, build in vdrv.EXPERIMENTS.items():
            with self.subTest(slug=slug):
                tb = build()
                lets = [ln.split()[1] for ln in tb.analyses if ln.startswith("let ")]
                meas = [ln.split()[2] for ln in tb.analyses if ln.startswith("meas ")]
                constants = [ln.split()[1] for ln in tb.captured_netlist().decode().splitlines()
                             if ln.startswith(".csparam ")]
                first_meas = next((i for i, ln in enumerate(tb.analyses) if ln.startswith("meas ")), len(tb.analyses))
                for ln in tb.analyses[:first_meas]:
                    if ln.startswith("meas "):
                        self.fail("a meas precedes a let")
                for name, expr in tb.measure.items():
                    token = expr.lstrip("-")
                    if token.startswith("abs("):
                        measured, target = token[4:-1].split(" - ")
                        self.assertIn(measured, meas)
                        self.assertIn(target, constants)
                        continue
                    # an `op` bench reads node voltages directly
                    self.assertTrue(token in lets or token in meas or token in constants
                                    or token.startswith(("v(", "i(")), (name, expr))
                    if token in lets:
                        idx = next(i for i, ln in enumerate(tb.analyses) if ln.startswith(f"let {token} "))
                        self.assertLess(idx, first_meas, f"{name}: {token} defined after a meas")


class LoopBenchTests(unittest.TestCase):
    def test_one_card_edit_and_every_load_measured(self) -> None:
        tb = vdrv.LOOP_EXPERIMENTS["loop-ac"]()
        validate_netlist(tb)
        dut, body = tb.captured_netlist().decode().split(".ends\n", 1)
        self.assertEqual(dut.replace(vdrv.AC_BREAK[1], vdrv.AC_BREAK[0]) + ".ends\n",
                         vdrv.dut_block().rstrip("\n") + "\n")
        self.assertIn("Vinj xdut.fb_in xdut.fb DC 0 AC 1", body)
        self.assertIn("Iinj 0 xdut.fb DC 0 AC 0", body)
        self.assertEqual(tb.analyses.count("alter @iinj[acmag] = 1"), len(vdrv.AC_LOADS_A))
        self.assertEqual(tb.analyses.count("alter @vinj[acmag] = 1"), len(vdrv.AC_LOADS_A))
        for tag, amps in vdrv.AC_LOADS_A.items():
            self.assertIn(f"alter iload dc = {amps:g}", tb.analyses)
            self.assertEqual(tb.checks[f"{tag}_pm_deg"]["min"], vdrv.AC_PM_MIN_DEG)
            # each analysis makes its own plot: the scalar must be kept global
            self.assertIn(f"let const.{tag}_pm_deg = {tag}_pm_deg", tb.analyses)
        self.assertTrue(set(tb.checks) <= set(tb.measure))
        self.assertEqual(len(vdrv.grid_for("loop-ac")), 60)

    def test_baseline_uses_archived_dut_with_identical_stimulus_and_analysis(self):
        old = vdrv.LOOP_EXPERIMENTS["loop-ac-baseline"]()
        new = vdrv.LOOP_EXPERIMENTS["loop-ac"]()
        archived = json.loads((vdrv.BASELINE_DC_BUNDLE / "tb.json").read_text())
        self.assertEqual(old.evidence.extra["dut_sha256"], archived["dut_sha256"])
        self.assertNotEqual(old.evidence.extra["dut_sha256"], new.evidence.extra["dut_sha256"])
        self.assertEqual(old.analyses, new.analyses)
        self.assertEqual(old.captured_netlist().split(b".ends\n", 1)[1],
                         new.captured_netlist().split(b".ends\n", 1)[1])

    def test_signed_margins_at_crossings_in_both_directions(self):
        # Log gain goes +6 -> -6 -> +6 dB. Phase crosses -180 degrees
        # twice, once in each direction across the principal-angle cut.
        samples = [(f, cmath.rect(10**(db/20), math.radians(phase)))
                   for f, db, phase in [(1, 6, -150), (10, -6, -190), (100, 6, -175)]]
        contacts = vdrv_margins.crossings(samples)
        self.assertEqual(len(contacts["unity"]), 2)
        self.assertEqual(len(contacts["negative-real"]), 2)
        self.assertAlmostEqual(contacts["unity"][0][1], 10)
        self.assertAlmostEqual(contacts["unity"][1][1], -2.5)
        self.assertAlmostEqual(contacts["negative-real"][0][1], 3)
        self.assertAlmostEqual(contacts["negative-real"][1][1], -2)
        self.assertEqual(vdrv_margins.crossings([(1, 0j), (10, 0.2+0j), (100, 0.1-0.1j)]),
                         {"unity": [], "negative-real": []})

    def test_incomplete_loop_trace_cannot_report_an_absent_crossing(self):
        with self.assertRaisesRegex(ValueError, "expected 901"):
            vdrv_margins.response("BEGIN_LOOP ls\n0 1 0.2 -0.1\nEND_LOOP ls\n", "ls")


class TerminalTests(unittest.TestCase):
    def test_terminal_vectors_and_checks(self) -> None:
        devices = vdrv.mos_devices()
        lines, exprs = vdrv.terminal_lines(devices[0], "tran", 1e-6, 2e-6)
        meas_ids = [ln.split()[2] for ln in lines if ln.startswith("meas ")]
        self.assertEqual(sorted(exprs.values()), sorted(meas_ids))
        self.assertEqual(len(meas_ids), 8)
        self.assertIn(" FROM=1e-06 TO=2e-06", lines[1])
        op_lines, op_exprs = vdrv.terminal_lines(devices[0], "op", None, None)
        self.assertEqual(len(op_lines), 4)
        checks = vdrv.terminal_checks(devices)
        self.assertEqual(len(checks), 8 * len(devices))
        self.assertEqual(checks["xm_pass_vgs_min"], {"min": -5.5})
        self.assertEqual(checks["xm_pass_vgs_max"], {"max": 0.0})
        self.assertEqual(checks["xm_biasn1_vds_max"], {"max": 11.0})
        self.assertEqual(checks["xm_biasn1_vbs_min"], {"min": -5.5})
        self.assertEqual(checks["xm_tail_vgd_max"], {"max": 5.5})

    def test_port_and_ground_nodes(self) -> None:
        dev = vdrv.mos_devices()
        pass_dev = next(d for d in dev if d["name"] == "xm_pass")
        self.assertEqual(vdrv._node(pass_dev, "d"), "v(vdrv)")
        self.assertEqual(vdrv._node(pass_dev, "s"), "v(vin)")
        self.assertEqual(vdrv._node(pass_dev, "g"), "v(xdut.ea_out)")
        gnd = {"name": "x", "d": "0", "g": "0", "s": "0", "b": "0", "kind": "nfet"}
        self.assertEqual(vdrv._node(gnd, "d"), "0")


class GridTests(unittest.TestCase):
    def test_grids_and_axes(self) -> None:
        expected = {
            "rail-dc": (60, buck.VIN_POINTS_V),
            "rail-pulse": (60, buck.VIN_POINTS_V),
            "rail-pulse-ls": (30, (3.0, 5.5)),
            "vin-startup": (60, buck.VIN_POINTS_V),
            "vin-ready": (60, buck.VIN_POINTS_V),
            "vin-ready-10ns": (60, buck.VIN_POINTS_V),
            "vin-step": (15, (5.5,)),
        }
        for slug, (n, axis) in expected.items():
            with self.subTest(slug=slug):
                points = vdrv.grid_for(slug)
                self.assertEqual(len(points), n)
                self.assertEqual(sorted({p.vdd for p in points}), sorted(axis))
                for p in points:
                    self.assertIsInstance(p, PvtPoint)
                tb = vdrv.EXPERIMENTS[slug]()
                matrix = matrix_conformance(tb, points, vdrv.AXIS_VIN[slug])
                self.assertTrue(matrix["full"], matrix["missing"])
                # the generic nominal +/- 10 % rule would call these subsets
                self.assertFalse(matrix_conformance(tb, points)["full"])
        self.assertEqual(len(vdrv.grid_for("rail-dc", ["tt", "ss"])), 24)

    def test_generic_recording_gate_requires_three_processes(self):
        tb = vdrv.EXPERIMENTS["rail-dc"]()
        tb.supply_tolerance = 0.1
        with mock.patch.object(cli, "load", return_value=tb), \
                mock.patch.object(cli, "_resolve_pdk"), \
                mock.patch.object(cli, "_toolchain_preflight", return_value=("ngspice-47", {})), \
                mock.patch.object(cli, "_allocate_workspace", return_value=None) as allocate, \
                mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            for corners in ("tt", "tt,ss"):
                err.truncate(0)
                err.seek(0)
                self.assertEqual(cli.main(["run", "bench", "--corners", corners]), 2)
                self.assertIn("at least 3 expected", err.getvalue())
                allocate.assert_not_called()
            cli.main(["run", "bench", "--corners", "tt,ss,ff"])
            allocate.assert_called_once()

    def test_unknown_experiment(self) -> None:
        with self.assertRaises(KeyError):
            vdrv.grid_for("nope")

    def test_three_corners_miss_both_skew_processes(self) -> None:
        tb = vdrv.EXPERIMENTS["rail-dc"]()
        points = vdrv.grid_for("rail-dc", ["tt", "ss", "ff"])
        matrix = matrix_conformance(tb, points, vdrv.AXIS_VIN["rail-dc"])
        self.assertFalse(matrix["full"])
        self.assertIn("process: missing fs, sf", matrix["missing"])
        self.assertEqual(matrix["coverage"]["expected"], 60)
        self.assertEqual(matrix["coverage"]["absent"], 24)

    def test_missing_one_point_is_not_a_full_matrix(self) -> None:
        tb = vdrv.EXPERIMENTS["vin-step"]()
        points = vdrv.grid_for("vin-step")
        matrix = matrix_conformance(tb, points[:-1], vdrv.AXIS_VIN["vin-step"])
        self.assertFalse(matrix["full"])
        self.assertEqual(matrix["coverage"]["absent"], 1)


class PulseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.both = vdrv.EXPERIMENTS["rail-pulse"]()
        cls.ls = vdrv.EXPERIMENTS["rail-pulse-ls"]()

    def test_measured_charges_follow_the_pvt_point_into_the_deck(self):
        pdk = Pdk("sky130", Path("/pdk"), "sky130A", "test", "models.spice")
        point = next(p for p in vdrv.grid_for("rail-pulse") if p.corner_id == "tt_27c_5.50v")
        targets = self.both.point_params[point.corner_id]
        self.assertAlmostEqual(targets["q_hs_pc"], 251.9, places=1)
        self.assertAlmostEqual(targets["q_ls_pc"], 78.33, places=2)
        self.assertEqual(self.ls.point_params[point.corner_id], {"q_ls_pc": targets["q_ls_pc"]})
        self.assertNotEqual(self.both.point_params["tt_27c_5.00v"]["q_hs_pc"], targets["q_hs_pc"])
        self.assertNotEqual(self.both.point_params["ss_125c_5.50v"]["q_hs_pc"], targets["q_hs_pc"])
        manifest = json.loads(self.both.captured_manifest())
        self.assertEqual(manifest["point_params"], self.both.point_params)
        self.assertEqual(manifest["evidence"], self.both.evidence.as_dict())
        self.assertIn(vdrv.POWERSTAGE_RECORD, self.both.evidence.extra["gate_charge_source"])
        deck = compose_deck(self.both, pdk, point)
        for key, value in targets.items():
            self.assertIn(f".param {key}={value}\n", deck)
        with self.assertRaisesRegex(ValueError, "no parameters"):
            compose_deck(self.ls, pdk, next(p for p in vdrv.grid_for("rail-pulse") if p.vdd == 3.3))

    def test_each_pulse_is_measured_and_graded(self):
        for tb, tags in ((self.both, ("hs", "ls")), (self.ls, ("ls",))):
            body = tb.captured_netlist().decode().split(".ends\n", 1)[1]
            self.assertNotIn("B_hs ", body)
            self.assertNotIn("B_ls ", body)
            self.assertEqual("Ihs " in body, "hs" in tags)
            for tag in tags:
                self.assertIn(f"I{tag} vdrv sense_{tag} PULSE(", body)
                for cycle in range(1, vdrv.NCYCLES + 1):
                    charge = f"q_{tag}_{cycle}_pc"
                    err = f"q_{tag}_{cycle}_error_pc"
                    self.assertIn(f"meas tran {charge} INTEG current_{tag}_pc_s",
                                  "\n".join(tb.analyses))
                    self.assertEqual(tb.measure[err], f"abs({charge} - q_{tag}_target_pc)")
                    self.assertEqual(tb.checks[err]["max"], vdrv.CHARGE_TOLERANCE_PC)

    def test_loaded_peak_and_single_bad_pulse_fail_independently_of_dc(self):
        point = vdrv.grid_for("rail-pulse")[0]
        result = PointResult(point, "ok", {
            "vdrv_dc_v": 4.99, "vdrv_peak_v": 5.49, "vdrv_loaded_peak_v": 5.49,
            "q_hs_5_error_pc": 1.0,
        })
        analysis = analyze_results(self.both, [point], [result])
        self.assertEqual({f["measurement"] for f in analysis["failures"]},
                         {"vdrv_loaded_peak_v", "q_hs_5_error_pc"})
        self.assertEqual(self.both.checks["vdrv_excess_v"]["max"], 0.0)
        self.assertEqual(self.both.checks["vdrv_loaded_peak_v"]["max"], 5.0)


class RunTests(unittest.TestCase):
    def test_fleet_and_local_reject_simulator_errors_with_complete_measurements(self):
        tb = vdrv.EXPERIMENTS["rail-dc"]()
        point = vdrv.grid_for("rail-dc")[0]
        log = "".join(f"m_{name} = 0\n" for name in tb.measure)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdk = Pdk("sky130", root, "sky130A", "test", "models.spice")
            for code, diagnostic in ((0, "Error: no such plot named bad"), (1, "")):
                with self.subTest(code=code):
                    output = log + diagnostic
                    proc = mock.Mock(stdout=output, stderr="", returncode=code)
                    with mock.patch.object(runner.subprocess, "run", return_value=proc):
                        local = runner.run_point(tb, pdk, point, root)
                    fleet = vdrv._judge(tb, point, {"status": "pass", "exit_code": code},
                                        output, root / "deck", root / "log")
                    self.assertEqual(local.status, "failed")
                    self.assertEqual(fleet.status, local.status)
                    self.assertEqual(fleet.message, local.message)
                    self.assertEqual(fleet.measurements, local.measurements)
                    self.assertFalse(fleet.missing)
                    self.assertTrue(runner.first_simulator_error(local.log_path.read_text()))

    def test_recording_gate_and_worker_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "records").mkdir()
            (root / "records" / "README.md").touch()
            pdk = Pdk("sky130", root, "sky130A", "test", "models.spice")
            pdk.model_lib.write_text("".join(f".lib {c}\n.endl {c}\n" for c in buck.PROCESS_CORNERS))
            points = vdrv.grid_for("rail-dc")
            results = [PointResult(p, "ok", {"vdrv_dc_v": 3.0}) for p in points]
            worker = {"pdk": {"variant": "sky130A", "stamp_text": "worker revision"}}
            report = {
                "environment": {"remote": {"worker_environment": worker}},
                "units": [{"engine_version": "46"} for p in points],
            }
            with mock.patch.object(vdrv, "EXPERIMENT_DIR", root), \
                    mock.patch.object(vdrv, "TESTBENCH_DIR", root / "testbench"), \
                    mock.patch.object(buck, "resolve_environment", return_value=(pdk, "ngspice-47", {})), \
                    mock.patch.object(vdrv, "submit_batch", return_value=(results, report)) as batch, \
                    mock.patch("sys.stderr", new_callable=io.StringIO):
                options = dict(out=io.StringIO(), workdir=root)
                self.assertEqual(vdrv.run_experiment("rail-dc", supersedes="README", **options), 2)
                self.assertEqual(vdrv.run_experiment("rail-dc", corners=["tt", "ss", "ff"], **options), 2)
                self.assertFalse((root / "corners").exists())
                batch.assert_not_called()
                self.assertEqual(vdrv.run_experiment("rail-dc", **options), 3)
                self.assertFalse(list((root / "records").glob("2*.md")))
                self.assertEqual(vdrv.run_experiment("rail-dc", allow_toolchain_drift=True, **options), 0)
                record, = (root / "records").glob("2*.md")
                text = record.read_text()
                self.assertIn("Full PVT matrix.", text)
                self.assertIn("ngspice: ngspice-46", text)
                self.assertIn("worker revision, via klt sim worker", text)
                self.assertIn("Toolchain pins: **DRIFTED**", text)
                self.assertNotIn("ngspice-47", text)

                subset = [r for r in results if r.point.corner.name == "tt"]
                worker["pdk"]["stamp_text"] = vdrv.toolchain_mod.load_pins()["pdk_version"]
                report["units"] = [{"engine_version": "47"} for _ in subset]
                batch.return_value = (subset, report)
                self.assertEqual(vdrv.run_experiment(
                    "rail-dc", corners=["tt"], subset_reason="typical corner replay",
                    supersedes=record.stem, **options), 0)
                replacement, = set((root / "records").glob("2*.md")) - {record}
                text = replacement.read_text()
                self.assertIn(f"**Supersedes**: {record.stem}", text)
                self.assertIn("Justification: typical corner replay", text)
                self.assertIn("Toolchain pins: **satisfied**", text)

    def test_missing_simulator_is_an_error_even_without_a_record(self):
        with mock.patch.object(buck, "resolve_environment", side_effect=buck.SmokeSkip("ngspice missing")):
            out = io.StringIO()
            self.assertEqual(vdrv.run_experiment("rail-dc", no_write=True, backend="local", out=out), 1)
            self.assertIn("ngspice missing", out.getvalue())

    def test_disposable_runs_use_the_selected_backend(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdk = Pdk("sky130", root, "sky130A", "test", "models.spice")
            pdk.model_lib.write_text(".lib tt\n.endl tt\n")
            points = vdrv.grid_for("rail-dc", ["tt"])
            results = [PointResult(p, "ok", {"vdrv_dc_v": 3.0}) for p in points]
            with mock.patch.object(buck, "resolve_environment", return_value=(pdk, "ngspice-47", {})), \
                    mock.patch.object(vdrv, "run_grid", return_value=results) as local, \
                    mock.patch.object(vdrv, "submit_batch", return_value=(results, {})) as batch, \
                    mock.patch.object(vdrv.powerstage, "batch_environment", return_value=({}, "ngspice-47", [])), \
                    mock.patch.object(vdrv, "reserve_record_id") as reserve:
                options = dict(corners=["tt"], no_write=True, workdir=root, out=io.StringIO())
                self.assertEqual(vdrv.run_experiment("rail-dc", backend="batch", **options), 0)
                batch.assert_called_once()
                local.assert_not_called()
                self.assertEqual(vdrv.run_experiment("rail-dc", backend="local", **options), 0)
                local.assert_called_once()
                workspace = local.call_args.args[3]
                self.assertEqual((workspace / ".spiceinit").read_bytes(), buck.SPICEINIT_FILE.read_bytes())
                reserve.assert_not_called()
                local.return_value = []
                self.assertEqual(vdrv.run_experiment("rail-dc", backend="local", **options), 1)


class RailChecksTests(unittest.TestCase):
    def test_signed_peak_grades_the_rounded_startup_boundary(self):
        tb = vdrv.EXPERIMENTS["vin-startup"]()
        point = vdrv.grid_for("vin-startup", ["fs"])[-1]
        self.assertEqual(point.corner_id, "fs_125c_5.50v")
        self.assertIn("let rail_excess = v(vdrv) - 5.5", tb.analyses)
        self.assertIn("meas tran vdrv_excess_v MAX rail_excess FROM=0 TO=8.5e-06", tb.analyses)
        for excess in (4.528053e-7, 0.0, -4.528053e-7):
            with self.subTest(excess=excess):
                result = PointResult(point, "ok", {"vdrv_peak_v": 5.5, "vdrv_excess_v": excess})
                analysis = analyze_results(tb, [point], [result], allow_unswept_axes=True)
                self.assertEqual(bool(analysis["failures"]), excess > 0)

    def test_no_rail_floor_on_a_ramp_from_zero(self) -> None:
        self.assertNotIn("vdrv_min_v", vdrv.EXPERIMENTS["vin-startup"]().checks)
        self.assertIn("vdrv_min_v", vdrv.EXPERIMENTS["vin-step"]().checks)

    def test_bounds_are_the_spec_and_dr_numbers(self) -> None:
        rows = vdrv.rail_checks()
        self.assertEqual(rows["vdrv_dc_v"], {"max": 5.0, "description": rows["vdrv_dc_v"]["description"]})
        self.assertEqual(rows["vdrv_max_v"]["max"], 5.5)
        self.assertEqual(rows["vdrv_excess_v"]["max"], 0.0)
        self.assertEqual(rows["iq_a"]["max"], vdrv.IQ_BOUND_A - vdrv.IQ_ALLOCATED_A)
        self.assertAlmostEqual(rows["iq_a"]["max"], 2e-6)


class PulseRegressionTests(unittest.TestCase):
    def test_sink_and_pass_gate_keep_headroom_at_previous_worst_undershoot(self):
        try:
            pdk, _, _ = buck.resolve_environment(False)
        except (buck.SmokeSkip, buck.SmokeRefused) as exc:
            self.skipTest(f"no pinned ngspice/PDK: {exc}")
        tb = vdrv.EXPERIMENTS["rail-pulse"]()
        point = next(p for p in vdrv.grid_for("rail-pulse") if p.corner_id == "ss_125c_3.30v")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            freeze(tb, work / "frozen")
            shutil.copyfile(buck.SPICEINIT_FILE, work / ".spiceinit")
            result = runner.run_point(tb, pdk, point, work, num_threads=1)
        self.assertEqual(result.status, "ok", result.message)
        for name in ("ea_out_min_v", "xm_mir2_vds_min", "xm_eapd_vds_min"):
            self.assertGreaterEqual(result.measurements[name], 0, name)
        self.assertLessEqual(result.measurements["xm_pass_vgs_max"], 0)
        self.assertGreaterEqual(result.measurements["xm_pass_vgs_min"], -5.5)


class DieGroundTests(unittest.TestCase):
    """The clamp returns go to its own die-ground pin, never to node 0, so a
    caller's ground bounce does not move the rail against that ground."""

    def test_no_dut_device_touches_global_ground(self) -> None:
        self.assertIn("vgnd", vdrv.dut_ports())
        for card in vdrv._cards(vdrv.dut_block()):
            if card[0][0].lower() == "x":
                nodes = [t.lower() for t in card[1:] if "=" not in t][:-1]
                self.assertFalse({"0", "gnd"} & set(nodes), card[0])

    def test_rail_is_unmoved_by_a_die_return_offset(self) -> None:
        """One tt/27 C operating point with the return at 0 and +50 mV."""
        try:
            pdk, _, _ = buck.resolve_environment(False)
        except (buck.SmokeSkip, buck.SmokeRefused) as exc:
            self.skipTest(f"no pinned ngspice/PDK: {exc}")
        ports = " ".join({"vin": "vin", "vref": "vref", "vdrv": "vdrv", "vgnd": "ret"}[p]
                         for p in vdrv.dut_ports())
        rails = []
        for offset in (0.0, 0.05):
            deck = "\n".join([
                "die return common mode", f'.lib "{pdk.model_lib}" tt', ".temp 27",
                vdrv.dut_block().rstrip("\n"),
                f"Vret ret 0 {offset:g}", "Vvin vin ret 5.5", f"Vref vref ret {vdrv.VREF_V:g}",
                f"Xdut {ports} {vdrv.DUT_SUBCKT}",
                ".nodeset v(vdrv)=5 v(xdut.fb)=1.2",
                ".control", "op", "let rail = v(vdrv) - v(ret)", "print rail", ".endc", ".end", "",
            ])
            with tempfile.TemporaryDirectory() as tmp:
                shutil.copyfile(buck.SPICEINIT_FILE, Path(tmp) / ".spiceinit")
                (Path(tmp) / "cm.spice").write_text(deck)
                proc = subprocess.run(["ngspice", "-b", "cm.spice"], cwd=tmp,
                                      capture_output=True, text=True, timeout=300, check=False)
            found = re.search(r"^rail = (\S+)", proc.stdout, re.M)
            self.assertIsNotNone(found, proc.stdout[-2000:] + proc.stderr[-2000:])
            rails.append(float(found.group(1)))
        self.assertAlmostEqual(rails[0], rails[1], delta=1e-4)


class CrossingTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ngspice"), "requires ngspice")
    def test_ready_time_distinguishes_no_crossing_from_a_temporary_crossing(self):
        # One rail crosses 1 V at 1 us, drops back below at 3 us, and
        # recovers at 5 us. Stop the same trace in each of those states.
        for stop_us, first, ready in ((0.5, -1, -1), (4, 1e-6, -1), (6, 1e-6, 5e-6)):
            with self.subTest(stop_us=stop_us), tempfile.TemporaryDirectory() as tmp:
                lines = vdrv._Lines(f"tran 20n {stop_us}u")
                vdrv._ready_times(lines)
                deck = Path(tmp) / "ready.spice"
                deck.write_text("\n".join([
                    "Rail readiness", "Vrail vdrv 0 PWL(0 0 2u 2 4u 0 6u 2)",
                    ".csparam ready_v = 1", ".control", *lines.all(),
                    "print t_first_s", "print t_ready_s", "quit", ".endc", ".end", "",
                ]))
                proc = subprocess.run(["ngspice", "-b", deck.name], cwd=tmp,
                                      capture_output=True, text=True, check=True, timeout=30)
                for key, value in (("t_first_s", first), ("t_ready_s", ready)):
                    match = re.search(rf"^{key} = (\S+)$", proc.stdout, re.M)
                    self.assertIsNotNone(match, proc.stdout + proc.stderr)
                    self.assertAlmostEqual(float(match[1]), value, delta=1e-12)

    def test_states(self) -> None:
        # the converged tt/-40 C start-up case, and the unconverged one
        self.assertEqual(vdrv.crossing_state(-5.34588e-6, -5.34591e-6, 0.0), "below")
        self.assertEqual(vdrv.crossing_state(7.7038e-7, -5.34588e-6, 0.0), "open")
        self.assertEqual(vdrv.crossing_state(6.5846e-7, 6.5843e-7, 0.0), "above")
        self.assertEqual(vdrv.crossing_state(0.0, 0.0, 0.0), "below")

    def test_first_refinement_can_keep_a_limit_open(self):
        # The finest two agree, but the preceding change exceeds the margin.
        self.assertEqual(vdrv.crossing_state(0.5, 0.5, 0.0, previous=-0.2), "open")

    def test_time_brackets_follow_every_transition(self):
        trace = [(0, 5), (1, 6), (2, 6), (3, 4), (4, 5), (5, 7), (6, 8)]
        low, high, brackets = vdrv_events.event_brackets(trace, 5)
        self.assertEqual(brackets, [(0, 1), (2, 3), (4, 5)])
        self.assertEqual((low, high), (2, 5))
        self.assertEqual(vdrv_events.event_brackets(trace, 8), (0, 0, []))
        self.assertEqual(vdrv_events.event_brackets(trace, 3), (6, 6, []))


class MatchedRecordTests(unittest.TestCase):
    def test_dc_and_pulse_baselines_reproduce_zero_deltas(self):
        for slug, record in vdrv_compare.BASELINES.values():
            with self.subTest(slug=slug):
                output = io.StringIO()
                vdrv_compare.write_csv(vdrv.EXPERIMENT_DIR / "corners" / record, output)
                rows = list(csv.DictReader(io.StringIO(output.getvalue())))
                self.assertEqual({r["point"] for r in rows}, {p.corner_id for p in vdrv.grid_for(slug)})
                for row in rows:
                    for name, value in row.items():
                        if name.startswith("delta_"):
                            self.assertEqual(float(value), 0)
                if slug == "rail-dc":
                    self.assertTrue(all(float(r["after_iq_above_budget_ua"]) > 0 for r in rows))
                else:
                    high = [r for r in rows if r["point"].endswith("5.50v")]
                    self.assertTrue(all(r["after_peak_gt_5v"] == "True" for r in high))
                    self.assertTrue(all(r["after_peak_gt_5v5"] == "False" for r in high))


class RampRecordTests(unittest.TestCase):
    runs = {
        "vin-startup": ("20261228-205512-33cc3e3", "20261228-214546-b38b069", "20261228-214903-397ab37"),
        "vin-step": ("20261228-205746-f70a373", "20261228-214721-211fd0c", "20261228-215042-feee098"),
    }
    bundles = vdrv.EXPERIMENT_DIR / "corners"
    records = vdrv.EXPERIMENT_DIR / "records"

    def test_screens_reproduce_from_all_three_bundles(self):
        with (self.records / "ramp-screen-20261228.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 75)
        for slug, ids in self.runs.items():
            with self.subTest(slug=slug):
                states = vdrv.crossings(*(self.bundles / i for i in ids))
                by_point = {r["point"]: r for r in rows if r["experiment"] == slug}
                self.assertEqual(set(by_point), {p.corner_id for p in vdrv.grid_for(slug)})
                for point, row in by_point.items():
                    for state in ("outside", "open"):
                        expected = {name for name, group in states.items() if point in group.get(state, [])}
                        self.assertEqual(set(row[f"{state}_checks"].split()), expected, point)
                    self.assertEqual(int(row["inside_count"]),
                                     sum(point in g.get("inside", []) for g in states.values()))
                self.assertEqual(set(states["vdrv_excess_v"]["outside"]),
                                 {point for point in by_point if point.endswith("5.50v")})
                if slug == "vin-startup":
                    self.assertIn("tt_-40c_5.00v", states["vdrv_over_target_v"]["inside"])
                    self.assertIn("ff_-40c_3.00v", states["xm_biasn1_vds_min"]["open"])

    def test_unmatched_ramps_cannot_supply_a_refinement(self):
        startup = self.bundles / self.runs["vin-startup"][0]
        step = self.bundles / self.runs["vin-step"][0]
        with self.assertRaisesRegex(ValueError, "mismatched ramp grid"):
            vdrv.crossings(startup, step)
        with self.assertRaisesRegex(ValueError, "successive half steps"):
            vdrv.crossings(startup, startup)

    def test_recorded_events_cover_both_thresholds_and_the_disputed_corner(self):
        with (self.records / "ramp-events-20261228.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        expected = {(record, point.corner_id, threshold)
                    for slug, ids in self.runs.items() for record in ids
                    for point in vdrv.grid_for(slug) for threshold in (5.0, 5.5)}
        self.assertEqual(len(rows), len(expected))
        self.assertEqual({(r["record"], r["point"], float(r["limit_v"])) for r in rows}, expected)
        settings = {record: (step, 8.5e-6 if slug == "vin-startup" else 6.5e-6)
                    for slug, ids in self.runs.items()
                    for record, step in zip(ids, (1e-9, 0.5e-9, 0.25e-9))}
        for row in rows:
            threshold = float(row["limit_v"])
            crossed = row["point"].endswith("5.50v")
            count = int(row["transitions"])
            self.assertEqual(count, (1 if threshold == 5.0 else 2) if crossed else 0)
            brackets = [tuple(map(float, pair.split(":"))) for pair in row["brackets_s"].split()]
            self.assertEqual(len(brackets), count)
            step, end = settings[row["record"]]
            for left, right in brackets:
                self.assertGreater(right, left)
                self.assertLessEqual(right - left, step * (1 + 1e-8))
            if count % 2:
                brackets.append((end, end))  # still above at the window end
            above = list(zip(brackets[::2], brackets[1::2]))
            low, high = float(row["above_lower_s"]), float(row["above_upper_s"])
            self.assertLessEqual(low, high)
            self.assertAlmostEqual(low, sum(fall[0] - rise[1] for rise, fall in above), delta=1e-16)
            self.assertAlmostEqual(high, sum(fall[1] - rise[0] for rise, fall in above), delta=1e-16)
            self.assertEqual(low > 0, crossed)
            self.assertEqual(high > 0, crossed)
            excess = float(row["sampled_peak_excess_v"])
            self.assertEqual(excess > 0, crossed)
            log = self.bundles / row["record"] / (row["point"] + ".log")
            key = "vdrv_excess_v" if threshold == 5.5 else "vdrv_over_target_v"
            self.assertTrue(math.isclose(runner.parse_measurements(log.read_text())[key], excess,
                                         rel_tol=1e-6, abs_tol=1e-15), row)
            if row["point"] == "tt_-40c_5.00v" and threshold == 5.0:
                self.assertAlmostEqual(float(row["sampled_peak_excess_v"]), -5.346e-6, delta=1e-9)


class CandidateRecordTests(unittest.TestCase):
    """The issue #45 summaries reproduce from the retained bundles."""

    bundles = vdrv.EXPERIMENT_DIR / "corners"
    records = vdrv.EXPERIMENT_DIR / "records"

    def assert_reproduces(self, name, write, *args):
        output = io.StringIO()
        write(*args, output)
        self.assert_same_csv(output.getvalue(), (self.records / name).read_text(), name)

    def assert_same_csv(self, fresh, recorded, name):
        """Text is exact; numbers may differ by libm rounding between hosts.

        No absolute tolerance: some recorded excursions are femtovolts.
        """
        fresh_rows, recorded_rows = (list(csv.reader(io.StringIO(t))) for t in (fresh, recorded))
        self.assertEqual(len(fresh_rows), len(recorded_rows), name)
        for line, (new, old) in enumerate(zip(fresh_rows, recorded_rows), 1):
            self.assertEqual(len(new), len(old), f"{name}:{line}")
            for a, b in zip(new, old):
                if a != b:
                    try:
                        close = math.isclose(float(a), float(b), rel_tol=1e-12)
                    except ValueError:
                        close = False
                    self.assertTrue(close, f"{name}:{line}: {a!r} != {b!r}")

    def test_reproduction_tolerates_only_rounding_noise(self):
        recorded = "point,gain_margin_db,status\nff,10.468611393203428,positive\n"
        self.assert_same_csv(recorded.replace("203428", "203426"), recorded, "ulp")
        for old, new in (("10.468611393203428", "10.468611394"), ("10.468611393203428", ""),
                         ("positive", "non-positive"), ("ff,", "ss,"), (",positive", "")):
            with self.subTest(new=new), self.assertRaises(AssertionError):
                self.assert_same_csv(recorded.replace(old, new), recorded, "changed")
        with self.assertRaises(AssertionError):
            self.assert_same_csv(recorded + "ff,1,positive\n", recorded, "extra row")
        with self.assertRaises(AssertionError):
            self.assert_same_csv("v\n-7e-14\n", "v\n0.0\n", "femtovolt")

    def test_comparisons_and_margins(self):
        for slug, record in (("rail-dc", "024402"), ("rail-pulse", "024614"),
                             ("rail-pulse-ls", "024616")):
            self.assert_reproduces(f"{slug}-compare-20261231.csv", vdrv_compare.write_csv,
                                   self.bundles / f"20261231-{record}-f20d00b")
        for label, record in (("baseline", "024641"), ("revised", "024638")):
            self.assert_reproduces(f"loop-margins-{label}-20261231.csv", vdrv_margins.write_csv,
                                   self.bundles / f"20261231-{record}-f20d00b")

    def ramp_bundles(self):
        ids = ("024632", "024619", "024635", "024625", "024622", "024629")
        return [self.bundles / f"20261231-{i}-f20d00b" for i in ids]

    def test_ramp_summary(self):
        self.assert_reproduces("ramps-20261231.csv", vdrv_ramps.write_csv, self.ramp_bundles())

    def test_ramp_summary_refuses_substituted_bundles(self):
        good = self.ramp_bundles()
        issue25_step = [self.bundles / i for i in RampRecordTests.runs["vin-step"]]
        for bundles, message in ((good[:3] + issue25_step, "different DUTs"),
                                 (good[:3] * 2, "expected vin-step"),
                                 (good[3:] * 2, "expected vin-startup"),
                                 ([good[1], good[0], *good[2:]], "expected a 1 ns ramp")):
            output = io.StringIO()
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                vdrv_ramps.write_csv(bundles, output)
            self.assertEqual(output.getvalue(), "")

    def test_ramp_summary_refuses_invalid_retained_log(self):
        bundles = self.ramp_bundles()
        point = "ss_-40c_5.50v"
        measurement = "m_t_vin_above_5v5_s"
        with tempfile.TemporaryDirectory() as tmp:
            source = bundles[-1]
            bundles[-1] = shutil.copytree(source, Path(tmp) / source.name)
            log = bundles[-1] / f"{point}.log"
            original = log.read_text()
            omitted, count = re.subn(rf"(?m)^{measurement} = .*\n", "", original)
            self.assertEqual(count, 1)
            overflow = re.sub(rf"(?m)^{measurement} = .*", f"{measurement} = 1e999", original)
            for invalid, reason in (
                    (omitted + "Error: no such vector\n", "no such vector"),
                    (omitted, "missing.*t_vin_above_5v5_s"),
                    (overflow, "nonfinite.*t_vin_above_5v5_s"),
                    (original + "TIMEOUT after 300s\n", "TIMEOUT")):
                with self.subTest(reason=reason):
                    log.write_text(invalid)
                    self.assert_export_refused(vdrv_ramps.write_csv, bundles, reason)

    def test_exporters_refuse_unsuccessful_fleet_points(self):
        ramps = self.ramp_bundles()
        cases = ((vdrv_ramps.write_csv, ramps[-1]),
                 (vdrv_compare.write_csv, self.bundles / "20261231-024402-f20d00b"),
                 (vdrv_margins.write_csv, self.bundles / "20261231-024638-f20d00b"))
        for write, source in cases:
            with self.subTest(exporter=write.__module__), tempfile.TemporaryDirectory() as tmp:
                copy = shutil.copytree(source, Path(tmp) / source.name)
                args = [*ramps[:-1], copy] if write is vdrv_ramps.write_csv else copy
                path = copy / "klt-sim-report.json"
                report = json.loads(path.read_text())
                original = report["units"].pop()
                point = re.escape(original["id"])
                for units, reason in (
                        ([dict(original, status="error", exit_code=1)], f"{point}.*unit error"),
                        ([dict(original, status="error")], f"{point}.*unit error"),
                        ([dict(original, exit_code=1)], f"{point}.*ngspice exit 1"),
                        ([dict(original, timed_out=True)], f"{point}.*timed out"),
                        ([], f"{point}.*missing"),
                        ([original, original], f"{point}.*duplicate")):
                    with self.subTest(reason=reason):
                        path.write_text(json.dumps({**report, "units": report["units"] + units}))
                        self.assert_export_refused(write, args, reason)

    def assert_export_refused(self, write, args, reason):
        output = io.StringIO()
        with self.assertRaisesRegex(ValueError, reason):
            write(args, output)
        self.assertEqual(output.getvalue(), "")

    def test_ramp_summary_accepts_successful_local_refinements_and_outside_checks(self):
        bundles = [self.bundles / record for slug in ("vin-startup", "vin-step")
                   for record in RampRecordTests.runs[slug]]
        output = io.StringIO()
        vdrv_ramps.write_csv(bundles, output)
        rows = list(csv.DictReader(io.StringIO(output.getvalue())))
        self.assertEqual(len(rows), 75)
        row = next(r for r in rows if r["experiment"] == "vin-step" and r["point"] == "ss_-40c_5.50v")
        self.assertEqual(row["over_5v5_state"], "outside")

    def test_a_crossing_between_samples_fails_the_loop_screen(self):
        """fs/27 C/5.5 V at 0.70 mA: the first sample past -180 deg reads
        6.12 dB of gain margin, the crossing before it 5.78 dB."""
        point = next(p for p in vdrv.grid_for("loop-ac") if p.corner_id == "fs_27c_5.50v")
        log = self.bundles / "20261231-024638-f20d00b" / f"{point.corner_id}.log"
        result = PointResult(point, "ok", runner.parse_measurements(log.read_text()), log_path=log)
        tb = vdrv.LOOP_EXPERIMENTS["loop-ac"]()

        def failed():
            analysis = analyze_results(tb, [point], [result], allow_unswept_axes=True)
            return [f for f in analysis["failures"] if "both_g180_db" in str(f)]

        self.assertEqual(failed(), [])
        vdrv_margins.grade_at_crossings([result])
        self.assertAlmostEqual(result.measurements["both_g180_db"], -5.784212515945455, places=9)
        self.assertEqual(len(failed()), 1)


class ReadyRecordTests(unittest.TestCase):
    """The issue #56 readiness pair is complete, matched and as indexed."""

    root = vdrv.EXPERIMENT_DIR
    runs = (("20270101-183242-3f5742b", "klt-sim-63719074fc5e"),
            ("20270101-184848-3f5742b", "klt-sim-2cd83e06a40b"))

    @classmethod
    def setUpClass(cls):
        cls.points = {p.corner_id for p in vdrv.grid_for("vin-ready")}
        cls.bundles = [cls.root / "corners" / record for record, _ in cls.runs]
        cls.manifests = [json.loads((b / "frozen" / "tb.json").read_text()) for b in cls.bundles]
        # The reader refuses a missing, failed or timed-out unit and an incomplete log.
        cls.values = [{point: values for point, _, values in
                       vdrv.read_bundle_logs(bundle, cls.points, manifest["measure"])}
                      for bundle, manifest in zip(cls.bundles, cls.manifests)]
        cls.readme = (cls.root / "records" / "README.md").read_text()

    def test_each_bundle_is_complete(self):
        for (record, job), bundle in zip(self.runs, self.bundles):
            with self.subTest(record=record):
                self.assertFalse((bundle / "INCOMPLETE").exists())
                self.assertEqual({p.name for p in (bundle / "frozen").iterdir()},
                                 {"tb.json", "vdrv_vin_ready.spice"})
                report = json.loads((bundle / vdrv.FLEET_REPORT).read_text())
                self.assertEqual({unit["id"] for unit in report["units"]}, self.points)
                self.assertEqual(report["environment"]["remote"]["job_id"], job)
                for suffix in ("spice", "log"):
                    self.assertEqual({p.stem for p in bundle.glob(f"*.{suffix}")}, self.points)
                self.assertTrue((self.root / "netlist-snapshots" / f"{record}.spice").is_file())
                text = (self.root / "records" / f"{record}.md").read_text()
                self.assertIn("60 of 60 requested points completed", text)
                self.assertIn(f"klt sim decks job {job} ", text)
                self.assertIn(f"`{job}`", self.readme)

    def test_the_runs_differ_only_in_the_timestep(self):
        coarse, fine = self.manifests
        self.assertEqual({k for k in coarse.keys() | fine.keys() if coarse.get(k) != fine.get(k)},
                         {"claim"})
        fragments = [(b / "frozen" / m["netlist"]).read_bytes()
                     for b, m in zip(self.bundles, self.manifests)]
        self.assertEqual(*fragments)
        for point in sorted(self.points):
            old, new = ((b / f"{point}.spice").read_text().splitlines() for b in self.bundles)
            self.assertEqual(len(old), len(new), point)
            changed = [(a.strip(), b.strip()) for a, b in zip(old, new) if a != b]
            self.assertEqual(changed, [("tran 2e-08 0.0005 0 2e-08", "tran 1e-08 0.0005 0 1e-08")], point)

    def test_every_point_crosses_once_and_holds(self):
        for values in self.values:
            for point, row in values.items():
                self.assertGreater(row["t_first_s"], 0, point)
                self.assertEqual(row["t_first_s"], row["t_ready_s"], point)
                self.assertGreater(row["vdrv_final_v"], row["ready_v"], point)

    def test_index_table_reproduces(self):
        coarse, fine = self.values

        def shift(point):
            return abs(fine[point]["t_ready_s"] - coarse[point]["t_ready_s"])

        for vin, threshold in ((3.0, 2.9), (3.3, 3.2), (5.0, 4.8), (5.5, 4.8)):
            points = [p for p in self.points if p.endswith(f"_{vin:.2f}v")]
            self.assertEqual(len(points), 15)
            cells = [f"{vin:.1f} V", f"{threshold:.2f}"]
            for values in self.values:
                for point in points:
                    self.assertAlmostEqual(values[point]["ready_v"], threshold, places=9)
                times = [values[p]["t_ready_s"] * 1e6 for p in points]
                cells.append(f"{min(times):.3f} to {max(times):.3f}")
            cells.append(f"{max(map(shift, points)) * 1e9:.2f}")
            ends = sorted({f"{values[p]['vdrv_final_v']:.3f}" for values in self.values for p in points})
            cells.append(ends[0] if len(ends) == 1 else f"{ends[0]} to {ends[-1]}")
            self.assertIn("| " + " | ".join(cells) + " |", self.readme)
        for values in self.values:
            self.assertEqual(max(values, key=lambda p: values[p]["t_ready_s"]), "sf_27c_5.00v")
        self.assertEqual(max(self.points, key=shift), "ss_125c_5.50v")
        self.assertAlmostEqual(max(map(shift, self.points)), 5.8e-9, delta=5e-11)

    def test_reported_failures_are_as_indexed(self):
        resolved = []
        for record, bundle, manifest, values, rows, noise in zip(
                (r for r, _ in self.runs), self.bundles, self.manifests, self.values,
                (1765, 1787), ("4.3e-14", "5.1e-14")):
            self.assertIn("**Status**: fail", (self.root / "records" / f"{record}.md").read_text())
            fragment = (bundle / "frozen" / manifest["netlist"]).read_text()
            checks = vdrv.rail_checks() | vdrv.terminal_checks(vdrv.mos_devices(fragment))
            failing, worst = 0, 0.0
            for point, row in values.items():
                self.assertAlmostEqual(row["xm_in2_vgs_max"], 1.2, places=6)
                self.assertLessEqual(row["vdrv_peak_v"], 4.901)
                self.assertEqual((row["t_above_5v0_s"], row["t_above_5v5_s"]), (0, 0))
                for name in manifest["checks"]:
                    limit = checks[name]
                    if ("min" in limit and row[name] < limit["min"]) or ("max" in limit and row[name] > limit["max"]):
                        failing += 1
                        if not (name in ("xm_in1_vgs_max", "xm_in2_vgs_max") and row[name] > 1e-6):
                            self.assertEqual(limit.get("min", limit.get("max")), 0, name)
                            worst = max(worst, abs(row[name]))
            self.assertEqual(failing, rows)
            self.assertEqual(f"{worst:.1e}", noise)
            resolved.append({p: row["xm_in1_vgs_max"] for p, row in values.items()
                             if row["xm_in1_vgs_max"] > 1e-6})
        self.assertEqual(resolved[0].keys(), resolved[1].keys())
        self.assertEqual(len(resolved[0]), 32)
        for excursions in resolved:
            self.assertEqual((f"{min(excursions.values()):.3f}", f"{max(excursions.values()):.3f}"),
                             ("0.016", "1.087"))


class ReadyConclusionTests(unittest.TestCase):
    """The issue #56 conclusion reproduces from the readiness pair, the no-load
    DC record and the spec rows it is compared with."""

    assert_same_csv = CandidateRecordTests.assert_same_csv
    root = vdrv.EXPERIMENT_DIR
    table = root / "records" / "ready-20270101.csv"
    bundles = [vdrv.EXPERIMENT_DIR / "corners" / record for record, _ in ReadyRecordTests.runs]
    dc_bundle = root / "corners" / "20261231-024402-f20d00b"

    @classmethod
    def setUpClass(cls):
        with cls.table.open(newline="") as stream:
            cls.rows = list(csv.DictReader(stream))
        cls.times = {row["point"]: float(row["after_ramp_start_s"]) for row in cls.rows}
        cls.windows = vdrv_ready.ss_windows()
        # Prose is wrapped; compare it with the line breaks folded.
        cls.index = " ".join((cls.root / "records" / "README.md").read_text().split())
        cls.note = " ".join((vdrv.REPO_DIR / "design" / "README.md").read_text().split())
        cls.spec = vdrv_ready.SPEC_PATH.read_text(encoding="utf-8")

    def test_table_reproduces(self):
        output = io.StringIO()
        vdrv_ready.write_csv(self.bundles, output)
        self.assert_same_csv(output.getvalue(), self.table.read_text(), self.table.name)
        self.assertEqual(list(self.rows[0]), vdrv_ready.HEADER)
        self.assertEqual([row["point"] for row in self.rows],
                         [p.corner_id for p in vdrv.grid_for("vin-ready")])
        self.assertEqual({row["crossed_and_held"] for row in self.rows}, {"yes"})

    def test_records_describe_the_clamp_in_design(self):
        # A changed clamp needs the readiness pair re-run before the sequencing
        # numbers in design/README.md can describe it.
        for bundle in (*self.bundles, self.dc_bundle):
            manifest = json.loads((bundle / "frozen" / "tb.json").read_text())
            self.assertEqual(manifest["dut_sha256"], vdrv.dut_sha256(), bundle.name)
            fragment = (bundle / "frozen" / manifest["netlist"]).read_text()
            self.assertTrue(fragment.startswith(vdrv.dut_block().rstrip("\n") + "\n* ----"), bundle.name)

    def test_gate_is_the_threshold_the_bench_timed(self):
        self.assertEqual([vdrv_ready.ready_threshold_v(v) for v in buck.VIN_POINTS_V], [2.9, 3.2, 4.8, 4.8])
        card = ".csparam ready_v = {min(vdd_val - 0.10, 4.80)}"
        fragments = [(b / "frozen" / "vdrv_vin_ready.spice").read_text() for b in self.bundles]
        fragments.append(vdrv.EXPERIMENTS["vin-ready"]().netlist_bytes.decode())
        for fragment in fragments:
            self.assertIn(card, fragment.splitlines())
        for row in self.rows:
            self.assertEqual(float(row["ready_v"]), vdrv_ready.ready_threshold_v(float(row["vin_v"])))
        self.assertIn("`VDRV ≥ min(VIN − 0.10 V, 4.80 V)`: 2.90, 3.20, 4.80 and 4.80 V "
                      "at `VIN` 3.0, 3.3, 5.0 and 5.5 V", self.note)

    def test_ss_bounds_come_from_the_spec(self):
        self.assertEqual(self.windows, {"target": (100e-6, 500e-6, 1e-3), "stretch": (50e-6, 250e-6, 500e-6)})
        rows = [line for line in self.spec.splitlines() if line.startswith("| `SS` |")]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertIn("| Proposed (", row)
        target, stretch = rows
        for spec, reason in ((target, "one SS row in each tier"),
                             ("\n".join([target, target]), "unexpected SS row"),
                             ("\n".join([target, stretch.replace("| 500 µs |", "| 0.5 s |")]), "as a time"),
                             ("\n".join([target, stretch.replace("| 50 µs |", "| 300 µs |")]), "min < typ < max")):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                vdrv_ready.ss_windows(spec)

    def test_comparison_with_both_rows(self):
        slowest = max(self.times, key=self.times.get)
        self.assertEqual((slowest, min(self.times, key=self.times.get)), ("sf_27c_5.00v", "fs_125c_5.50v"))
        worst = self.times[slowest]

        def us(seconds):
            return f"{seconds * 1e6:.3f} µs"

        def after(limit, points=None):
            chosen = self.times if points is None else points
            return f"{sum(self.times[p] > limit for p in chosen)} of {len(chosen)}"

        tiers = [self.windows[tier] for tier in ("target", "stretch")]
        for label, cells in (
                ("Points where the rail is ready after the min", [after(lo) for lo, _, _ in tiers]),
                ("Points where the rail is ready after the typ", [after(typ) for _, typ, _ in tiers]),
                ("Points where the rail is ready after the max", [after(hi) for _, _, hi in tiers]),
                ("Slowest rail, `sf`/27 °C/5.0 V", [us(worst)] * 2),
                ("Slowest rail as a share of the max", [f"{100 * worst / hi:.1f} %" for _, _, hi in tiers]),
                ("Left before the max at the slowest point", [us(hi - worst) for _, _, hi in tiers]),
                ("Left before the typ at the slowest point", [us(typ - worst) for _, typ, _ in tiers])):
            self.assertIn(f"| {label} | " + " | ".join(cells) + " |", self.index)
        self.assertIn("| Points where the rail is ready after the min | 28 of 60 | 58 of 60 |", self.index)
        self.assertIn("| Left before the max at the slowest point | 839.875 µs | 339.875 µs |", self.index)
        for row in self.rows:
            for tier, (_, _, hi) in zip(("target", "stretch"), tiers):
                left = float(row[f"left_of_{tier}_ss_max_s"])
                self.assertAlmostEqual(left, hi - self.times[row["point"]], delta=1e-12)
                self.assertGreater(left, 0)

        target_min, stretch_min = (lo for lo, _, _ in tiers)
        for vin in buck.VIN_POINTS_V:
            points = [row["point"] for row in self.rows if float(row["vin_v"]) == vin]
            span = [self.times[p] * 1e6 for p in points]
            self.assertIn(f"| {vin:.1f} V | {min(span):.3f} to {max(span):.3f} | "
                          f"{after(target_min, points)} | {after(stretch_min, points)} |", self.index)
        self.assertIn(f"it is ready {self.times['fs_125c_5.50v'] * 1e6:.3f} µs after the ramp starts", self.index)
        probe = next(row for row in self.rows if row["point"] == "sf_-40c_5.50v")
        self.assertIn("now records that point: "
                      f"{float(probe['t_ready_s_20ns']) * 1e6:.3f} µs at 20 ns and "
                      f"{float(probe['t_ready_s_10ns']) * 1e6:.3f} µs at 10 ns", self.index)

    def test_timestep_changes_are_far_inside_the_remaining_window(self):
        changes = {row["point"]: float(row["change_s"]) for row in self.rows}
        for row in self.rows:
            self.assertAlmostEqual(changes[row["point"]],
                                   float(row["t_ready_s_10ns"]) - float(row["t_ready_s_20ns"]), delta=1e-13)
            self.assertAlmostEqual(self.times[row["point"]], max(
                float(row["t_ready_s_20ns"]), float(row["t_ready_s_10ns"])) - vdrv.STARTUP_DELAY_S, delta=1e-13)
        self.assertEqual(max(changes, key=lambda p: abs(changes[p])), "ss_125c_5.50v")
        self.assertAlmostEqual(changes["ss_125c_5.50v"], 5.8e-9, delta=5e-11)
        self.assertAlmostEqual(changes["sf_27c_5.00v"], 1.5e-9, delta=5e-11)
        self.assertIn("by at most 5.8 ns at any point and 1.5 ns at the slowest point", self.index)
        smallest = min(float(row["left_of_stretch_ss_max_s"]) for row in self.rows)
        self.assertGreater(smallest, 1e4 * max(map(abs, changes.values())))

    def test_sequencing_numbers_in_the_design_note(self):
        worst, first = max(self.times.values()), min(self.times.values())
        allowance = math.ceil(round(worst * 1e7, 6)) / 10  # up to the next 0.1 µs
        self.assertEqual(allowance, 160.2)
        self.assertIn(f"| {allowance:.1f} µs ({worst * 1e6:.3f} µs at the slowest of 60 points) |", self.note)
        limits = [round(hi * 1e6 - allowance, 1) for _, _, hi in
                  (self.windows[tier] for tier in ("target", "stretch"))]
        self.assertEqual(limits, [839.8, 339.8])
        self.assertIn(f"{limits[0]:.1f} µs (target) or {limits[1]:.1f} µs (stretch) at the "
                      f"{allowance:.1f} µs allowance", self.note)
        self.assertIn(f"{first * 1e6:.1f} to {worst * 1e6:.1f} µs after `VIN` leaves 0 V", self.note)
        self.assertIn(f"The gate opens as early as {first * 1e6:.1f} µs after `VIN` leaves 0 V", self.note)
        self.assertIn(f"start-up is much slower (up to {worst * 1e6:.1f} µs", self.note)
        lo_target, lo_stretch = (self.windows[tier][0] * 1e6 for tier in ("target", "stretch"))
        self.assertIn(f"The `SS` minimum ({lo_target:g} µs target, {lo_stretch:g} µs stretch) "
                      "still applies in full", self.note)
        self.assertIn("Block-level `SS` stays ungraded in both tiers", self.note)
        self.assertIn("**Block-level `SS` is ungraded in both tiers** and stays Proposed", self.index)

    def test_clamp_draw_against_the_shutdown_bounds(self):
        bounds = {}
        for line in self.spec.splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if cells[0] == "`IQ-SD`":
                match = re.fullmatch(r"([\d.]+) µA at 27 °C; ([\d.]+) µA at 125 °C", cells[4])
                self.assertIsNotNone(match, cells[4])
                graded = {"P-T": "Grade 27 and 125 °C at VIN 3.0 and 5.5 V.",
                          "P-S": "Same graded and report-only C-full cells as target `IQ-SD`"}
                self.assertIn(graded[cells[-2]], cells[6])
                bounds[cells[-2]] = {27.0: float(match[1]), 125.0: float(match[2])}
        self.assertEqual(bounds, {"P-T": {27.0: 1.0, 125.0: 10.0}, "P-S": {27.0: 0.5, 125.0: 5.0}})

        manifest = json.loads((self.dc_bundle / "frozen" / "tb.json").read_text())
        grid = {p.corner_id: p for p in vdrv.grid_for("rail-dc")}
        draw = {point: values["iq_a"] * 1e6 for point, _, values in
                vdrv.read_bundle_logs(self.dc_bundle, set(grid), manifest["measure"])}
        above = {}
        for temp in (27.0, 125.0):
            for vin in (3.0, 5.5):
                cell = [draw[i] for i, p in grid.items() if (p.temp_c, p.vdd) == (temp, vin)]
                self.assertEqual(len(cell), 5)
                self.assertIn(f"| {temp:g} °C, `VIN` {vin:.1f} V | {min(cell):.3f} to {max(cell):.3f} | "
                              f"{bounds['P-T'][temp]:g} µA | {bounds['P-S'][temp]:g} µA |", self.index)
                for tier in bounds:
                    above[tier, temp, vin] = sum(value > bounds[tier][temp] for value in cell)
        self.assertEqual(above, {
            ("P-T", 27.0, 3.0): 0, ("P-T", 27.0, 5.5): 5, ("P-T", 125.0, 3.0): 0, ("P-T", 125.0, 5.5): 0,
            ("P-S", 27.0, 3.0): 5, ("P-S", 27.0, 5.5): 5, ("P-S", 125.0, 3.0): 0, ("P-S", 125.0, 5.5): 0})
        self.assertIn("above the target bound at all five 27 °C/5.5 V points and above the stretch "
                      "bound at all ten 27 °C points", self.index)
        hot = [draw[i] for i, p in grid.items() if (p.temp_c, p.vdd) == (27.0, 5.5)]
        self.assertIn(f"{min(hot):.2f} to {max(hot):.2f} µA at 27 °C/5.5 V", self.note)

    def test_a_point_that_does_not_hold_is_reported_without_times(self):
        point = vdrv.grid_for("vin-ready")[0]
        self.assertEqual(point.corner_id, "tt_-40c_3.00v")
        ready = {"ready_v": 2.9, "t_first_s": 6e-5, "t_ready_s": 6e-5, "vdrv_final_v": 3.0}
        never = dict(ready, t_first_s=-1, t_ready_s=-1, vdrv_final_v=2.5)
        dipped = dict(ready, t_ready_s=-1, vdrv_final_v=2.8)
        for runs in ([never, never], [dipped, dipped], [ready, never], [dipped, ready]):
            row = dict(zip(vdrv_ready.HEADER, vdrv_ready.point_row(point, runs, self.windows), strict=True))
            self.assertEqual(row["crossed_and_held"], "no")
            self.assertEqual([k for k, v in row.items() if v == ""],
                             ["t_ready_s_20ns", "t_ready_s_10ns", "change_s", "after_ramp_start_s",
                              "left_of_target_ss_max_s", "left_of_stretch_ss_max_s"])
            self.assertEqual(row["vdrv_final_v_10ns"], runs[1]["vdrv_final_v"])
        # A rail that dips and crosses again is timed from the crossing it holds.
        recrossed = dict(ready, t_ready_s=9e-5)
        for runs, expected in (([ready, ready], 5.95e-5), ([ready, recrossed], 8.95e-5)):
            row = dict(zip(vdrv_ready.HEADER, vdrv_ready.point_row(point, runs, self.windows), strict=True))
            self.assertEqual((row["crossed_and_held"], row["after_ramp_start_s"]), ("yes", expected))
            self.assertEqual(row["left_of_stretch_ss_max_s"], round(500e-6 - expected, 13))
        with self.assertRaisesRegex(ValueError, "logged threshold is not 2.9 V"):
            vdrv_ready.point_row(point, [ready, dict(ready, ready_v=2.8)], self.windows)

    def test_table_refuses_unmatched_bundles(self):
        coarse, fine = self.bundles
        startup = self.root / "corners" / "20261231-024632-f20d00b"
        for bundles, reason in (([fine, coarse], "expected a 20 ns run to 500 us"),
                                ([coarse, coarse], "expected a 10 ns run to 500 us"),
                                ([coarse, startup], "expected vdrv-clamp-vin-ready"),
                                ([coarse], "the 20 ns bundle and then the 10 ns bundle")):
            output = io.StringIO()
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                vdrv_ready.write_csv(bundles, output)
            self.assertEqual(output.getvalue(), "")
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(shutil.copytree(fine, Path(tmp) / fine.name))
            (copy / "sf_27c_5.00v.log").unlink()
            with self.assertRaisesRegex(ValueError, "incomplete or mismatched ramp grid"):
                vdrv_ready.write_csv([coarse, copy], io.StringIO())


if __name__ == "__main__":
    unittest.main()
