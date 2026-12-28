"""Hermetic unit tests for harness/runner.py's ``run_grid``.

No PDK, no ngspice: ``run_point`` and the artifact-ID check are replaced, so
only the grid's own collection, callback and preflight behaviour is exercised.

Run: python3 -m unittest discover -s sim/tests -t sim/tests
"""

from __future__ import annotations

import os
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import runner


class RunGridTest(unittest.TestCase):
    def _run(self, points, run_point, **kwargs):
        with mock.patch.object(runner, "run_point", run_point), mock.patch.object(
            runner, "check_unique_artifact_ids"
        ):
            return runner.run_grid(None, None, points, Path("work"), **kwargs)

    def test_results_follow_grid_order_when_later_point_finishes_first(self):
        second_reported = threading.Event()
        reported = []

        def run_point(tb, pdk, point, workdir, **kwargs):
            if point == "first":
                if not second_reported.wait(timeout=10):
                    raise AssertionError("second callback never fired")
            return "result-" + point

        def on_result(result):
            reported.append(result)
            if result == "result-second":
                second_reported.set()

        results = self._run(
            ["first", "second"], run_point, jobs=2, on_result=on_result
        )

        self.assertEqual(reported, ["result-second", "result-first"])
        self.assertEqual(results, ["result-first", "result-second"])

    def test_serial_results_and_callbacks_follow_grid_order(self):
        reported = []

        def run_point(tb, pdk, point, workdir, **kwargs):
            return "result-" + point

        results = self._run(
            ["first", "second"], run_point, jobs=1, on_result=reported.append
        )

        self.assertEqual(results, ["result-first", "result-second"])
        self.assertEqual(reported, results)

    def test_duplicate_ids_raise_before_any_point_runs(self):
        run_point = mock.Mock()
        refusal = ValueError("duplicate artifact id")
        for jobs in (1, 2):
            with self.subTest(jobs=jobs), mock.patch.object(
                runner, "run_point", run_point
            ), mock.patch.object(
                runner, "check_unique_artifact_ids", side_effect=refusal
            ):
                with self.assertRaisesRegex(ValueError, "duplicate artifact id"):
                    runner.run_grid(
                        None, None, ["a", "a"], Path("work"), jobs=jobs
                    )
        run_point.assert_not_called()


if __name__ == "__main__":
    unittest.main()
