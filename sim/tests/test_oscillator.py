"""Oscillator bench: netlist gate, deck composition and waveform reduction.

No PDK or ngspice needed; the netlist gate skips without klt and xschem.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness import oscillator as osc  # noqa: E402

REPO = osc.SIM_DIR.parent


def synthetic(period: float = 500e-9, vin: float = 3.3, *, stop_at: float | None = None,
              reset: bool = True) -> dict[str, list[float]]:
    """An ideal clock (10 ns pulses from 2 us) and a sawtooth of 0.1 x VIN."""
    wave: dict[str, list[float]] = {n: [] for n in ("t", "clk", "ramp", "ivd", "ivi")}
    for i in range(int(osc.T_STOP_S / 1e-9) + 1):
        t = i * 1e-9
        phase = (t - 2e-6) % period
        running = t >= 2e-6 and (stop_at is None or t < stop_at)
        wave["t"].append(t)
        wave["clk"].append(1.8 if running and phase < 10e-9 else 0.0)
        if not running:
            y = 0.0
        elif reset:
            y = 0.0 if phase < 20e-9 else 0.1 * vin * (phase - 20e-9) / (period - 20e-9)
        else:
            y = 0.1 * vin
        wave["ramp"].append(y)
        wave["ivd"].append(-30e-6)
        wave["ivi"].append(-1e-6)
    return wave


def alternating_clock() -> dict:
    """A clock alternating between 480 ns and 520 ns periods."""
    wave = synthetic()
    samples = len(wave["t"])
    high = {edge + offset for start in range(2000, samples, 1000)
            for edge in (start, start + 480) for offset in range(10)}
    wave["clk"] = [1.8 if i in high else 0.0 for i in range(samples)]
    return osc.measure(wave, 3.3)


class ReductionTest(unittest.TestCase):
    def test_a_clean_waveform_passes_and_reads_back(self):
        r = osc.measure(synthetic(), 3.3)
        self.assertEqual([k for k, ok in r["checks"].items() if not ok], [])
        self.assertAlmostEqual(r["f_hz"], 2e6, delta=100)
        self.assertAlmostEqual(r["i_vddc_a"], 30e-6, delta=1e-9)
        self.assertAlmostEqual(r["i_vin_a"], 1e-6, delta=1e-10)
        self.assertAlmostEqual(r["ramp_swing_per_vin"], 0.1, delta=0.001)
        self.assertLess(r["t_startup_s"], 2.6e-6)

    def test_an_oscillation_that_stops_fails_startup(self):
        r = osc.measure(synthetic(stop_at=8e-6), 3.3)
        self.assertFalse(r["checks"]["startup_sustained"])

    def test_a_clock_that_stops_in_the_window_has_no_settled_frequency(self):
        # Stopped 1.5 us before the end, and with one edge missing (1.33 periods).
        for period, stop_at in ((500e-9, 8.51e-6), (600e-9, 9.3e-6)):
            r = osc.measure(synthetic(period, stop_at=stop_at), 3.3)
            self.assertAlmostEqual(r["f_hz"], 1 / period, delta=100)
            self.assertIsNone(r["t_startup_s"])
            self.assertFalse(r["checks"]["settled"])
            self.assertIsNone(osc.settled_frequency(r | {"status": "pass"}))

    def test_a_non_finite_extremum_leaves_only_that_pair_unavailable(self):
        devices = [{"name": "XM1", "model": "pfet_g5v0d10v5", "d": "a", "g": "b", "s": "c", "b": "e"}]
        for bad in ("nan", "-inf", "inf", "failed"):
            log = "".join(f"m_t0_{p}_{m} = {bad if (p, m) == ('vds', 'min') else '-1.0'}\n"
                          for p in ("vds", "vgs", "vbs") for m in ("min", "max"))
            meas = {k: osc._meas_value(v) for k, v in osc._MEAS_RE.findall(log)}
            r = osc.terminals(meas, devices)
            self.assertEqual(r["missing"], 1)
            self.assertEqual(sorted(r["rows"]["XM1"]), ["vbs", "vgs"])
            json.dumps(r, allow_nan=False)

    def test_no_oscillation_fails_every_check(self):
        r = osc.measure(synthetic(stop_at=0.0), 3.3)
        self.assertIsNone(r["f_hz"])
        self.assertFalse(any(r["checks"].values()))

    def test_a_ramp_that_never_resets_fails_the_reset_check(self):
        r = osc.measure(synthetic(reset=False), 3.3)
        self.assertFalse(r["checks"]["ramp_reset"])


class WaveFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wave = synthetic()
        samples = zip(cls.wave["t"], cls.wave["clk"], cls.wave["ramp"], cls.wave["ivd"], cls.wave["ivi"])
        cls.rows = [f"{t} {clk} {t} {ramp} {t} {ivd} {t} {ivi}"
                    for t, clk, ramp, ivd, ivi in samples]

    def reduce_rows(self, rows):
        case = osc.case("code", "tt", 27.0, 3.3, 16)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wave.txt"
            path.write_text("\n".join(rows) + "\n")
            units = {case["id"]: {"status": "pass", "wave": path, "log": ""}}
            return osc.reduce_units([case], units, {"oscillator.spice": osc.DESIGN_NETLIST.read_text()})[0]

    def test_swapping_adjacent_samples_invalidates_a_passing_point(self):
        result = self.reduce_rows(self.rows)
        self.assertEqual(result["status"], "pass")
        for metric, expected in osc.measure(self.wave, 3.3).items():
            self.assertEqual(result[metric], expected, metric)

        rows = self.rows.copy()
        rows[6500], rows[6501] = rows[6501], rows[6500]
        result = self.reduce_rows(rows)
        self.assertEqual(result["status"], "error")
        self.assertRegex(result["error"], r"wave\.txt.*not monotonic")
        self.assertIsNone(result["f_hz"])
        self.assertEqual(result["checks"], {})

    def test_swapping_one_vector_between_samples_is_an_error(self):
        # The row timestamps in column 1 stay in order; only one (time, value)
        # pair moves, so each vector's own time column has to be checked.
        for column, name in enumerate(("ramp", "ivd", "ivi"), 1):
            with self.subTest(name=name):
                split = [row.split() for row in self.rows]
                pair = slice(2 * column, 2 * column + 2)
                split[6999][pair], split[7000][pair] = split[7000][pair], split[6999][pair]
                result = self.reduce_rows([" ".join(row) for row in split])
                self.assertEqual(result["status"], "error")
                self.assertRegex(result["error"], rf"wave\.txt.*'{name}' time .* differs")
                self.assertIsNone(result["f_hz"])
                self.assertEqual(result["checks"], {})

    def test_incomplete_and_unexpected_wave_formats_are_errors(self):
        singlescale = [f"{t} 0 0 0 0" for t in self.wave["t"]]
        for kind, rows in (
            ("short", self.rows[-99:]),
            ("truncated", self.rows[:-20]),
            ("header", ["time clk time ramp time ivd time ivi", *self.rows]),
            ("singlescale", singlescale),
            ("ragged", [*self.rows[:-1], "1e-5 0"]),
            ("non-finite repeated scale", [*self.rows[:-1], "1e-5 0 nan 0 1e-5 0 1e-5 0"]),
        ):
            with self.subTest(kind=kind):
                result = self.reduce_rows(rows)
                self.assertEqual(result["status"], "error")
                self.assertIn("wave.txt", result["error"])
                self.assertIsNone(result["f_hz"])


class TerminalTest(unittest.TestCase):
    DEVICES = [{"name": "XN", "d": "a", "g": "b", "s": "VGND", "b": "VGND", "model": "nfet_01v8"}]

    def test_excursions_are_split_by_polarity(self):
        meas = {"t0_vds_min": -0.1, "t0_vds_max": 2.0, "t0_vgs_min": 0.0, "t0_vgs_max": 1.8}
        t = osc.terminals(meas, self.DEVICES)
        self.assertEqual([e["pair"] for e in t["over"]], ["vds"])
        self.assertEqual([e["value"] for e in t["reverse"]], [-0.1])
        self.assertEqual(t["missing"], 0)

    def test_an_unprinted_pair_is_counted_missing(self):
        self.assertEqual(osc.terminals({}, self.DEVICES)["missing"], 2)


class QualificationTest(unittest.TestCase):
    def test_a_lead_within_twice_the_step_change_is_unresolved(self):
        self.assertFalse(osc.selection_resolved({"missing": [], "margin_hz": 170.0, "step_delta_hz": 160.0}))
        self.assertTrue(osc.selection_resolved({"missing": [], "margin_hz": 2630.0, "step_delta_hz": 260.0}))
        self.assertFalse(osc.selection_resolved({"missing": [], "margin_hz": 2630.0, "step_delta_hz": None}))

    def test_a_gap_near_the_limit_is_provisional_on_either_side(self):
        bound = osc.gap_bound_hz({"a": {"step_delta_hz": 260.0}, "b": {"step_delta_hz": 690.0}})
        self.assertEqual(bound, 1380.0)
        self.assertTrue(osc.gap_provisional(39606.0, bound))
        self.assertTrue(osc.gap_provisional(40853.0, bound))
        self.assertFalse(osc.gap_provisional(41884.0, bound))
        self.assertTrue(osc.gap_provisional(41884.0, None))
        self.assertIsNone(osc.gap_bound_hz({"a": {"step_delta_hz": 260.0}, "b": {"step_delta_hz": None}}))

    def test_the_largest_gap_is_taken_between_frequency_neighbours(self):
        self.assertEqual(osc.largest_gap_codes({0: 1.0, 1: 5.0, 2: 2.0}), (2, 1))

    def test_an_extremum_is_conditional_only_if_no_resolved_section_reaches_it(self):
        rows = [{"section": "ss", "x": 3.2}, {"section": "fs", "x": 3.2001}, {"section": "fs", "x": 4.13}]
        self.assertTrue(osc.extremum_is_conditional(rows, "x", 4.13, {"fs"}))
        self.assertFalse(osc.extremum_is_conditional(rows, "x", 3.2001, {"fs"}))


class RecordTest(unittest.TestCase):
    def setUp(self):
        self.bundle = osc.EXPERIMENT_DIR / "corners" / "20261229-194825-5cefab0"
        self.data = json.loads((self.bundle / "results.json").read_text())

    def test_missing_candidate_keeps_grid_and_extrema_conditional(self):
        codes = [r for r in self.data["results"] if r["case"]["kind"] == "code"]
        for r in codes:
            if r["case"]["section"] == "fs" and r["case"]["code"] == 15:
                r["f_hz"] = None
        self.data["selection"]["fs"].update(osc.select_codes(codes)["fs"])
        report = osc.render(self.data)
        self.assertIn("| fs | 16 | 17 | 39.07 | n/a | **UNRESOLVED** (unavailable trim codes 15) "
                      "(incomplete 250/50 ps comparisons for codes 15) |", report)
        self.assertIn("| unresolved | yes | yes | unresolved | 16 |", report)
        self.assertIn("Points conditional on an unresolved code selection: 12 of 60: `fs` code 16", report)
        self.assertEqual(report.count("| 16 (conditional) |"), 12)
        self.assertIn("| total | -6.43 | +4.13 (conditional) |", report)

    def test_lone_measured_code_has_no_runner_up_or_gap(self):
        codes = [r for r in self.data["results"] if r["case"]["kind"] == "code"
                 and (r["case"]["section"] != "fs" or r["case"]["code"] == 16)]
        self.data["selection"]["fs"].update(osc.select_codes(codes)["fs"])
        report = osc.render(self.data)
        self.assertIn("| fs | 16 | n/a | n/a |", report)
        self.assertEqual(report.count("| 16 (conditional) |"), 12)
        self.assertIn("| fs | 2.0187 | 2.0187 | 1 | n/a | n/a | unresolved |", report)

    def test_missing_neighbour_refinements_leave_the_grid_conditional(self):
        for r in self.data["results"]:
            c = r["case"]
            if c["kind"] == "refine" and c["section"] == "fs" and c["code"] in (15, 17):
                r.update(status="missing", f_hz=None, checks={})
        report = osc.render(self.data)
        self.assertIn("| fs | 16 | 15 | 0.17 | n/a | **UNRESOLVED** "
                      "(incomplete 250/50 ps comparisons for codes 15, 17) |", report)
        self.assertEqual(report.count("| 16 (conditional) |"), 12)
        self.assertIn("| total | -6.43 | +4.13 (conditional) |", report)

    def test_unsettled_refinement_is_unavailable_even_with_a_25_ps_result(self):
        refine = next(r for r in self.data["results"]
                      if r["case"]["kind"] == "refine" and r["case"]["section"] == "tt"
                      and r["case"]["code"] == 15 and r["case"]["step"] == osc.T_STEP_REFINE_S)
        refine.update(alternating_clock())
        report = osc.render(self.data)
        self.assertIn("| tt | 15 | 16 | 2.63 | n/a | **UNRESOLVED** "
                      "(incomplete 250/50 ps comparisons for codes 15) |", report)
        self.assertIn("| tt | 15 | 50 | n/a | n/a |", report)
        self.assertEqual(report.count("| 15 (conditional) |"), 12)

    def test_unsettled_frequency_cannot_win_trim_selection(self):
        codes = [r for r in self.data["results"] if r["case"]["kind"] == "code"]
        candidate = next(r for r in codes if r["case"]["section"] == "tt" and r["case"]["code"] == 16)
        candidate.update(alternating_clock())
        self.assertFalse(candidate["checks"]["settled"])
        self.assertAlmostEqual(candidate["f_hz"], 1_988_636.36, delta=100)
        selected = osc.select_codes(codes)["tt"]
        self.assertEqual(selected["selected"], 15)
        self.assertEqual(selected["missing"], [16])
        self.assertNotIn(16, selected["f_hz"])

    def test_missing_calibration_loses_one_frequency_and_twelve_decompositions(self):
        grid = {(r["case"]["section"], r["case"]["temp"], r["case"]["vin"]): r
                for r in self.data["results"] if r["case"]["kind"] == "grid"}
        grid["tt", 27, 3.3]["f_hz"] = None
        # An out-of-allocation frequency still counts even when its calibration is missing.
        grid["tt", -40, 5]["f_hz"] = 2.4e6
        report = osc.render(self.data)
        self.assertIn("Points with no frequency result: 1 of 60.", report)
        self.assertIn("The error decomposition is incomplete at 12 of 60 points.", report)
        self.assertIn("calibration reference affects all grid points in tt.", report)
        self.assertIn("| tt | 27 | 3.3 | 15 | n/a | n/a | n/a | n/a | n/a |", report)
        self.assertIn("| tt | -40 | 5 | 15 | 2.4000 | +20.00 | n/a | n/a | +17.738 |", report)
        self.assertIn("| total | -6.43 | +20.00 | ±15 | 59 | 1 |", report)
        self.assertIn("| ±2 | 48 | 0 |", report)
        self.assertIn("| ±8 | 48 | 0 |", report)
        self.assertIn("| ±4 | 56 | 1 |", report)

    def test_unsettled_calibration_is_excluded_but_retained_as_a_raw_reading(self):
        cal = next(r for r in self.data["results"] if r["case"]["kind"] == "grid"
                   and r["case"]["section"] == "tt" and r["case"]["temp"] == 27 and r["case"]["vin"] == 3.3)
        cal.update(alternating_clock())
        self.assertAlmostEqual(cal["f_hz"], 1_988_636.36, delta=100)
        report = osc.render(self.data)
        self.assertIn("Points with no frequency result: 0 of 60.", report)
        self.assertIn("Points with a raw frequency excluded from comparisons: 1 of 60.", report)
        self.assertIn("The error decomposition is incomplete at 12 of 60 points.", report)
        self.assertIn("calibration reference affects all grid points in tt.", report)
        self.assertIn("| tt | 27 | 3.3 | 15 | n/a | n/a | n/a | n/a | n/a |", report)
        self.assertIn("| total | -6.43 | +4.13 (conditional) | ±15 | 59 | 0 |", report)
        self.assertIn("| ±2 | 48 | 0 |", report)
        self.assertIn("| ±8 | 48 | 0 |", report)
        self.assertIn("| ±4 | 56 | 0 |", report)

    def test_no_grid_measurements_leave_all_error_terms_unevaluated(self):
        grid = [r["case"] for r in self.data["results"] if r["case"]["kind"] == "grid"]
        other = [r for r in self.data["results"] if r["case"]["kind"] != "grid"]
        self.data["results"] = other + osc.reduce_units(grid, {}, {})
        report = osc.render(self.data)
        self.assertIn("Points with no frequency result: 60 of 60.", report)
        self.assertIn("The error decomposition is incomplete at 60 of 60 points.", report)
        self.assertIn("| total | n/a | n/a | ±15 | 0 | n/a |", report)

    def test_report_counts_each_side_of_the_terminal_windows_by_case_group(self):
        report = osc.render(self.data)
        self.assertIn("| Graded | Rated | 105 | 63 | 0 | 168 |", report)
        self.assertIn("| Graded | Reverse | 4348 | 4191 | 0 | 8539 |", report)
        self.assertIn("| Ungraded trim sweep and faults (250 ps) | Rated | 214 | 26 | 48 | 288 |", report)
        self.assertIn("| Ungraded trim sweep and faults (250 ps) | Reverse | 6695 | 6446 | 100 | 13241 |", report)

    def test_fault_decks_and_reduction_use_the_connected_gates(self):
        netlists = osc.fault_netlists((self.bundle / "oscillator.spice").read_text())
        affected = {"no_discharge": "XMDIS", "no_ramp_reset": "XMRR"}
        nominal = osc.case("code", "tt", 27.0, 3.3, 16)
        nominal_deck = osc.compose(nominal, netlists, "model.lib")
        indices = {d["name"]: i for i, d in enumerate(osc.mos_devices(netlists["oscillator.spice"]))}
        with tarfile.open(self.bundle / "decks-logs.tar.gz") as archive, patch.object(
            osc, "read_wave", return_value=synthetic()
        ):
            for archived in self.data["results"]:
                c = archived["case"]
                if c["kind"] != "fault":
                    continue
                with self.subTest(fault=c["fault"]):
                    device = affected[c["fault"]]
                    probe = f"m_t{indices[device]}_vgs"
                    deck = osc.compose(c, netlists, "model.lib")
                    self.assertIn(f'.include "oscillator_{c["fault"]}.spice"', deck)
                    self.assertIn(probe, nominal_deck)
                    self.assertNotIn(probe, deck)
                    with archive.extractfile(f"{c['id']}.log") as log_file:
                        log = log_file.read().decode()
                    self.assertIn(probe, log)
                    units = {c["id"]: {"status": "pass", "wave": Path("wave.txt"), "log": log}}
                    measured = osc.reduce_units([c], units, netlists)[0]["terminals"]
                    self.assertEqual(measured["rows"][device]["vgs"], [0.0, 0.0])
                    self.assertEqual(measured, archived["terminals"])

    def test_committed_record_replays_byte_for_byte(self):
        record = osc.EXPERIMENT_DIR / "records" / f"{self.data['record_id']}.md"
        self.assertEqual(osc.render(self.data).encode(), record.read_bytes())


class DesignTest(unittest.TestCase):
    def test_vin_reaches_only_the_ramp_resistor(self):
        cards = [l for l in osc.DESIGN_NETLIST.read_text().splitlines()
                 if l.startswith("X") and "VIN" in l.split()[1:5]]
        self.assertEqual([c.split()[0] for c in cards], ["XRR"])

    def test_the_ramp_node_is_switched_by_a_5v_device(self):
        by_name = {d["name"]: d for d in osc.mos_devices(osc.DESIGN_NETLIST.read_text())}
        self.assertEqual(by_name["XMRR"]["model"], "nfet_g5v0d10v5")

    def test_fault_netlists_each_change_one_card(self):
        text = osc.DESIGN_NETLIST.read_text()
        for name, netlist in osc.fault_netlists(text).items():
            changed = sum(a != b for a, b in zip(text.splitlines(), netlist.splitlines()))
            self.assertEqual(changed, 0 if name == "oscillator.spice" else 1, name)

    def test_grid_covers_c_full_at_each_selected_code(self):
        cases = osc.grid_cases({s: 16 for s in osc.SECTIONS})
        self.assertEqual(sum(c["kind"] == "grid" for c in cases), 60)
        self.assertEqual(len({c["id"] for c in cases}), len(cases))
        self.assertEqual(len({c["id"] for c in osc.code_cases()}), 162)


class CommittedNetlistTest(unittest.TestCase):
    def test_committed_netlist_matches_its_schematic(self):
        klt = shutil.which("klt")
        if not (klt and shutil.which("xschem")):
            self.skipTest("klt netlist gate: klt or xschem is not installed")
        proc = subprocess.run(
            [klt, "netlist", str(REPO / "design/oscillator/oscillator.sch"), "-o", str(osc.DESIGN_NETLIST),
             "--block", "--pdk", "sky130A", "--rcfile", str(REPO / "design/xschemrc"),
             "--relative-paths", "--canonical-wrap", "--check"], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
