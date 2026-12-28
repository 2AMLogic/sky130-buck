"""Replay frozen VDRV ramps and emit the accepted steps bracketing each crossing.

Run from sim/ with python3 -m harness.vdrv_events [--jobs N] corners-dir ...
The CSV has one row per record, point and threshold. Times are seconds.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from . import buck
from .pdk import Pdk
from .report import INCOMPLETE_MARKER
from .runner import first_simulator_error, parse_measurements
from .vdrv import VDRV_TARGET_V, VGS_LIMIT_V, ramp_timing


def event_brackets(samples: list[tuple[float, float]], level: float):
    """Enclose time above the strict threshold for the sampled linear trace.

    A transition is somewhere in its two-sample bracket. Intervals with both
    endpoints above contribute to both bounds. A transition interval contributes
    only to the upper bound. Equality is outside the above-threshold interval.
    """
    lower = upper = 0.0
    brackets = []
    for (start, left), (stop, right) in zip(samples, samples[1:]):
        if left > level and right > level:
            lower += stop - start
            upper += stop - start
        elif (left > level) != (right > level):
            brackets.append((start, stop))
            upper += stop - start
    return lower, upper, brackets


def replay(log: Path, pdk: Pdk) -> list[list]:
    bundle = log.parent
    manifest = json.loads((bundle / "frozen" / "tb.json").read_text())
    fragment = bundle / "frozen" / manifest["netlist"]
    deck = log.with_suffix(".spice").read_text()
    # A fleet deck uses $PDK_ROOT and a relative fragment. A local deck has
    # the submitting host's absolute paths. Replay both from the retained inputs.
    deck, libraries = re.subn(r'^\.lib "[^"]+"', lambda _: f'.lib "{pdk.model_lib}"', deck, flags=re.M)
    deck, includes = re.subn(r'^\.include "[^"]+"$', lambda _: f'.include "{fragment}"', deck, flags=re.M)
    _, stop = ramp_timing(deck)
    if (libraries, includes, deck.count(".endc")) != (1, 1, 1):
        raise ValueError(f"{log}: expected one VDRV ramp, model library and frozen fragment")
    deck = deck.replace(".endc", "set numdgt=17\nset wr_singlescale\nwrdata rail.txt v(vdrv)\n.endc")
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "ramp.spice").write_text(deck)
        shutil.copyfile(buck.SPICEINIT_FILE, work / ".spiceinit")
        proc = subprocess.run(["ngspice", "-b", "ramp.spice"], cwd=work, capture_output=True,
                              text=True, check=True, timeout=300)
        error = first_simulator_error(proc.stdout + "\n" + proc.stderr)
        if error:
            raise ValueError(f"{log}: replay failed: {error}")
        expected = parse_measurements(log.read_text())
        if (set(expected) != set(manifest["measure"]) or not all(map(math.isfinite, expected.values()))
                or parse_measurements(proc.stdout) != expected):
            raise ValueError(f"{log}: replay differs from the recorded measurements")
        with (work / "rail.txt").open() as trace:
            samples = [tuple(map(float, line.split())) for line in trace]

    if (not samples or samples[0][0] != 0 or not math.isclose(samples[-1][0], stop)
            or not all(math.isfinite(t) and math.isfinite(v) for t, v in samples)
            or any(a[0] >= b[0] for a, b in zip(samples, samples[1:]))):
        raise ValueError(f"{log}: invalid time axis or rail samples")
    peak = max(v for _, v in samples)
    rows = []
    for level in (VDRV_TARGET_V, VGS_LIMIT_V):
        lower, upper, brackets = event_brackets(samples, level)
        rows.append([bundle.name, log.stem, level, peak - level, lower, upper,
                     len(brackets), " ".join(f"{a:.17g}:{b:.17g}" for a, b in brackets)])
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundles", type=Path, nargs="+")
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    pdk, _, _ = buck.resolve_environment(False)
    logs = []
    for bundle in args.bundles:
        points = sorted(bundle.resolve().glob("*.log"))
        if not points or (bundle / INCOMPLETE_MARKER).exists():
            parser.error(f"{bundle}: expected a completed ramp bundle")
        logs.extend(points)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(lambda log: replay(log, pdk), logs))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["record", "point", "limit_v", "sampled_peak_excess_v", "above_lower_s",
                     "above_upper_s", "transitions", "brackets_s"])
    for pair in rows:
        writer.writerows(pair)


if __name__ == "__main__":
    main()
