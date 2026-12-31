"""Current-limit bench (sim/ocp): netlist screen, planted edit and excursions."""

from __future__ import annotations

import contextlib
import gzip
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(SIM / "ocp"))

import merge  # noqa: E402
import ocp_record  # noqa: E402
import run_ocp  # noqa: E402
from harness.report import INCOMPLETE_MARKER  # noqa: E402

FIRST = run_ocp.EXPERIMENT / "corners" / "20261229-134016-b1824ec"


@contextlib.contextmanager
def scratch_experiment():
    """A throwaway sim/ocp that holds the first record's bundle."""
    with tempfile.TemporaryDirectory() as tmp:
        experiment = Path(tmp)
        (experiment / "records").mkdir()
        for name in ("run_ocp.py", "ocp_record.py", "supplement.py", "merge.py"):
            (experiment / name).write_text("")
        (experiment / "corners").mkdir()
        (experiment / "corners" / FIRST.name).symlink_to(FIRST)
        with mock.patch.object(run_ocp, "EXPERIMENT", experiment):
            yield tmp, experiment


def mc_log(draws: int) -> str:
    return "".join(f"m_isns__{k} = {26e-5 + k * 1e-7}\nm_vsd__{k} = {0.2 + k * 1e-4}\n"
                   f"m_im__{k} = {0.9 + k * 1e-3}\nm_swt__{k} = {3.1 - k * 1e-4}\n" for k in range(draws))


def first_workspace(experiment, draws=7):
    work = experiment / f"ocp-{FIRST.name}-replay"
    out = work / "ocp-out"
    out.mkdir(parents=True)
    report = gzip.decompress((FIRST / "klt-sim-report-points.json.gz").read_bytes())
    (out / "report.json").write_bytes(report)
    for unit, (kind, pid) in merge.unit_ids().items():
        (out / unit).mkdir()
        log = FIRST / "logs" / f"{kind}-{pid}.log.gz"
        stdout = gzip.decompress(log.read_bytes())
        if stdout:
            (out / unit / "stdout.bin").write_bytes(stdout)
    shutil.copytree(FIRST / "frozen", work / "ocp")
    write_mc_request(work, "ocp", merge.CELLS, draws)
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
    report["units"] = [row]
    report["environment"]["remote"]["job_id"] = job_id
    out = work / f"{tag}-out"
    (out / unit).mkdir(parents=True)
    (out / unit / "stdout.bin").write_text(log)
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

    def test_static_retry_cannot_supply_another_runs_missing_calibration(self):
        runs = [{"job": "static", "status": "pass", "log": "m_i_trip = 0.94\n"},
                {"job": "points", "status": "error", "log": "m_r05_tx = 1e-6\nm_r05_toc = 1.01e-6\n"}]
        dynamic = ocp_record.point_result(("tt", 27, 3.3), runs, {})["dynamic"]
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

    def test_sw_out_of_window_aggregates(self):
        found = run_ocp.excursions({"s__nrm__swmin": -1.01}, 3.3)
        point = {"corner": "tt", "temp": 27.0, "vin": 3.3, "excursions": [{**e, "source_job": "points"} for e in found]}
        (worst,) = ocp_record.aggregate_excursions([point])
        self.assertEqual((worst["inst"], worst["min_v"], worst["max_time_outside_s"]), ("nrm", -1.01, None))

    def test_standing_current_has_its_own_probe(self):
        ocp, hb = run_ocp.load_netlists()
        deck = run_ocp.point_deck("tt", 27.0, 3.3, ("a", "b"), ocp, hb)
        self.assertIn("m_i_q_st FIND i(viq)", deck)
        on_probe = [line.split()[0] for line in deck.splitlines() if "vina_st" in line.split()]
        self.assertEqual(on_probe, ["Viq", "Ir_st", "Ib_st", "Xo_st"])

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
                self.assertEqual(merge.requested_draws(work, tag), count)

    def test_merge_workspace_with_archived_first_job_report(self):
        with scratch_experiment() as (tmp, experiment):
            draws = 7
            work = first_workspace(experiment, draws)
            with mock.patch.dict(os.environ, PATH=tmp):
                rid = merge.from_workspaces(str(work), "-", "-")
            data = json.loads((experiment / "corners" / rid / "results.json").read_text())
            self.assertEqual((experiment / "records" / "LATEST").read_text().strip(), rid)
        self.assertEqual(sum(p["static"]["i_trip_a"] is not None for p in data["points"]), 32)
        self.assertEqual(len(data["mismatch"]), 9)
        for point in merge.CELLS:
            self.assertEqual(data["log_sources"]["mc-" + run_ocp.point_id(*point)],
                             {"job": "points", "status": "error", "requested": draws,
                              "log_sha256": hashlib.sha256(b"").hexdigest()})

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
            write_mc_request(work, "mc", [("tt", 27, 3.3)], 8)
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
            (logs.parent / "results.json").write_text(json.dumps(data))
            joined = gzip.decompress(other.read_bytes()) + b"\n" + gzip.decompress(primary.read_bytes())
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
        logs = {unit: [{"status": "pass", "log": mc_log(5), "job": "all", "unit": unit, "requested": 5}]}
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
                                 include_sha256={n: hashlib.sha256((FIRST / "frozen" / n).read_bytes()).hexdigest()
                                                 for n in ("half_bridge_mm.spice", "ocp.spice")})
                retry = json.loads(json.dumps(reports["all"]))
                retry["environment"]["remote"]["job_id"] = "retry"
                reports["mismatch"] = retry
            return reports, loaded

        with scratch_experiment() as (_, experiment):
            with mock.patch.object(merge, "load_record", with_retry):
                rid = merge.from_record(FIRST.name)
            bundle = experiment / "corners" / rid
            data = json.loads((bundle / "results.json").read_text())
            reloaded, = merge.load_record(bundle)[1][unit]
            # a first job published under run_ocp.py's report name is still found as parent
            (experiment / "corners" / FIRST.name).unlink()
            job = json.loads(gzip.decompress((bundle / "klt-sim-report-all.json.gz").read_bytes()))
            self.assertEqual(merge.published(job["environment"]["remote"]["job_id"]), rid)
        (cell,) = [m for m in data["mismatch"] if (m["corner"], m["temp"]) == ("tt", 27.0)]
        self.assertEqual((len(cell["draws"]), cell["requested"], cell["source_job"]), (5, 5, "all"))
        self.assertEqual((reloaded["job"], reloaded["requested"]), ("all", 5))


if __name__ == "__main__":
    unittest.main()
