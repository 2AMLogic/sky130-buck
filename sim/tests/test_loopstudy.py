"""Averaged loop study (issue #26): root isolation, model validation, grading."""
import json
import math
import sys
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(SIM / "loop-study"))

import run_study as S  # noqa: E402
import screen as SC  # noqa: E402
from harness import loopstudy as L  # noqa: E402
from harness import looptran as T  # noqa: E402
from harness import rational as R  # noqa: E402

LIMITS = dict(fc_band=(100e3, 200e3), pm_min=45.0, gm_min=10.0)


def analysis(unity=(), negative=(), unresolved=(), stable="stable"):
    u = [L.Contact("unity", 1.0, hz, "", pm, None, 1.0, 0.0) for hz, pm in unity]
    n = [L.Contact("negative-real", 1.0, 1.0, "", None, gm, 1.0, 0.0) for gm in negative]
    return L.LoopAnalysis(u, n, 0, {}, {}, [], stable, -1.0, 0.0, 0, 0, True, list(unresolved))


class TestRoots(unittest.TestCase):
    def test_tangency_with_other_stationary_points_in_the_bracket(self):
        # (x-1)^2 ((x-5)^2 + 1): the only real root is the double root at 1
        roots = R.isolate_real_roots([26, -62, 47, -12, 1])
        self.assertEqual(len(roots), 1)
        self.assertFalse(roots[0].simple)
        self.assertAlmostEqual(float(roots[0].value), 1.0, places=9)

    def test_poles_decades_apart_are_located(self):
        want = [-1e3, -1e5, -1e7, -1e9, -5e10]
        got = sorted(r.real for r in R.poly_roots(R.poly_from_roots(want)))
        for g, w in zip(got, sorted(want)):
            self.assertAlmostEqual(g / w, 1.0, places=6)


class TestExtraction(unittest.TestCase):
    """The all-typical case: no PDK or ngspice needed."""

    @classmethod
    def setUpClass(cls):
        fx = next(f for f in L.fixtures() if f.kind == "typical")
        cls.bench = L.AveragedBuck(fx, L.OperatingPoint(1.8, 3.3, 0.25), S.candidate())
        cls.model = cls.bench.rational()
        cls.analysis = cls.bench.analyze(cls.model)

    def test_default_cut_is_the_summing_junction(self):
        self.assertEqual(self.bench.cut, "junction")

    def test_model_matches_direct_solves_at_ghz(self):
        for hz in (6.7e9, 3e10, 1e12):
            direct = self.bench.direct_loop(L.TWO_PI * hz)
            self.assertLess(abs(self.model.value(2j * math.pi * hz) - direct) / abs(direct), 1e-9)

    def test_every_contact_is_supported_by_the_circuit(self):
        self.assertEqual(self.analysis.unresolved, [])
        for c in self.analysis.negative_real:
            if 0 < c.omega < math.inf:
                lv = self.bench.direct_loop(c.omega)
                self.assertLess(abs(lv.imag), 1e-6 * abs(lv))

    def test_poles_are_resolved(self):
        self.assertTrue(self.analysis.poles)
        self.assertTrue(all(math.isfinite(p["re"]) for p in self.analysis.poles))


class TestGrades(unittest.TestCase):
    def test_no_negative_real_contact_passes_gain_margin(self):
        g = analysis(unity=[(150e3, 60.0)]).grade(**LIMITS)
        self.assertIs(g["gain_margin"], True)
        self.assertIs(S.overall(g), True)

    def test_incomplete_search_keeps_proven_failures_only(self):
        g = analysis(unity=[(150e3, 60.0)], negative=[7.96], unresolved=["x"]).grade(**LIMITS)
        self.assertIsNone(g["phase_margin"])
        self.assertIs(g["gain_margin"], False)
        self.assertIs(S.overall(g), False)

    def test_solver_error_is_ungraded(self):
        self.assertIsNone(S.overall(dict.fromkeys(S.GRADES)))

    def test_unresolved_numbers_serialize_as_strict_json(self):
        text = json.dumps(S.json_safe({"a": math.nan, "b": [math.inf]}), allow_nan=False)
        self.assertEqual(json.loads(text), {"a": None, "b": ["inf"]})

class TestReferenceChecks(unittest.TestCase):
    def test_lc_dc_gain_and_displaced_zero(self):
        checks = SC.reference_checks(S.candidate())
        for name in ("lc_resonance", "dc_plant_gain", "displaced_zero"):
            self.assertTrue(checks[name]["ok"], name)


