"""Current-limit bench (sim/ocp): netlist screen, planted edit and excursions."""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import gzip
import hashlib
import json
import os
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import unittest
from queue import Queue
from pathlib import Path
from unittest import mock

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(SIM / "ocp"))

import merge  # noqa: E402
import ocp_record  # noqa: E402
import run_ocp  # noqa: E402
from harness import buck  # noqa: E402
from harness.report import INCOMPLETE_MARKER  # noqa: E402

FIRST = run_ocp.EXPERIMENT / "corners" / "20261229-134016-b1824ec"
CONTROL_END = "Note: Simulation executed from .control section \n"


@contextlib.contextmanager
def scratch_experiment():
    """A throwaway sim/ocp that holds the first record's bundle."""
    with tempfile.TemporaryDirectory() as tmp:
        experiment = Path(tmp)
        (experiment / "records").mkdir()
        (experiment / "corners").mkdir()
        (experiment / "corners" / FIRST.name).symlink_to(FIRST)
        with mock.patch.object(run_ocp, "EXPERIMENT", experiment):
            yield tmp, experiment


def mc_log(draws: int) -> str:
    return "".join(f"m_isns__{k} = {26e-5 + k * 1e-7}\nm_vsd__{k} = {0.2 + k * 1e-4}\n"
                   f"m_im__{k} = {0.9 + k * 1e-3}\nm_swt__{k} = {3.1 - k * 1e-4}\n"
                   f"m_itrip__{k} = {0.95 + k * 0.01}\n" for k in range(draws))


def first_workspace(experiment, draws=7):
    work = experiment / f"ocp-{FIRST.name}-replay"
    out = work / "ocp-out"
    out.mkdir(parents=True)
    report = gzip.decompress((FIRST / "klt-sim-report-points.json.gz").read_bytes())
    (out / "report.json").write_bytes(report)
    for unit, (kind, pid) in merge.unit_ids().items():
        (out / unit).mkdir()
        log = FIRST / "logs" / f"{kind}-{pid}.log.gz"
        archived = gzip.decompress(log.read_bytes())
        if archived:
            # The finished ngspice stdout in this fixture ends at this
            # banner. The historical writer padded each stream by one LF.
            head, banner, tail = archived.partition(b"Note: Simulation executed from .control section \n")
            assert banner and tail.startswith(b"\n") and tail.endswith(b"\n")
            (out / unit / "stdout.bin").write_bytes(head + banner)
            (out / unit / "stderr.bin").write_bytes(tail[1:-1])
    shutil.copytree(FIRST / "frozen", work / "ocp")
    write_mc_request(work, "ocp", merge.CELLS, draws)
    files = {name: (work / "ocp" / name).read_text() for name in merge.NETLISTS}
    request = json.loads((work / "ocp.request.json").read_text())
    for unit, deck in merge.original_point_decks(files).items():
        path = f"ocp/{unit}.spice"
        (work / path).write_bytes(deck)
        request["decks"].append({"id": unit, "deck": path})
    (work / "ocp.request.json").write_text(json.dumps(request))
    return work


def write_mc_request(work, tag, cells, draws):
    (work / tag).mkdir(exist_ok=True)
    decks = []
    for point in cells:
        unit = "mc-" + run_ocp.point_id(*point)
        path = f"{tag}/{unit}.spice"
        (work / path).write_text(run_ocp.mc_deck(*point, ("half_bridge_mm.spice", "ocp.spice"), draws, 1000))
        decks.append({"id": unit, "deck": path})
    (work / f"{tag}.request.json").write_text(json.dumps({"decks": decks}))


def interrupt_first(work, unit, partial_log):
    out = work / "ocp-out"
    path = out / "report.json"
    report = json.loads(path.read_text())
    next(u for u in report["units"] if u["id"] == unit)["status"] = "error"
    path.write_text(json.dumps(report))
    (out / unit / "stdout.bin").write_text(partial_log)


def find_point(data, unit):
    return next(p for p in data["points"] if "pt-" + run_ocp.point_id(p["corner"], p["temp"], p["vin"]) == unit)


def supplement(work, tag, job_id, unit, log, includes):
    """One completed retry in the same worker environment as the archive."""
    report = json.loads((work / "ocp-out/report.json").read_text())
    row = next(u for u in report["units"] if u["id"] == unit)
    row.update(status="pass", engine_version="47", include_sha256={
        name: hashlib.sha256((work / "ocp" / name).read_bytes()).hexdigest() for name in includes})
    if unit.startswith("mc-"):
        write_mc_request(work, tag, [("tt", 27.0, 3.3)], len(run_ocp.analyze_mc(log)))
    else:
        p = next(p for p in merge.GRID if "pt-" + run_ocp.point_id(*p) == unit)
        nets = run_ocp.load_netlists()
        deck = run_ocp.point_deck(*p, includes, *nets, dynamic="m_a20" in log)
        (work / tag).mkdir(exist_ok=True)
        path = f"{tag}/{unit}.spice"
        (work / path).write_text(deck)
        (work / f"{tag}.request.json").write_text(json.dumps({"decks": [{"id": unit, "deck": path}]}))
    row["deck_sha256"] = hashlib.sha256((work / tag / f"{unit}.spice").read_bytes()).hexdigest()
    report["units"] = [row]
    report["environment"]["remote"]["job_id"] = job_id
    out = work / f"{tag}-out"
    (out / unit).mkdir(parents=True)
    (out / unit / "stdout.bin").write_text(log + CONTROL_END)
    (out / "report.json").write_text(json.dumps(report))
    return out


