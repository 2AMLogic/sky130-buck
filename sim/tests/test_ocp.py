"""Current-limit bench (sim/ocp): netlist screen, planted edit and excursions."""

from __future__ import annotations

import contextlib
import gzip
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
        points = [{"corner": "ff", "temp": -40.0, "vin": v, "excursions": [e]} for v, e in ((5.5, old), (5.0, new))]
        (worst,) = ocp_record.aggregate_excursions(points)
        # one unknown exact duration leaves the longest unknown, not the other point's value
        self.assertEqual((worst["max_time_outside_s"], worst["max_time_past_marginal_s"]), (None, 1.155e-9))

    def test_false_trip_is_kept_without_a_static_crossing(self):
        dy = {"nrm_oc_max": 3.35133, "nrm_tblk": 1.3e-7, "nrm_thg": 1.0e-7}
        res = run_ocp.analyze_point("tt", 27.0, 3.3, {}, dy)
        self.assertIsNone(res["static"]["i_trip_a"])
        self.assertTrue(res["dynamic"]["normal"]["false_trip"])
        self.assertAlmostEqual(res["dynamic"]["normal"]["blank_s"], 3e-8)
        self.assertIsNone(res["dynamic"]["r05"]["delay_s"])
        self.assertIsNone(res["dynamic"]["a15"]["asserted"])

    def test_sw_out_of_window_aggregates(self):
        found = run_ocp.excursions({"s__nrm__swmin": -1.01}, 3.3)
        point = {"corner": "tt", "temp": 27.0, "vin": 3.3, "excursions": found}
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
        ocp_record.check_simulator(reports, [logs], pins)  # killed units are ignored
        for unit in reports["points"]["units"]:
            if unit["id"] == "pt-tt_27c_3p3v":
                unit["engine_version"] = "46"
        with self.assertRaises(SystemExit):
            ocp_record.check_simulator(reports, [logs], pins)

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
            work = experiment / f"ocp-{FIRST.name}-replay"
            out = work / "ocp-out"
            out.mkdir(parents=True)
            report_text = gzip.decompress((FIRST / "klt-sim-report-points.json.gz").read_bytes())
            (out / "report.json").write_bytes(report_text)
            for unit, (kind, point_id) in merge.unit_ids().items():
                log = FIRST / "logs" / f"{kind}-{point_id}.log.gz"
                (out / unit).mkdir()
                (out / unit / "stdout.bin").write_bytes(gzip.decompress(log.read_bytes()))

            shutil.copytree(FIRST / "frozen", work / "ocp")
            draws = 7
            decks = []
            for point in merge.CELLS:
                unit = f"mc-{run_ocp.point_id(*point)}"
                path = f"ocp/{unit}.spice"
                deck = run_ocp.mc_deck(*point, ("half_bridge_mm.spice", "ocp.spice"), draws, 1000)
                (work / path).write_text(deck)
                decks.append({"id": unit, "deck": path})
            (work / "ocp.request.json").write_text(json.dumps({"decks": decks}))

            with mock.patch.dict(os.environ, PATH=tmp):
                rid = merge.from_workspaces(str(work), "-", "-")
            data = json.loads((experiment / "corners" / rid / "results.json").read_text())
            self.assertEqual((experiment / "records" / "LATEST").read_text().strip(), rid)
        self.assertEqual(sum(p["static"]["i_trip_a"] is not None for p in data["points"]), 32)
        self.assertEqual(len(data["mismatch"]), 9)
        for deck in decks:
            self.assertEqual(data["log_sources"][deck["id"]],
                             {"job": "points", "status": "error", "requested": draws})

    def test_static_retry_keeps_the_interrupted_logs_dynamic_values(self):
        unit, stress = "pt-tt_27c_3p3v", "s__xo_nrm__xm_nana__vds"
        partial = (f"m_i_trip = 0.93\nm_vm_trip = 0.2\nm_nrm_oc_max = 0.5\n"
                   f"m_{stress}__min = 0\nm_{stress}__max = 12\nm_{stress}__tlim = 1e-9\n")
        with scratch_experiment() as (tmp, experiment):
            work = experiment / f"ocp-{FIRST.name}-replay"
            report = json.loads(gzip.decompress((FIRST / "klt-sim-report-points.json.gz").read_bytes()))
            (first,) = [u for u in report["units"] if u["id"] == unit]
            retry = {**report, "units": [dict(first, status="pass")]}
            retry["environment"] = json.loads(json.dumps(report["environment"]))
            retry["environment"]["remote"]["job_id"] = "retry"
            first["status"] = "error"
            for out, rep in ((work / "ocp-out", report), (work / "static-out", retry)):
                out.mkdir(parents=True)
                (out / "report.json").write_text(json.dumps(rep))
            for other, (kind, point_id) in merge.unit_ids().items():
                log = gzip.decompress((FIRST / "logs" / f"{kind}-{point_id}.log.gz").read_bytes())
                (work / "ocp-out" / other).mkdir()
                (work / "ocp-out" / other / "stdout.bin").write_bytes(log)
            (work / "ocp-out" / unit / "stdout.bin").write_text(partial)
            (work / "static-out" / unit).mkdir()
            (work / "static-out" / unit / "stdout.bin").write_text("m_i_trip = 0.94\n")
            shutil.copytree(FIRST / "frozen", work / "ocp")
            deck = run_ocp.mc_deck("tt", 27.0, 3.3, ("half_bridge_mm.spice", "ocp.spice"), 2, 1000)
            (work / "mc.spice").write_text(deck)
            (work / "ocp.request.json").write_text(
                json.dumps({"decks": [{"id": "mc-tt_27c_3p3v", "deck": "mc.spice"}]}))

            with mock.patch.dict(os.environ, PATH=tmp):
                rid = merge.from_workspaces(str(work), str(work), "-")
                again = merge.from_record(rid)
            for record in (rid, again):
                data = json.loads((experiment / "corners" / record / "results.json").read_text())
                (point,) = [p for p in data["points"] if (p["corner"], p["temp"], p["vin"]) == ("tt", 27.0, 3.3)]
                self.assertEqual(point["static"]["i_trip_a"], 0.94)
                self.assertIs(point["dynamic"]["normal"]["false_trip"], True)
                self.assertEqual([(e["run"], e["max_v"]) for e in point["excursions"]], [("dynamic", 12.0)])
                self.assertEqual(data["log_sources"][unit], {
                    "job": "static-supplement", "status": "pass",
                    "also_from": [{"job": "points", "status": "error"}]})

            # the interrupted job supplied measurements, so its engine pin still applies
            reports, logs = merge.load_record(experiment / "corners" / rid)
            (kept,) = [u for u in reports["points"]["units"] if u["id"] == unit]
            kept["engine_version"] = "46"
            with self.assertRaises(SystemExit):
                ocp_record.check_simulator(reports, [logs], run_ocp.toolchain_mod.load_pins(run_ocp.SIM_DIR))

    def test_klt_version_preserves_successful_output(self):
        with mock.patch.object(ocp_record.subprocess, "check_output", return_value="klt 0.10.10\n"):
            self.assertEqual(ocp_record._klt_version(), "klt 0.10.10")

    def test_reprocessing_without_a_nominal_keeps_other_points(self):
        load = merge.load_record

        def without_nominal(bundle):
            reports, logs = load(bundle)
            logs["pt-tt_27c_3p3v"].update(status="error", log="")
            return reports, logs

        with scratch_experiment() as (tmp, experiment):
            with mock.patch.dict(os.environ, PATH=tmp), \
                    mock.patch.object(run_ocp, "EXPERIMENT", experiment), \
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
            entry = logs["pt-tt_27c_3p3v"]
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
        logs = {unit: {"status": "pass", "log": mc_log(5), "job": "all", "unit": unit, "requested": 5}}
        merge.adopt(logs, {unit: {"status": "error", "log": "", "job": "mismatch", "unit": unit, "requested": 3}})
        self.assertEqual((logs[unit]["job"], logs[unit]["requested"]), ("all", 5))

        load = merge.load_record

        def with_retry(bundle):
            reports, loaded = load(bundle)
            if bundle.name == FIRST.name:
                reports = {"all": reports["points"]}
                for entry in loaded.values():
                    entry["job"] = "all"
                loaded[unit] = dict(logs[unit])
                # the injected log needs the pinned engine a finished unit reports
                done = next(u for u in reports["all"]["units"] if u["status"] == "pass")
                for u in reports["all"]["units"]:
                    if u["id"] == unit:
                        u.update(status="pass", engine_version=done["engine_version"])
                retry = json.loads(json.dumps(reports["all"]))
                retry["environment"]["remote"]["job_id"] = "retry"
                reports["mismatch"] = retry
            return reports, loaded

        with scratch_experiment() as (_, experiment):
            with mock.patch.object(merge, "load_record", with_retry):
                rid = merge.from_record(FIRST.name)
            bundle = experiment / "corners" / rid
            data = json.loads((bundle / "results.json").read_text())
            reloaded = merge.load_record(bundle)[1][unit]
            # a first job published under run_ocp.py's report name is still found as parent
            (experiment / "corners" / FIRST.name).unlink()
            job = json.loads(gzip.decompress((bundle / "klt-sim-report-all.json.gz").read_bytes()))
            self.assertEqual(merge.published(job["environment"]["remote"]["job_id"]), rid)
        (cell,) = [m for m in data["mismatch"] if (m["corner"], m["temp"]) == ("tt", 27.0)]
        self.assertEqual((len(cell["draws"]), cell["requested"], cell["source_job"]), (5, 5, "all"))
        self.assertEqual((reloaded["job"], reloaded["requested"]), ("all", 5))


if __name__ == "__main__":
    unittest.main()