class TestTrailingMean(unittest.TestCase):
    """Spec 0.4 continuous trailing mean on synthetic traces."""

    #: window 2; y is 0 at every knot and knot shifted by the window except
    #: that it turns between them
    T_V = ([0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0], [0.0, 0.0, 0.0, 0.0, 2.0, -2.0, 0.0, 0.0])

    def test_interior_excursion_between_knots_is_found(self):
        t, v = self.T_V
        pieces = T.trailing_mean_pieces(t, v, 2.0)
        # between t = 4 and 5, y'(t) = (v(t) - v(t - 2)) / 2 = 1 - 2 (t - 4):
        # y is 0.5 at both knots and 0.75 at t = 4.5
        at_knots = [p[2] for p in pieces if p[0] in (4.0, 5.0)]
        self.assertEqual(at_knots, [0.5, 0.5])
        self.assertAlmostEqual(T.peak_deviation([p for p in pieces if p[1] <= 5.0], 0.0, 4.0), 0.75)
        # a band that holds both knot values is still left between them
        out = T.last_outside([p for p in pieces if p[1] <= 5.0], 0.0, 0.6, 4.0)
        self.assertAlmostEqual(out, 4.5 + math.sqrt(0.15), places=6)
        self.assertIsNone(T.last_outside([p for p in pieces if p[1] <= 5.0], 0.0, 0.75, 4.0))  # edge is inside

    def test_recovery_needs_confirmation(self):
        t, v = self.T_V
        pieces = T.trailing_mean_pieces(t, v, 2.0)
        self.assertEqual(T.recovery(pieces, 0.0, 10.0, 4.0, 1.0), (0.0, None))
        self.assertIsNone(T.recovery(pieces, 0.0, 0.55, 4.0, 40.0)[0])

    def test_integral_form_is_exact_at_knots(self):
        t = [0.0, 1.0, 2.0, 3.0]
        q = [0.0, 1.0, 3.0, 6.0]
        self.assertEqual([p[2] for p in T.integral_mean_pieces(t, q, 2)], [1.5])


class TestAgreement(unittest.TestCase):
    def test_inclusive_30_percent_passes(self):
        iv = T.margin((10.0, 10.0), (13.0, 13.0))
        self.assertEqual(iv, (0, 0))
        self.assertEqual(T.grade_margin([iv] * 3, True)["grade"], "pass")

    def test_more_than_30_percent_fails(self):
        iv = T.margin((10.0, 10.0), (13.01, 13.01))
        self.assertEqual(T.grade_margin([iv] * 3, True)["grade"], "fail")

    def test_interval_spanning_the_limit_is_ungraded(self):
        iv = T.margin((10.0, 10.0), (12.99, 13.01))
        self.assertEqual(T.grade_margin([iv] * 3, True)["grade"], "ungraded")

    @staticmethod
    def cycles(valley=0.1, pulses=1):
        good = {"k": 0, "pulses": 1, "t_off": 1.0, "il_min": 0.1}
        return [good, {"k": 1, "pulses": pulses, "t_off": 1.0, "il_min": valley}]

    def test_skipped_pulse_or_1_ma_valley_leaves_comparison_ungraded(self):
        iv = [T.margin((10.0, 10.0), (10.0, 10.0))] * 3
        self.assertIs(T.mode_check(self.cycles(), 0)["ok"], True)
        for bad in (self.cycles(pulses=0), self.cycles(valley=1e-3)):
            check = T.mode_check(bad, 0)
            self.assertIs(check["ok"], False)
            self.assertEqual(T.grade_margin(iv, check["ok"])["grade"], "ungraded")


class TestFeedforwardModel(unittest.TestCase):
    """The #40 candidate on the all-typical case."""

    @classmethod
    def setUpClass(cls):
        cls.amp, cls.fit = S.fitted_amplifier()
        cls.fx = next(f for f in L.fixtures() if f.kind == "typical")

    def test_amplifier_fit_tracks_the_committed_trace(self):
        self.assertLess(self.fit["max_error"]["all"]["gain_db"], 0.2)
        self.assertLess(self.fit["max_error"]["all"]["phase_deg"], 0.5)

    def test_contacts_resolve_and_model_matches_direct_solves(self):
        bench = L.AveragedBuck(self.fx, L.OperatingPoint(1.8, 3.3, 0.25), S.candidate_ff(), self.amp)
        model = bench.rational()
        an = bench.analyze(model)
        self.assertEqual(an.unresolved, [])
        self.assertEqual(an.stable, "stable")
        self.assertLess(model.verify, L.MODEL_REL_TOL)

    def test_feedforward_removes_vin_from_low_frequency_gain(self):
        gains = []
        for vin in (3.0, 5.5):
            bench = L.AveragedBuck(self.fx, L.OperatingPoint(1.8, vin, 0.25), S.candidate_ff(), self.amp)
            gains.append(abs(bench.evaluate_loop(2j * math.pi * 1e3)))
        self.assertLess(abs(gains[1] / gains[0] - 1), 0.02)


if __name__ == "__main__":
    unittest.main()