def read_record(experiment, rid):
    return json.loads((experiment / "corners" / rid / "results.json").read_text())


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
        inside = {base + "min": -1.0, base + "max": 0.0, base + "tlim": 0.0}
        self.assertEqual(run_ocp.excursions(inside, 3.3), [])
        reverse = {base + "min": -1.0, base + "max": 0.5, base + "tlim": 1e-9}
        (found,) = run_ocp.excursions(reverse, 3.3)
        self.assertEqual((found["run"], found["pair"], found["max_v"]), ("static", "vds", 0.5))

    def test_excursion_within_10mv_of_a_limit_is_listed(self):
        base = "s__xo_nrm__xsense__vds__"
        (found,) = run_ocp.excursions({base + "min": -11.005, base + "max": 0.0, base + "tout": 0.0}, 5.5)
        self.assertTrue(found["marginal"])
        self.assertIsNone(found["time_outside_s"])

    def test_legacy_duration_is_only_a_bound_past_the_marginal_threshold(self):
        base = "s__xo_nrm__xm_bal__vds__"
        (old,) = run_ocp.excursions({base + "min": 0.008, base + "max": 0.012, base + "tout": 1.155e-9}, 5.5)
        self.assertEqual((old["time_outside_s"], old["time_past_marginal_s"]), (None, 1.155e-9))
        (new,) = run_ocp.excursions({base + "min": 0.008, base + "max": 0.012, base + "tlim": 3.45e-6}, 5.5)
        points = [{"corner": "ff", "temp": -40.0, "vin": v, "excursions": [{**e, "source_job": "points"}]} for v, e in ((5.5, old), (5.0, new))]
        (worst,) = ocp_record.aggregate_excursions(points)
        # one unknown exact duration leaves the longest unknown, not the other point's value
        self.assertEqual((worst["max_time_outside_s"], worst["max_time_past_marginal_s"]), (None, 1.155e-9))

    def test_interrupted_screen_reports_a_crossing_with_just_one_extremum(self):
        key = "s__xo_nrm__xm_nana__vgs__"
        for suffix, value in (("min", -0.288325), ("max", 5.6)):
            with self.subTest(suffix=suffix):
                (row,) = run_ocp.excursions({key + suffix: value}, 3.3)
                self.assertEqual(row[suffix + "_v"], value)
                self.assertIsNone(row["max_v" if suffix == "min" else "min_v"])
                self.assertIsNone(row["time_outside_s"])
                self.assertIsNone(row["time_past_marginal_s"])

    def test_measurements_require_a_terminated_line_and_complete_numeric_tokens(self):
        self.assertEqual(run_ocp.values("m_low = -2.883248653"), {})
        self.assertEqual(run_ocp.values("m_low = -2.883248653e\nm_bad = 1.2xyz\n"), {})
        self.assertEqual(run_ocp.values("m_bad =\n12\nm_bad2 = 12 at=3e\n"), {})
        self.assertEqual(run_ocp.values("m_max  =  .125 at=  1.0e-6\r\nm_low = -2e-1\n"),
                         {"max": 0.125, "low": -0.2})

    def test_cut_stdout_cannot_be_completed_by_stderr_or_by_record_replay(self):
        unit = "pt-tt_27c_3p3v"
        minimum = "m_s__xo_nrm__xm_nana__vgs__min = -2.883248653"
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            work = first_workspace(experiment)
            folder = work / "ocp-out" / unit
            original = (folder / "stdout.bin").read_text()
            head, sep, tail = original.partition(minimum)
            self.assertTrue(sep and tail.startswith("e-01\n"))
            interrupt_first(work, unit, head + sep)
            # Even a newline followed by plausible measurements on stderr
            # cannot terminate the cut mantissa or contribute an extremum.
            stderr = b"\n" + minimum.encode() + b"e+01\n\xff"
            (folder / "stderr.bin").write_bytes(stderr)
            rid = merge.from_workspaces(str(work), "-", "-")
            for record in (rid, merge.from_record(rid)):
                data = read_record(experiment, record)
                point = find_point(data, unit)
                self.assertEqual(point["static"]["i_trip_a"], 0.908715)
                self.assertFalse(any(e["inst"] == "xo_nrm" and e["device"] == "xm_nana" and e["pair"] == "vgs"
                                     for e in point["excursions"]))
                log = experiment / "corners" / record / "logs" / ocp_record.log_name(unit)
                payload = gzip.decompress(log.read_bytes())
                end = data["log_sources"][unit]["stdout_bytes"]
                self.assertEqual((payload[:end], payload[end:]), ((head + sep).encode(), stderr))

    def test_missing_passing_stdout_and_changed_known_job_cannot_advance_latest(self):
        unit = "pt-tt_27c_3p3v"
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            work = first_workspace(experiment)
            path = work / "ocp-out" / unit / "stdout.bin"
            latest = experiment / "records/LATEST"
            saved = path.read_bytes()
            path.unlink()
            stderr = path.with_name("stderr.bin")
            stderr.write_bytes(b"diagnostic\n")
            with self.assertRaisesRegex(ValueError, unit):
                merge.from_workspaces(str(work), "-", "-")
            self.assertFalse(latest.exists())
            path.write_bytes(saved)
            rid = merge.from_workspaces(str(work), "-", "-")
            for changed in (b"", b"m_i_trip = 1.01\n"):
                path.write_bytes(changed)
                with self.assertRaisesRegex(ValueError, unit):
                    merge.from_workspaces(str(work), "-", "-")
                self.assertEqual(latest.read_text().strip(), rid)
            path.write_bytes(saved)
            stderr.write_bytes(b"changed\n")
            with self.assertRaisesRegex(ValueError, unit):
                merge.from_workspaces(str(work), "-", "-")
            self.assertEqual(latest.read_text().strip(), rid)
            stderr.write_bytes(b"diagnostic\n")
            restored = read_record(experiment, merge.from_workspaces(str(work), "-", "-"))
            self.assertEqual(find_point(restored, unit)["static"]["i_trip_a"], 0.908715)
            self.assertEqual(sum(p["static"]["i_trip_a"] is not None for p in restored["points"]), 32)

    def test_passing_prefix_requires_the_completed_stdout_on_merge_and_replay(self):
        unit = "pt-ss_125c_3p0v"
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            work = first_workspace(experiment)
            path = work / "ocp-out" / unit / "stdout.bin"
            full = path.read_bytes()
            end = full.index(b"\n", full.index(b"\nm_t_trip") + 1) + 1
            prefix = full[:end]
            stderr = CONTROL_END.encode()  # a banner on stderr cannot close stdout
            path.with_name("stderr.bin").write_bytes(stderr)
            path.write_bytes(prefix)
            with self.assertRaisesRegex(ValueError, unit):
                merge.from_workspaces(str(work), "-", "-")
            latest = experiment / "records/LATEST"
            self.assertFalse(latest.exists())

            path.write_bytes(full)
            rid = merge.from_workspaces(str(work), "-", "-")
            bundle = experiment / "corners" / rid
            # Reproduce a pre-fix bundle with an intact checksum of the short log.
            payload = prefix + stderr
            (bundle / "logs" / ocp_record.log_name(unit)).write_bytes(gzip.compress(payload))
            data = read_record(experiment, rid)
            data["log_sources"][unit].update(stdout_bytes=end, log_sha256=hashlib.sha256(payload).hexdigest())
            (bundle / "results.json").write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, unit):
                merge.from_record(rid)
            path.write_bytes(b"other run\n" + full)
            with self.assertRaisesRegex(ValueError, unit):
                merge.from_workspaces(str(work), "-", "-")
            self.assertEqual(latest.read_text().strip(), rid)
            path.write_bytes(full)
            repaired = merge.from_workspaces(str(work), "-", "-")
            for new in (repaired, merge.from_record(repaired)):
                point = find_point(read_record(experiment, new), unit)
                self.assertEqual(point["static"]["i_trip_a"], 0.898791)
                self.assertAlmostEqual(point["dynamic"]["a20"]["oc_from_crossing_s"] * 1e9, 63.323)

    def test_completed_unexcited_crossing_can_be_published(self):
        unit = "pt-ss_125c_3p0v"
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            work = first_workspace(experiment)
            path = work / "ocp-out" / unit / "stdout.bin"
            path.write_text("m_raw_start = 0.001\n" + CONTROL_END)
            rid = merge.from_workspaces(str(work), "-", "-")
            point = find_point(read_record(experiment, rid), unit)
            self.assertEqual(point["unit_status"], "pass")
            self.assertIsNone(point["static"]["i_trip_a"])
            self.assertEqual(point["static"]["unexcited"], "no crossing")

    def test_original_workspace_recovers_a_legacy_pass_with_only_stderr(self):
        unit = "pt-tt_27c_3p3v"
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            work = first_workspace(experiment)
            (work / "ocp-out" / unit / "stderr.bin").write_bytes(b"diagnostic\n")
            rid = merge.from_workspaces(str(work), "-", "-")
            bundle = experiment / "corners" / rid
            # The old collector appended a newline to stderr even with no stdout.
            payload = b"diagnostic\n\n"
            (bundle / "logs" / ocp_record.log_name(unit)).write_bytes(gzip.compress(payload))
            data = read_record(experiment, rid)
            source = data["log_sources"][unit]
            source.pop("stdout_bytes")
            source["log_sha256"] = hashlib.sha256(payload).hexdigest()
            (bundle / "results.json").write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, unit):
                merge.from_record(rid)
            self.assertEqual((experiment / "records/LATEST").read_text().strip(), rid)
            repaired = read_record(experiment, merge.from_workspaces(str(work), "-", "-"))
            self.assertEqual(find_point(repaired, unit)["static"]["i_trip_a"], 0.908715)
            self.assertEqual(repaired["supersedes"], rid)

    def test_static_retry_cannot_supply_another_runs_missing_calibration(self):
        runs = [{"job": "static", "status": "pass", "log": "m_i_trip = 0.94\n"},
                {"job": "points", "status": "error", "log": "m_r05_tx = 1e-6\nm_r05_toc = 1.01e-6\n"}]
        dynamic = ocp_record.point_result(("tt", 27, 3.3), runs, {}, {})["dynamic"]
        self.assertEqual(dynamic["source_job"], "points")
        self.assertIsNone(dynamic["i_trip_a"])
        self.assertIsNone(dynamic["r05"]["delay_s"])

    def test_false_trip_is_kept_without_a_static_crossing(self):
        dy = {"nrm_oc_max": 3.35133, "nrm_tblk": 1.3e-7, "nrm_thg": 1.0e-7}
        res = run_ocp.analyze_point("tt", 27.0, 3.3, dy)
        self.assertIsNone(res["static"]["i_trip_a"])
        self.assertTrue(res["dynamic"]["normal"]["false_trip"])
        self.assertAlmostEqual(res["dynamic"]["normal"]["blank_s"], 3e-8)
        self.assertIsNone(res["dynamic"]["r05"]["delay_s"])
        self.assertIsNone(res["dynamic"]["a15"]["asserted"])

    def test_pulse_order_is_independent_of_hg_and_trip_measurements(self):
        for oc, blank, screened, asserted, order, expected_ns in (
            (156.908, 157.490, True, True, "before", -0.582),
            (156.908, 156.900, True, True, "timestep_sensitive", 0.008),
            (156.883, 156.900, True, True, "timestep_sensitive", -0.017),
            (156.908, 156.908, True, True, "timestep_sensitive", 0.0),
            (157.500, 156.900, True, True, "after", 0.600),
            (156.908, None, False, True, "unresolved", None),
            (None, 156.900, True, False, "unresolved", None),
            (None, 156.900, False, None, "unresolved", None),
        ):
            with self.subTest(oc=oc, blank=blank, screened=screened):
                vals = {"nrm_oc_max": 0.0}
                if screened:
                    vals["s__a15__swmin"] = 0.0
                if oc is not None:
                    vals["a15_toc"] = oc * 1e-9
                if blank is not None:
                    vals["a15_tblk"] = blank * 1e-9
                pulse = run_ocp.analyze_point("sf", 125.0, 3.0, vals)["dynamic"]["a15"]
                self.assertIs(pulse["asserted"], asserted)
                self.assertEqual(pulse["oc_vs_blank"], order)
                delta = pulse["oc_minus_blank_s"]
                if expected_ns is None:
                    self.assertIsNone(delta)
                else:
                    self.assertAlmostEqual(delta * 1e9, expected_ns)
                self.assertIsNone(pulse["oc_from_crossing_s"])

    def test_sw_out_of_window_aggregates(self):
        found = run_ocp.excursions({"s__nrm__swmin": -1.01}, 3.3)
        point = {"corner": "tt", "temp": 27.0, "vin": 3.3, "excursions": [{**e, "source_job": "points"} for e in found]}
        (worst,) = ocp_record.aggregate_excursions([point])
        self.assertEqual((worst["inst"], worst["min_v"], worst["max_time_outside_s"]), ("nrm", -1.01, None))
        self.assertIsNone(worst["max_v"])

    def test_standing_current_has_its_own_probe(self):
        ocp, hb = run_ocp.load_netlists()
        deck = run_ocp.point_deck("tt", 27.0, 3.3, ("a", "b"), ocp, hb)
        self.assertIn("m_i_q_st FIND i(viq)", deck)
        on_probe = [line.split()[0] for line in deck.splitlines() if "vina_st" in line.split()]
        self.assertEqual(on_probe, ["Viq", "Ir_st", "Ib_st", "Xo_st"])

    def test_mismatch_statistics_use_each_dies_measured_crossing(self):
        deck = run_ocp.mc_deck("ss", 125, 3.3, ("hb", "ocp"), 3, 1005)
        for k in range(3):
            self.assertIn(f"Xhb_{k} vin sw hg 0 0 half_bridge", deck.splitlines())
            self.assertIn(f"meas dc m_itrip__{k} FIND {run_ocp.xhs_id(k)} WHEN v(xo_{k}.raw)=1.65 cross=1", deck)
        log = mc_log(3)
        stats = run_ocp.mc_stats(run_ocp.analyze_mc(log), 3.3)
        self.assertAlmostEqual(stats["trip_mean_a"], 0.96)
        self.assertAlmostEqual(stats["trip_sigma_frac"], 0.01 / 0.96)
        self.assertAlmostEqual(stats["sense_finger_sigma_frac"], 1e-7 / 0.0002601)
        self.assertNotIn("ref_mirror_sigma_frac", stats)

        legacy = "".join(line for line in log.splitlines(keepends=True) if not line.startswith("m_itrip"))
        draws = run_ocp.analyze_mc(legacy)
        self.assertEqual(len(draws), 3)
        self.assertTrue(all(d["itrip"] is None for d in draws))
        stats = run_ocp.mc_stats(draws, 3.3)
        self.assertNotIn("trip_mean_a", stats)
        self.assertEqual((stats["n_trip"], stats["n"]), (0, 3))
        self.assertIn("ratio_sigma_frac", stats)

    def test_channel_and_source_timings_are_labeled_on_replay(self):
        unit = "pt-tt_27c_3p3v"
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            work = first_workspace(experiment)
            # Overlay a channel-probe run at a point with measured legacy source timings.
            log = ("m_xhs_channel_probe = 1\nm_i_trip = 0.91\n"
                   "m_a20_tx = 1.01e-7\nm_a20_toc = 1.13e-7\n")
            supplement(work, "static", "new-probe", unit, log, ("half_bridge.spice", "ocp.spice"))
            merged = merge.from_workspaces(str(work), str(work), "-")
            for rid in (merged, merge.from_record(merged)):
                data = read_record(experiment, rid)
                point = find_point(data, unit)
                runs = [point["dynamic"], *point["additional_dynamic"]]
                self.assertEqual({d["source_job"]: d["current_probe"] for d in runs},
                                 {"points": "pmos_source", "static-supplement": "xhs_channel"})
                summary = (experiment / "records" / f"{rid}.md").read_text()
                self.assertIn("| XHS channel | pulse 2.0 A | 1 | 12.00 to 12.00", summary)
                self.assertIn("| PMOS source | pulse 2.0 A | 32 |", summary)
                self.assertIn("| tt | 27 | 3.3 | static-supplement | 2.0 | 113.000 | -- | -- | unresolved | 12.00 |", summary)
                main = data["log_sources"][unit]
                self.assertEqual(len({s["deck_sha256"] for s in [main, *main["also_from"]]}), 2)
                for source in (main, *main["also_from"]):
                    deck = experiment / "corners" / rid / "decks" / (source["deck_sha256"] + ".spice.gz")
                    original = work / ("ocp" if source["job"] == "points" else "static") / (unit + ".spice")
                    self.assertEqual(gzip.decompress(deck.read_bytes()), original.read_bytes())

    def test_generated_decks_measure_the_reviewed_ff_pulse_and_ss_mismatch_cell(self):
        try:
            pdk, _, _ = buck.resolve_environment()
        except (buck.SmokeSkip, buck.SmokeRefused) as exc:
            self.skipTest(f"no pinned ngspice/PDK: {exc}")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copyfile(SIM / "spiceinit", root / ".spiceinit")
            (root / "half_bridge_mm.spice").write_text(run_ocp.mc_half_bridge())
            inc = (str(run_ocp.HB_NETLIST), str(run_ocp.OCP_NETLIST))

            def simulate(deck):
                deck = deck.replace("$PDK_ROOT/sky130A", str(pdk.path))
                (root / "test.spice").write_text(deck)
                run = subprocess.run(["ngspice", "-b", "test.spice"], cwd=root, capture_output=True,
                                     text=True, timeout=240, check=False)
                self.assertEqual(run.returncode, 0, run.stderr[-2000:])
                return run.stdout

            deck = run_ocp.point_deck("ff", -40, 5.5, inc, *run_ocp.load_netlists())
            # Reference the terminal-current crossing in the identical transient.
            deck = deck.replace("\n.endc", "\nmeas tran m_source_tx WHEN i(vhp_a20)=$itrip rise=1 td=0.1u\n.endc")
            vals = run_ocp.values(simulate(deck))
            self.assertEqual(vals["xhs_channel_probe"], 1)
            self.assertAlmostEqual(vals["i_trip"], 0.987961, delta=0.00001)
            self.assertAlmostEqual(vals["a20_tx"] * 1e9, 101.559, delta=0.01)
            self.assertGreater(vals["a20_tx"] - vals["source_tx"], 0.04e-9)

            mc = run_ocp.mc_deck("ss", 125, 3.3, ("half_bridge_mm.spice", inc[1]), 12, 1005)
            draws = run_ocp.analyze_mc(simulate(mc))
            stats = run_ocp.mc_stats(draws, 3.3)
            self.assertEqual(stats["n"], 12)
            self.assertAlmostEqual(stats["trip_mean_a"], 0.90917, delta=0.0001)
            self.assertAlmostEqual(statistics.stdev(d["itrip"] for d in draws), 0.00938, delta=0.0001)

    def test_bounded_jobs_cover_controls_and_channel_grid_once(self):
        jobs = list(run_ocp.batch_groups(merge.GRID, merge.CELLS, 2, *run_ocp.load_netlists()))
        ids = [unit for _, group in jobs for unit in group]
        self.assertCountEqual(ids, list(merge.unit_ids()))
        self.assertEqual([n for n, _ in jobs[:2]], ["nominal", "planted"])
        self.assertEqual(set(jobs[0][1]), {"pt-" + run_ocp.point_id(*p) for p in run_ocp.PLANT_POINTS})
        self.assertEqual(len({name for name, _ in jobs}), len(jobs))
        for _, group in jobs:
            self.assertLessEqual(120 + run_ocp.UNIT_TIMEOUT_S * len(group), 3600)

    def test_precomputed_planted_predictions_survive_publication_and_replay(self):
        # Use the archived calibration streams to exercise the bounded run's
        # first-job name and pre-run values without submitting a job in CI.
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            reports, logs = merge.load_record(FIRST)
            report = reports["points"]
            for runs in logs.values():
                for source in runs:
                    source["job"] = "nominal"
            nominal = {u: runs[0] for u, runs in logs.items() if u.startswith("pt-")}
            work = Path(tmp) / "fleet"
            work.mkdir()
            path = work / "planted-prediction.json"
            run_ocp.save_prediction(path, nominal, report)
            before = path.read_bytes()
            (work / "planted.request.json").touch()
            run_ocp.save_prediction(path, nominal, report)
            self.assertEqual(path.read_bytes(), before)
            prediction = json.loads(before)
            files = {n: (FIRST / "frozen" / n).read_text() for n in merge.NETLISTS}
            rid = merge.build({"nominal": report}, logs, files, path, ["test fixture"], None)
            for record in (rid, merge.from_record(rid)):
                data = read_record(experiment, record)
                self.assertEqual({p["point"]: p["predicted_a"] for p in data["planted"]}, prediction["predicted_a"])
            path.unlink()
            with self.assertRaisesRegex(ValueError, "missing pre-run prediction"):
                run_ocp.save_prediction(path, nominal, report)

    def test_planted_trip_matches_the_three_archived_predictions(self):
        try:
            pdk, _, _ = buck.resolve_environment()
        except (buck.SmokeSkip, buck.SmokeRefused) as exc:
            self.skipTest(f"no pinned ngspice/PDK: {exc}")
        baseline = run_ocp.EXPERIMENT / "corners" / "20261231-045122-0246e3d"
        predictions = json.loads((baseline / "results.json").read_text())["planted"]
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            shutil.copyfile(SIM / "spiceinit", work / ".spiceinit")
            plant = work / "ocp_planted.spice"
            plant.write_text(run_ocp.planted_ocp(run_ocp.OCP_NETLIST.read_text()))
            inc = (str(run_ocp.HB_NETLIST), str(plant))
            for point, prediction in zip(run_ocp.PLANT_POINTS, predictions, strict=True):
                with self.subTest(point=point):
                    self.assertEqual(prediction["point"], run_ocp.point_id(*point))
                    deck = run_ocp.point_deck(*point, inc, *run_ocp.load_netlists(), dynamic=False)
                    (work / "plant.spice").write_text(deck.replace("$PDK_ROOT/sky130A", str(pdk.path)))
                    run = subprocess.run(["ngspice", "-b", "plant.spice"], cwd=work, capture_output=True,
                                         text=True, timeout=120, check=True)
                    measured = run_ocp.values(run.stdout)["i_trip"]
                    self.assertLess(measured, prediction["nominal_a"])
                    self.assertAlmostEqual(measured, prediction["predicted_a"],
                                           delta=0.03 * prediction["predicted_a"])

    def test_off_pin_simulator_is_not_publishable(self):
        reports, logs = merge.load_record(FIRST)
        pins = run_ocp.toolchain_mod.load_pins(run_ocp.SIM_DIR)
        files = {n: (FIRST / "frozen" / n).read_text() for n in merge.NETLISTS}
        ocp_record.check_sources(reports, logs, pins, files)  # killed units need no engine or includes
        for unit in reports["points"]["units"]:
            if unit["id"] == "pt-tt_27c_3p3v":
                unit["engine_version"] = "46"
        with self.assertRaises(SystemExit):
            ocp_record.check_sources(reports, logs, pins, files)

    def test_requested_draws_come_from_submitted_decks(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for tag, count in (("ocp", 7), ("mc", 3)):
                deck = run_ocp.mc_deck("tt", 27.0, 3.3, ("half_bridge_mm.spice", "ocp.spice"), count, 1000)
                (work / f"{tag}.spice").write_text(deck)
                request = {"decks": [{"id": "mc-tt_27c_3p3v", "deck": f"{tag}.spice"}]}
                (work / f"{tag}.request.json").write_text(json.dumps(request))
                self.assertEqual(merge.requested_draws(merge.submitted_decks(work, tag)), count)

    def test_direct_submission_carries_the_verified_request_deck_into_the_record(self):
        unit = "pt-tt_27c_3p3v"
        files = {n: (FIRST / "frozen" / n).read_text() for n in merge.NETLISTS}
        deck = run_ocp.point_deck("tt", 27.0, 3.3, ("half_bridge.spice", "ocp.spice"), *run_ocp.load_netlists())
        report = json.loads(gzip.decompress((FIRST / "klt-sim-report-points.json.gz").read_bytes()))
        row = next(u for u in report["units"] if u["id"] == unit)
        stdout = ("m_i_trip = 0.91\n" + CONTROL_END).encode()
        row.update(deck_sha256=hashlib.sha256(deck.encode()).hexdigest(), stdout_sha256=hashlib.sha256(stdout).hexdigest())
        report["units"] = [row]
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out = work / "ocp-out" / unit
            out.mkdir(parents=True)
            (out / "stdout.bin").write_bytes(stdout)
            job_id = report["environment"]["remote"]["job_id"]

            def fleet_command(argv, **kwargs):
                if "--submit-only" in argv:
                    receipt = {"job_id": job_id}
                    (out.parent / "batch-receipt.json").write_text(json.dumps(receipt))
                    return subprocess.CompletedProcess(argv, 0, json.dumps(receipt), "")
                self.assertEqual(argv[-2:], ["--attach", job_id])
                (out.parent / "report.json").write_text(json.dumps(report))
                return subprocess.CompletedProcess(argv, 0, json.dumps(report), "")

            with mock.patch.object(run_ocp.subprocess, "run", side_effect=fleet_command) as command:
                with self.assertRaises(InterruptedError):
                    run_ocp.submit({unit: deck}, files, work, "ocp", 900, 0, stopping=lambda: command.call_count > 0)
                self.assertEqual(command.call_count, 1)
                self.assertTrue((out.parent / "batch-receipt.json").is_file())
                logs, fleet = run_ocp.submit({unit: deck}, files, work, "ocp", 900, 0)
                self.assertEqual(command.call_count, 2)
                self.assertEqual(run_ocp.submit({unit: deck}, files, work, "ocp", 900, 0), (logs, fleet))
                self.assertEqual(command.call_count, 2)
                (out.parent / "report.json").write_text(json.dumps({"error": {"message": "collection interrupted"}}))
                self.assertEqual(run_ocp.submit({unit: deck}, files, work, "ocp", 900, 0), (logs, fleet))
                self.assertEqual(command.call_count, 3)
                with self.assertRaisesRegex(ValueError, "saved inputs differ"):
                    run_ocp.submit({unit: deck + "* changed"}, files, work, "ocp", 900, 0)
                self.assertEqual(command.call_count, 3)
            self.assertEqual(logs[unit]["deck"], (work / "ocp" / f"{unit}.spice").read_bytes())
        pins = run_ocp.toolchain_mod.load_pins(run_ocp.SIM_DIR)
        verified = ocp_record.check_sources({"all": fleet}, {unit: [logs[unit]]}, pins, files)
        self.assertEqual(verified["all", unit], row["deck_sha256"])
        logs[unit]["log"] = logs[unit]["log"].replace("0.91", "0.19")
        with self.assertRaisesRegex(ValueError, "stdout checksum"):
            ocp_record.check_sources({"all": fleet}, {unit: [logs[unit]]}, pins, files)

    def test_concurrent_jobs_launch_planted_after_its_prediction_and_survive_a_failure(self):
        launched = []
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)

            def submit(decks, files, workdir, tag, timeout_s, wait_s, stopping):
                if tag == "planted":
                    self.assertTrue((work / "planted-prediction.json").is_file())
                launched.append(tag)
                if tag == "points-01":
                    raise SystemExit("points-01: no capacity")
                return {u: {"status": "pass"} for u in decks}, {}

            def predict(path, nominal, report):
                self.assertNotIn("planted", launched)
                path.write_text("{}")

            args = argparse.Namespace(draws=2, wait=0, max_in_flight=4)
            with mock.patch.object(run_ocp, "submit", side_effect=submit), \
                    mock.patch.object(run_ocp, "save_prediction", side_effect=predict), \
                    mock.patch.object(ocp_record, "check_sources"), \
                    mock.patch.object(merge, "build") as build, \
                    self.assertRaisesRegex(SystemExit, "points-01: no capacity"):
                run_ocp.run_batches(args, work)
            build.assert_not_called()
        self.assertEqual(len(launched), 24)
        self.assertEqual(len(set(launched)), 24)

    def test_sigint_drains_active_workers_before_unlocking_the_workspace(self):
        started, drained = Queue(), Queue()
        finish = threading.Event()
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            args = argparse.Namespace(workdir=work, draws=2, wait=0, max_in_flight=2)
            wait = run_ocp.wait

            def submit(decks, files, workdir, tag, timeout_s, wait_s, stopping):
                receipt = workdir / f"{tag}.receipt"
                receipt.write_text("submitted")
                started.put(tag)
                if not finish.wait(timeout=10):
                    raise RuntimeError("test did not release the active worker")
                fd = os.open(workdir, os.O_RDONLY)
                try:
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        drained.put(tag)
                finally:
                    os.close(fd)
                return {u: {"status": "pass"} for u in decks}, {}

            def interrupt(futures, **kwargs):
                self.assertCountEqual([started.get(timeout=5), started.get(timeout=5)],
                                      ["nominal", "mismatch-01"])
                os.kill(os.getpid(), signal.SIGINT)
                os.kill(os.getpid(), signal.SIGINT)
                finish.set()
                return wait(futures, **kwargs)

            with mock.patch.object(run_ocp.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)), \
                    mock.patch.object(run_ocp, "submit", side_effect=submit), \
                    mock.patch.object(run_ocp, "wait", side_effect=interrupt), \
                    mock.patch.object(ocp_record, "check_sources"), \
                    mock.patch.object(run_ocp, "save_prediction") as prediction, \
                    mock.patch.object(merge, "build") as build, self.assertRaises(KeyboardInterrupt):
                run_ocp.record_run(args)
            prediction.assert_not_called()
            build.assert_not_called()
            self.assertTrue(started.empty())
            self.assertCountEqual([drained.get_nowait(), drained.get_nowait()], ["nominal", "mismatch-01"])
            self.assertCountEqual([p.name for p in work.glob("*.receipt")],
                                  ["nominal.receipt", "mismatch-01.receipt"])
            fd = os.open(work, os.O_RDONLY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)

    def test_sigint_during_prediction_prevents_planted_submission(self):
        def submit(decks, files, workdir, tag, timeout_s, wait_s, stopping):
            self.assertEqual(tag, "nominal")
            return {u: {"status": "pass"} for u in decks}, {}

        def predict(path, nominal, report):
            os.kill(os.getpid(), signal.SIGINT)
            path.write_text("{}")

        args = argparse.Namespace(draws=2, wait=0, max_in_flight=1)
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(run_ocp, "submit", side_effect=submit) as fleet, \
                mock.patch.object(run_ocp, "save_prediction", side_effect=predict), \
                mock.patch.object(ocp_record, "check_sources"), self.assertRaises(KeyboardInterrupt):
            run_ocp.run_batches(args, Path(tmp))
        self.assertEqual(fleet.call_count, 1)

    def test_only_a_refused_launch_is_submitted_again_instead_of_attached(self):
        def launch(code):
            def run(argv, **kwargs):
                if "--cancel" in argv:
                    self.assertEqual(argv[-1], "j")
                    self.assertIn(code, ("batch_no_capacity", "batch_concurrency_cap"))
                    return subprocess.CompletedProcess(argv, 0, '{"job_id":"j","state":"cancelled"}', "")
                if "--attach" in argv:
                    self.assertEqual((code, argv[-1]), ("batch_launch_unknown", "j"))
                    raise SystemExit("attached unknown launch")
                self.assertIn("--submit-only", argv)
                out = Path(argv[argv.index("-o") + 1])
                out.mkdir(parents=True, exist_ok=True)
                (out / "batch-receipt.json").write_text(json.dumps({"job_id": "j"}))
                envelope = json.dumps({"error": {"code": code}}, separators=(",", ":"))
                long_diagnostics = "diagnostics\n" * 400
                if code == "batch_concurrency_cap":
                    return subprocess.CompletedProcess(argv, 1, "", long_diagnostics + envelope)
                return subprocess.CompletedProcess(argv, 1, envelope, long_diagnostics)
            return run

        for code in ("batch_no_capacity", "batch_concurrency_cap", "batch_launch_unknown"):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                with mock.patch.object(run_ocp.subprocess, "run", side_effect=launch(code)):
                    with self.assertRaisesRegex(SystemExit, code):
                        run_ocp.submit({"u": "deck"}, {}, work, "ocp", 900, 0)
                    message = "attached unknown launch" if code == "batch_launch_unknown" else code
                    with self.assertRaisesRegex(SystemExit, message):
                        run_ocp.submit({"u": "deck"}, {}, work, "ocp", 900, 0)
                kept = ["ocp-out"] if code == "batch_launch_unknown" else ["ocp-out.refused-1", "ocp-out.refused-2"]
                self.assertEqual(sorted(p.name for p in work.glob("ocp-out*")), kept)

    def test_failed_capacity_cancellation_is_retried_before_resubmitting(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out = work / "ocp-out"
            receipt = out / "batch-receipt.json"
            calls = []

            def run(argv, **kwargs):
                if "--cancel" in argv:
                    calls.append("cancel")
                    self.assertEqual(argv[-1], "first")
                    self.assertTrue((out / "launch-refused").is_file())
                    n = calls.count("cancel")
                    if n == 1:
                        return subprocess.CompletedProcess(argv, 1, "", "cancel failed")
                    result = {"job_id": "first", "state": "cancelled"}
                    if n == 2:
                        result["unterminated_instances"] = ["i-1"]
                    return subprocess.CompletedProcess(argv, 0, json.dumps(result), "")
                self.assertIn("--submit-only", argv)
                calls.append("submit")
                if calls.count("submit") > 1:
                    raise SystemExit("replacement submitted")
                out.mkdir()
                receipt.write_text('{"job_id":"first"}')
                return subprocess.CompletedProcess(argv, 1, '{"error":{"code":"batch_no_capacity"}}', "")

            with mock.patch.object(run_ocp.subprocess, "run", side_effect=run):
                for error in ("cancellation of first failed", "cancellation of first was incomplete"):
                    with self.assertRaisesRegex(SystemExit, error):
                        run_ocp.submit({"u": "deck"}, {}, work, "ocp", 900, 0)
                    self.assertEqual(json.loads(receipt.read_text())["job_id"], "first")
                    self.assertFalse((work / "ocp-out.refused-1").exists())
                with self.assertRaisesRegex(SystemExit, "replacement submitted"):
                    run_ocp.submit({"u": "deck"}, {}, work, "ocp", 900, 0)
            self.assertEqual(calls, ["submit", "cancel", "cancel", "cancel", "submit"])
            archive = work / "ocp-out.refused-1" / receipt.name
            self.assertEqual(json.loads(archive.read_text())["job_id"], "first")

    def test_saved_refusal_envelope_recovers_an_existing_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out = work / "ocp-out"
            receipt = out / "batch-receipt.json"
            report = out / "report.json"

            def run(argv, **kwargs):
                if "--cancel" in argv:
                    self.assertEqual(argv[-1], "first")
                    return subprocess.CompletedProcess(argv, 0, '{"job_id":"first","state":"cancelled"}', "")
                self.assertIn("--submit-only", argv)
                if not out.exists() and (work / "ocp-out.refused-1").exists():
                    raise SystemExit("replacement submitted")
                out.mkdir()
                receipt.write_text('{"job_id":"first"}')
                report.write_text('{"error":{"code":"batch_concurrency_cap"}}')
                raise SystemExit("legacy runner did not process the refusal")

            with mock.patch.object(run_ocp.subprocess, "run", side_effect=run):
                with self.assertRaisesRegex(SystemExit, "legacy runner"):
                    run_ocp.submit({"u": "deck"}, {}, work, "ocp", 900, 0)
                with self.assertRaisesRegex(SystemExit, "replacement submitted"):
                    run_ocp.submit({"u": "deck"}, {}, work, "ocp", 900, 0)

    def test_restart_resubmits_only_a_confirmed_unlaunched_job(self):
        nothing = '{"error":{"code":"batch_cancel_nothing_to_cancel"}}'
        cancelled = '{"job_id":"first","state":"cancelled"}'
        for state, unknown, cancel, restart in (
            ("submitted", None, (0, cancelled), "--submit-only"),
            ("submitted", None, (1, nothing), "--submit-only"),
            ("submitted", None, (1, "cancel failed"), None),
            ("submitted", True, None, "--attach"),
            ("launching", True, None, "--attach"),
            ("launched", None, None, "--attach"),
            (None, None, None, "--attach"),
        ):
            with self.subTest(state=state, unknown=unknown, cancel=cancel), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                out = work / "ocp-out"
                calls = []

                def run(argv, **kwargs):
                    if "--cancel" in argv:
                        calls.append("--cancel")
                        return subprocess.CompletedProcess(argv, *cancel, "")
                    calls.append("--attach" if "--attach" in argv else "--submit-only")
                    if len(calls) > 1:
                        raise SystemExit("restarted")
                    out.mkdir()
                    saved = {"job_id": "first", "launch_outcome_unknown": unknown}
                    if state:
                        saved["launch_state"] = state
                    (out / "batch-receipt.json").write_text(json.dumps(saved))
                    envelope = '{"error":{"code":"batch_client_interrupted"}}'
                    return subprocess.CompletedProcess(argv, 1, envelope, "")

                with mock.patch.object(run_ocp.subprocess, "run", side_effect=run):
                    with self.assertRaisesRegex(SystemExit, "batch_client_interrupted"):
                        run_ocp.submit({"u": "deck"}, {}, work, "ocp", 900, 0)
                    with self.assertRaisesRegex(SystemExit, "restarted" if restart else "cancellation of first failed"):
                        run_ocp.submit({"u": "deck"}, {}, work, "ocp", 900, 0)
                withdrawn = ["--cancel"] if cancel else []
                self.assertEqual(calls, ["--submit-only", *withdrawn, *([restart] if restart else [])])
                self.assertEqual((work / "ocp-out.refused-1").exists(), restart == "--submit-only")

    def test_merge_workspace_with_archived_first_job_report(self):
        with scratch_experiment() as (tmp, experiment):
            draws = 7
            work = first_workspace(experiment, draws)
            with mock.patch.dict(os.environ, PATH=tmp):
                rid = merge.from_workspaces(str(work), "-", "-")
            data = json.loads((experiment / "corners" / rid / "results.json").read_text())
            self.assertEqual((experiment / "records" / "LATEST").read_text().strip(), rid)
            rows = gzip.decompress((experiment / "corners" / rid / "extrema.csv.gz").read_bytes()).decode().splitlines()
            self.assertTrue(any(",st,sw,SW node,sw," in row for row in rows))
            self.assertTrue(any(",a20,xo,xm_nana,vgs," in row for row in rows))
        self.assertEqual(sum(p["static"]["i_trip_a"] is not None for p in data["points"]), 32)
        self.assertEqual(len(data["mismatch"]), 9)
        for point in merge.CELLS:
            self.assertEqual(data["log_sources"]["mc-" + run_ocp.point_id(*point)],
                             {"job": "points", "status": "error", "requested": draws, "stdout_bytes": 0,
                              "log_sha256": hashlib.sha256(b"").hexdigest()})

    def test_legacy_replay_recovers_the_executed_decks_and_blank_cap_extrema(self):
        prior = FIRST.parent / "20261229-224900-74f25fc"
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            (experiment / "corners" / prior.name).symlink_to(prior)
            rid = merge.from_record(prior.name)
            data = read_record(experiment, rid)
            bundle = experiment / "corners" / rid
            self.assertEqual(data["supersedes"], prior.name)
            report = json.loads(gzip.decompress((prior / "klt-sim-report-points.json.gz").read_bytes()))
            executed = [u for u in report["units"] if u["deck_sha256"]]
            self.assertEqual(len(executed), 32)
            for u in executed:
                digest = data["log_sources"][u["id"]]["deck_sha256"]
                deck = gzip.decompress((bundle / "decks" / f"{digest}.spice.gz").read_bytes())
                self.assertEqual(hashlib.sha256(deck).hexdigest(), u["deck_sha256"])
                self.assertIn(b"let im_st = i(vhp_st)", deck)
            self.assertEqual((bundle / "processing" / "run_ocp.py").read_bytes(), Path(run_ocp.__file__).read_bytes())
            summary = (experiment / "records" / f"{rid}.md").read_text()
            self.assertIn("5.550330 V at SS, 125 °C, VIN 5.5 V on the 2 A pulse", summary)
            self.assertIn("Observed minimum -0.030832 V", summary)
            self.assertIn("| 2 A pulse | 32 | 0 | 28 |", summary)
            self.assertNotIn("bounded by VIN", summary)
            # A modified archived deck cannot be used for a later record.
            digest = executed[0]["deck_sha256"]
            (bundle / "decks" / f"{digest}.spice.gz").write_bytes(gzip.compress(b"wrong probe"))
            with self.assertRaisesRegex(ValueError, executed[0]["id"]):
                merge.from_record(rid)
            self.assertEqual((experiment / "records/LATEST").read_text().strip(), rid)

    def test_changed_supplement_request_cannot_be_published(self):
        unit = "pt-tt_27c_3p3v"
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            work = first_workspace(experiment)
            supplement(work, "static", "retry", unit, "m_i_trip = 0.94\n", ("half_bridge.spice", "ocp.spice"))
            (work / "static" / (unit + ".spice")).write_text("a different static fixture\n")
            with self.assertRaisesRegex(ValueError, "static-supplement/" + unit):
                merge.from_workspaces(str(work), str(work), "-")
            self.assertFalse((experiment / "records/LATEST").exists())

    def test_no_stress_measurements_leave_all_cases_unknown(self):
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            work = first_workspace(experiment)
            out = work / "ocp-out"
            report = json.loads((out / "report.json").read_text())
            for row in report["units"]:
                row.update(status="error", exit_code=None, timed_out=True, deck_sha256=None)
                (out / row["id"] / "stdout.bin").write_bytes(b"")
                (out / row["id"] / "stderr.bin").write_bytes(b"")
            (out / "report.json").write_text(json.dumps(report))
            rid = merge.from_workspaces(str(work), "-", "-")
            for record in (rid, merge.from_record(rid)):
                summary = (experiment / "records" / f"{record}.md").read_text()
                self.assertIn("Voltage excursions are unknown", summary)
                self.assertIn("Minimum unknown. Maximum unknown.", summary)
                self.assertNotIn("No excursion", summary)
                self.assertIn("| tt | 27 | 3.3 | points | 1.5 | -- | -- | -- | unobserved | -- |", summary)
                for label in ocp_record.STRESS_CASES.values():
                    self.assertIn(f"| {label} | 0 | 0 | 60 |", summary)
            unit = "pt-tt_27c_3p3v"
            supplement(work, "static", "one-extremum", unit, "m_s__st__swmin = 0.1\n",
                       ("half_bridge.spice", "ocp.spice"))
            partial = merge.from_workspaces(str(work), str(work), "-")
            summary = (experiment / "records" / f"{partial}.md").read_text()
            self.assertIn("| static ramp | 0 | 1 | 59 |", summary)
            self.assertIn("No excursion was observed in the measured extrema.", summary)

    def test_static_retry_keeps_the_interrupted_logs_dynamic_values(self):
        unit, stress = "pt-tt_27c_3p3v", "s__xo_nrm__xm_nana__vds"
        partial = (f"m_i_trip = 0.93\nm_vm_trip = 0.2\nm_nrm_oc_max = 0.5\n"
                   f"m_{stress}__min = 0\nm_{stress}__max = 12\nm_{stress}__tlim = 1e-9\n")
        with scratch_experiment() as (tmp, experiment):
            work = first_workspace(experiment)
            interrupt_first(work, unit, partial)
            supplement(work, "static", "retry", unit, "m_i_trip = 0.94\n", ("half_bridge.spice", "ocp.spice"))

            with mock.patch.dict(os.environ, PATH=tmp):
                rid = merge.from_workspaces(str(work), str(work), "-")
                again = merge.from_record(rid)
            for record in (rid, again):
                data = json.loads((experiment / "corners" / record / "results.json").read_text())
                (point,) = [p for p in data["points"] if (p["corner"], p["temp"], p["vin"]) == ("tt", 27.0, 3.3)]
                self.assertEqual(point["static"]["i_trip_a"], 0.94)
                self.assertIs(point["dynamic"]["normal"]["false_trip"], True)
                self.assertEqual([(e["run"], e["max_v"]) for e in point["excursions"]], [("dynamic", 12.0)])
                source = data["log_sources"][unit]
                self.assertEqual((source["job"], source["status"]), ("static-supplement", "pass"))
                other, = source["also_from"]
                self.assertEqual((other["job"], other["status"]), ("points", "error"))
                self.assertNotEqual(other["log_sha256"], source["log_sha256"])

            # the interrupted job supplied measurements, so its engine pin still applies
            reports, logs = merge.load_record(experiment / "corners" / rid)
            (kept,) = [u for u in reports["points"]["units"] if u["id"] == unit]
            kept["engine_version"] = "46"
            files = {n: (FIRST / "frozen" / n).read_text() for n in merge.NETLISTS}
            pins = run_ocp.toolchain_mod.load_pins(run_ocp.SIM_DIR)
            with self.assertRaises(SystemExit):
                ocp_record.check_sources(reports, logs, pins, files)
            # Keep the main source valid but remove just the unit named by also_from.
            reports["points"]["units"].remove(kept)
            with self.assertRaisesRegex(ValueError, unit):
                ocp_record.check_sources(reports, logs, pins, files)

    def test_stress_and_crossing_calibration_follow_their_own_run(self):
        unit = "pt-tt_27c_3p3v"
        static = "m_s__xo_st__xm_nana__vgs__"
        rated = "m_s__xo_nrm__xm_nana__vgs__"
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            work = first_workspace(experiment)
            log = work / "ocp-out" / unit / "stdout.bin"
            interrupt_first(work, unit, log.read_text().split(rated + "tout")[0])
            # Give the retry a distinguishable trip calibration. Stress readings
            # are from the nominal static-only ngspice 47 rerun.
            retry = (f"m_i_trip = 0.94\nm_d_trip = -0.002\n{static}min = -0.1627453052\n"
                     f"{static}max = 3.2999999815\n{static}tlim = 3.8720750931e-5\n")
            supplement(work, "static", "retry", unit, retry, ("half_bridge.spice", "ocp.spice"))
            merged = merge.from_workspaces(str(work), str(work), "-")
            for rid in (merged, merge.from_record(merged)):
                data = read_record(experiment, rid)
                point = find_point(data, unit)
                self.assertEqual(point["static"]["i_trip_a"], 0.94)
                dynamic = point["dynamic"]
                self.assertEqual((dynamic["source_job"], dynamic["i_trip_a"], dynamic["d_trip_v"]),
                                 ("points", 0.908715, -0.00193661))
                self.assertAlmostEqual(dynamic["r05"]["delay_s"] * 1e9, 12.07)
                screens = {(e["source_job"], e["inst"]): (e["min_v"], e["time_outside_s"], e["time_past_marginal_s"])
                           for e in point["excursions"] if e["device"] == "xm_nana" and e["pair"] == "vgs"}
                self.assertEqual(screens["points", "xo_st"], (-0.1821257182, None, 1.0365650452e-6))
                self.assertEqual(screens["static-supplement", "xo_st"], (-0.1627453052, 3.8720750931e-5, None))
                self.assertEqual(screens["points", "xo_nrm"], (-0.2883248653, None, None))
                rated_screen = next(s for s in point["stress_screens"] if s["case"] == "nrm" and s["source_job"] == "points")
                self.assertGreater(rated_screen["observed_extrema"], 0)
                self.assertLess(rated_screen["observed_extrema"], rated_screen["expected_extrema"])
                self.assertIn("s__xo_nrm__xm_nanb__vgs__min", rated_screen["missing_extrema"])
                self.assertIn("| rated-load edges | 31 | 1 | 28 |",
                              (experiment / "records" / f"{rid}.md").read_text())
                worst = {e["source_job"]: e for e in data["excursions"]
                         if e["device"] == "xm_nana" and e["inst"] == "st" and e["pair"] == "vgs"}
                self.assertEqual(worst["static-supplement"]["max_time_outside_s"], 3.8720750931e-5)
                self.assertIsNone(worst["points"]["max_time_outside_s"])

    def test_missing_report_unit_or_wrong_include_cannot_advance_latest(self):
        unit = "pt-tt_27c_3p3v"
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            work = first_workspace(experiment)
            rid = merge.from_workspaces(str(work), "-", "-")
            latest = experiment / "records/LATEST"
            report = experiment / "corners" / rid / "klt-sim-report-points.json.gz"
            saved = report.read_bytes()
            report.unlink()
            with self.assertRaisesRegex(ValueError, "points"):
                merge.from_record(rid)
            self.assertEqual(latest.read_text().strip(), rid)
            rep = json.loads(gzip.decompress(saved))
            rep["units"] = [u for u in rep["units"] if u["id"] != unit]
            report.write_bytes(gzip.compress(json.dumps(rep).encode()))
            with self.assertRaisesRegex(ValueError, unit):
                merge.from_record(rid)
            self.assertEqual(latest.read_text().strip(), rid)
            report.write_bytes(saved)

            path = report.parent / "logs/point-tt_27c_3p3v.log.gz"
            saved_log = path.read_bytes()
            path.write_bytes(gzip.compress(b""))
            with self.assertRaisesRegex(ValueError, unit):
                merge.from_record(rid)
            self.assertEqual(latest.read_text().strip(), rid)
            path.write_bytes(saved_log)

            out = supplement(work, "static", "wrong-circuit", unit, "m_i_trip = 0.464141\n",
                             ("half_bridge.spice", "ocp_planted.spice"))
            rep = json.loads((out / "report.json").read_text())
            hashes = rep["units"][0]["include_sha256"]
            hashes["ocp.spice"] = hashes.pop("ocp_planted.spice")
            (out / "report.json").write_text(json.dumps(rep))
            with self.assertRaisesRegex(ValueError, unit):
                merge.from_workspaces(str(work), str(work), "-")
            self.assertEqual(latest.read_text().strip(), rid)

    def test_later_mismatch_supplement_keeps_prior_static_trip_and_provenance(self):
        static, mc = "pt-ff_125c_3p3v", "mc-tt_27c_3p3v"
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            work = first_workspace(experiment)
            supplement(work, "static", "static-retry", static, "m_i_trip = 0.912074\n",
                       ("half_bridge.spice", "ocp.spice"))
            prior = merge.from_workspaces(str(work), str(work), "-")
            supplement(work, "mc", "mc-retry", mc, mc_log(8), ("half_bridge_mm.spice", "ocp.spice"))
            merged = merge.from_workspaces(str(work), "-", str(work))
            self.assertEqual(read_record(experiment, merged)["supersedes"], prior)
            for rid in (merged, merge.from_record(merged)):
                data = read_record(experiment, rid)
                self.assertEqual(sum(p["static"]["i_trip_a"] is not None for p in data["points"]), 33)
                point = find_point(data, static)
                self.assertEqual(point["static"]["i_trip_a"], 0.912074)
                self.assertEqual(data["environments"][data["log_sources"][static]["job"]]["job_id"], "static-retry")
                cell = next(m for m in data["mismatch"] if m["corner"] == "tt" and m["temp"] == 27)
                self.assertEqual((len(cell["draws"]), cell["requested"]), (8, 8))
                self.assertEqual(data["environments"][cell["source_job"]]["job_id"], "mc-retry")

            latest = (experiment / "records/LATEST").read_text()
            with self.assertRaisesRegex(ValueError, "newer record"):
                merge.from_record(prior)
            self.assertEqual((experiment / "records/LATEST").read_text(), latest)

    def test_legacy_combined_log_needs_its_original_workspaces(self):
        unit = "pt-tt_27c_3p3v"
        with scratch_experiment() as (tmp, experiment), mock.patch.dict(os.environ, PATH=tmp):
            work = first_workspace(experiment)
            interrupt_first(work, unit, "m_i_trip = 0.908715\nm_nrm_oc_max = 0.001\n")
            (work / "ocp-out" / unit / "stderr.bin").unlink()
            supplement(work, "static", "retry", unit, "m_i_trip = 0.94\n", ("half_bridge.spice", "ocp.spice"))
            rid = merge.from_workspaces(str(work), str(work), "-")
            logs = experiment / "corners" / rid / "logs"
            primary = logs / "point-tt_27c_3p3v.log.gz"
            other = logs / "point-tt_27c_3p3v.1.log.gz"
            # Recreate the prior writer's on-disk join order and primary selection.
            data = read_record(experiment, rid)
            meta = data["log_sources"][unit]
            self.assertEqual(meta["job"], "static-supplement")
            for source in (meta, *meta["also_from"]):
                source.pop("log_sha256")
                source.pop("stdout_bytes")
            (logs.parent / "results.json").write_text(json.dumps(data))
            # Legacy ingestion added another newline to each stdout stream.
            joined = gzip.decompress(other.read_bytes()) + b"\n\n" + gzip.decompress(primary.read_bytes()) + b"\n"
            primary.write_bytes(gzip.compress(joined))
            other.unlink()
            with self.assertRaisesRegex(ValueError, "separate log"):
                merge.from_record(rid)
            with self.assertRaisesRegex(ValueError, "separate log"):
                merge.from_workspaces(str(work), "-", "-")
            self.assertEqual((experiment / "records/LATEST").read_text().strip(), rid)
            recovered = merge.from_workspaces(str(work), str(work), "-")
            rep, sources = merge.load_record(experiment / "corners" / recovered)
            self.assertEqual({s["job"]: run_ocp.values(s["log"])["i_trip"] for s in sources[unit]},
                             {"points": 0.908715, "static-supplement": 0.94})
            self.assertEqual(rep["static-supplement"]["environment"]["remote"]["job_id"], "retry")

    def test_klt_version_preserves_successful_output(self):
        with mock.patch.object(ocp_record.subprocess, "check_output", return_value="klt 0.10.10\n"):
            self.assertEqual(ocp_record._klt_version(), "klt 0.10.10")

    def test_reprocessing_without_a_nominal_keeps_other_points(self):
        load = merge.load_record

        def without_nominal(bundle):
            reports, logs = load(bundle)
            next(u for u in reports["points"]["units"] if u["id"] == "pt-tt_27c_3p3v")["status"] = "error"
            logs["pt-tt_27c_3p3v"][0].update(status="error", log="")
            return reports, logs

        with scratch_experiment() as (tmp, experiment):
            with mock.patch.dict(os.environ, PATH=tmp), \
                    mock.patch.object(run_ocp, "OCP_NETLIST", experiment / "absent.spice"), \
                    mock.patch.object(merge, "load_record", without_nominal):
                rid = merge.from_record(FIRST.name)
            self.assertNotEqual(rid, FIRST.name)
            bundle = experiment / "corners" / rid
            self.assertFalse((bundle / INCOMPLETE_MARKER).exists())
            self.assertEqual((experiment / "records" / "LATEST").read_text().strip(), rid)
            self.assertIn("klt on the record-writing host: `unknown`",
                          (experiment / "records" / f"{rid}.md").read_text())
            text = (bundle / "results.json").read_text()
            data = json.loads(text, parse_constant=self.fail)  # no NaN tokens
            self.assertEqual(data["klt"], "unknown")
            self.assertEqual(data["supersedes"], FIRST.name)
            self.assertEqual(sum(p["static"]["i_trip_a"] is not None for p in data["points"]), 31)
            self.assertIsNone(data["planted"][0]["predicted_a"])

    def test_partial_unit_log_does_not_block_publication(self):
        load = merge.load_record

        def truncated(bundle):
            reports, logs = load(bundle)
            entry = logs["pt-tt_27c_3p3v"][0]
            next(u for u in reports["points"]["units"] if u["id"] == "pt-tt_27c_3p3v")["status"] = "error"
            head, sep, tail = entry["log"].partition("\nm_i_trip")
            entry.update(status="error", log=head + sep + tail.split("\n")[0] + "\n")
            return reports, logs

        with scratch_experiment() as (_, experiment), mock.patch.object(merge, "load_record", truncated):
            rid = merge.from_record(FIRST.name)
            data = json.loads((experiment / "corners" / rid / "results.json").read_text())
        (point,) = [p for p in data["points"] if (p["corner"], p["temp"], p["vin"]) == ("tt", 27.0, 3.3)]
        self.assertIsNotNone(point["static"]["i_trip_a"])
        self.assertIsNone(point["static"]["d_trip_v"])
        self.assertIsNone(point["static"]["vsd_mismatch_v"])
        self.assertEqual(point["dynamic"], {})

    def test_failed_retry_keeps_the_measured_mismatch_cell_and_its_source(self):
        unit = "mc-tt_27c_3p3v"
        deck = run_ocp.mc_deck("tt", 27.0, 3.3, ("half_bridge_mm.spice", "ocp.spice"), 5, 1000).encode()
        logs = {unit: [{"status": "pass", "log": mc_log(5) + CONTROL_END, "stderr": "", "job": "all",
                        "unit": unit, "requested": 5, "deck": deck}]}
        merge.adopt(logs, {unit: {"status": "error", "log": "", "job": "mismatch", "unit": unit, "requested": 3}})
        self.assertEqual((logs[unit][0]["job"], logs[unit][0]["requested"]), ("all", 5))

        load = merge.load_record

        def with_retry(bundle):
            reports, loaded = load(bundle)
            if bundle.name == FIRST.name:
                reports = {"all": reports["points"]}
                for entry in loaded.values():
                    entry[0]["job"] = "all"
                loaded[unit] = logs[unit]
                # the injected log needs the pinned engine a finished unit reports
                done = next(u for u in reports["all"]["units"] if u["status"] == "pass")
                for u in reports["all"]["units"]:
                    if u["id"] == unit:
                        u.update(status="pass", engine_version=done["engine_version"],
                                 deck_sha256=hashlib.sha256(deck).hexdigest(),
                                 include_sha256={n: hashlib.sha256((FIRST / "frozen" / n).read_bytes()).hexdigest()
                                                 for n in ("half_bridge_mm.spice", "ocp.spice")})
                retry = json.loads(json.dumps(reports["all"]))
                retry["environment"]["remote"]["job_id"] = "retry"
                retry["units"] = [dict(next(u for u in retry["units"] if u["id"] == unit),
                                       status="error", deck_sha256=None)]
                reports["mismatch"] = retry
            return reports, loaded

        with scratch_experiment() as (_, experiment):
            with mock.patch.object(merge, "load_record", with_retry):
                rid = merge.from_record(FIRST.name)
            bundle = experiment / "corners" / rid
            data = json.loads((bundle / "results.json").read_text())
            reloaded, failed = merge.load_record(bundle)[1][unit]
            self.assertEqual((failed["job"], failed["status"], failed["log"]), ("mismatch", "error", ""))
            # a first job published under run_ocp.py's report name is still found as parent
            (experiment / "corners" / FIRST.name).unlink()
            job = json.loads(gzip.decompress((bundle / "klt-sim-report-all.json.gz").read_bytes()))
            self.assertEqual(merge.published(job["environment"]["remote"]["job_id"]), rid)
        (cell,) = [m for m in data["mismatch"] if (m["corner"], m["temp"]) == ("tt", 27.0)]
        self.assertEqual((len(cell["draws"]), cell["requested"], cell["source_job"]), (5, 5, "all"))
        self.assertEqual((reloaded["job"], reloaded["requested"]), ("all", 5))


if __name__ == "__main__":
    unittest.main()
