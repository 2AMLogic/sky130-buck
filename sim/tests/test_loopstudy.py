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


if __name__ == "__main__":
    unittest.main()
