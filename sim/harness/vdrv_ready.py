"""One row per point of the matched 20 ns / 10 ns VDRV readiness pair (issue #56).

From sim/: python3 -m harness.vdrv_ready <20 ns bundle> <10 ns bundle>

Each row gives the logged threshold and ready times (seconds from transient
zero), the change between the two runs, the later of the two counted from the
start of the VIN ramp, and what that leaves of each tier's ``SS`` maximum as
read from spec/target-spec.md. The ready time is the crossing the rail holds
from to the end of the run. A point that does not cross and hold in both
runs reads ``no`` and has no times. No simulator is needed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

from . import vdrv

SPEC_PATH = vdrv.REPO_DIR / "spec" / "target-spec.md"
BENCH = "vdrv-clamp-vin-ready"
STEPS = ("20ns", "10ns")
STEPS_S = (vdrv.READY_STEP_S, vdrv.READY_STEP_S / 2)
#: The rail counts as ready within this much of VIN, or at the ceiling if lower.
READY_BELOW_VIN_V = 0.10
READY_CEILING_V = 4.80
TIERS = {"P-T": "target", "P-S": "stretch"}
_PER_SECOND = {"µs": 1e6, "ms": 1e3}  # divide: 100 / 1e6 is exactly 100 µs
_DECIMALS = 13  # derived times to 0.1 ps: drops binary noise, keeps every logged digit
HEADER = ["point", "vin_v", "ready_v", "crossed_and_held",
          *(f"t_ready_s_{step}" for step in STEPS), "change_s", "after_ramp_start_s",
          *(f"left_of_{tier}_ss_max_s" for tier in TIERS.values()),
          *(f"vdrv_final_v_{step}" for step in STEPS)]


def ready_threshold_v(vin_v: float) -> float:
    """The rail voltage the readiness bench times, and the gate the power
    stage is tested against (design/README.md)."""
    return round(min(vin_v - READY_BELOW_VIN_V, READY_CEILING_V), 9)


def ss_windows(spec: str | None = None) -> dict[str, tuple[float, float, float]]:
    """(min, typ, max) of each tier's ``SS`` row, in seconds, from the spec."""
    text = SPEC_PATH.read_text(encoding="utf-8") if spec is None else spec
    found: dict[str, tuple[float, float, float]] = {}
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells[0] != "`SS`" or len(cells) < 7:
            continue
        tier = TIERS.get(cells[-2])
        if tier is None or tier in found:
            raise ValueError(f"unexpected SS row: {line[:60]}")
        times = []
        for cell in cells[2:5]:
            match = re.fullmatch(r"(\d+(?:\.\d+)?) (µs|ms)", cell)
            if match is None:
                raise ValueError(f"SS {tier}: cannot read {cell!r} as a time")
            times.append(float(match[1]) / _PER_SECOND[match[2]])
        if not times[0] < times[1] < times[2]:
            raise ValueError(f"SS {tier}: expected min < typ < max")
        found[tier] = (times[0], times[1], times[2])
    if found.keys() != set(TIERS.values()):
        raise ValueError("expected one SS row in each tier")
    return found


def _check_inputs(bundles: list[Path]) -> None:
    """Both bundles must be this bench on one DUT, at 20 ns and then 10 ns,
    observed to the bench's stop time: the column names claim exactly that."""
    digests = set()
    for bundle, step in zip(bundles, STEPS_S):
        manifest = json.loads((bundle / "frozen" / "tb.json").read_text())
        if manifest["name"] != BENCH:
            raise ValueError(f"{bundle}: expected {BENCH}, got {manifest['name']}")
        fragment = (bundle / "frozen" / manifest["netlist"]).read_bytes()
        block, separator, _ = fragment.partition(b"* ---- testbench stimulus")
        if not separator or hashlib.sha256(block).hexdigest() != manifest["dut_sha256"]:
            raise ValueError(f"{bundle}: frozen fragment does not match its DUT hash")
        digests.add(manifest["dut_sha256"])
        for point in vdrv.grid_for("vin-ready"):
            deck = bundle / f"{point.corner_id}.spice"
            if vdrv.ramp_timing(deck.read_text()) != (step, vdrv.READY_STOP_S):
                raise ValueError(f"{deck}: expected a {step * 1e9:g} ns run to "
                                 f"{vdrv.READY_STOP_S * 1e6:g} us")
    if len(digests) != 1:
        raise ValueError("the two bundles simulate different DUTs")


def held(run: dict[str, float]) -> bool:
    """The rail ends above its threshold, and ``t_ready_s`` is the rising
    crossing it held from (the last one, if it dipped and crossed again)."""
    return run["t_ready_s"] > 0 and run["vdrv_final_v"] > run["ready_v"]


def point_row(point, runs: list[dict[str, float]], windows: dict[str, tuple[float, float, float]]) -> list:
    """One CSV row. Times stay blank unless both runs crossed and held."""
    threshold = ready_threshold_v(point.vdd)
    if any(abs(run["ready_v"] - threshold) > 1e-9 for run in runs):
        raise ValueError(f"{point.corner_id}: logged threshold is not {threshold:g} V")
    row = [point.corner_id, point.vdd, threshold]
    if not all(held(run) for run in runs):
        return [*row, "no", *[""] * (len(runs) + 2 + len(TIERS)), *(run["vdrv_final_v"] for run in runs)]
    times = [run["t_ready_s"] for run in runs]
    from_ramp = round(max(times) - vdrv.STARTUP_DELAY_S, _DECIMALS)
    return [
        *row, "yes", *times, round(times[-1] - times[0], _DECIMALS), from_ramp,
        *(round(windows[tier][2] - from_ramp, _DECIMALS) for tier in TIERS.values()),
        *(run["vdrv_final_v"] for run in runs),
    ]


def read_rows(bundles: list[Path]) -> list[list]:
    if len(bundles) != 2:
        raise ValueError("expected the 20 ns bundle and then the 10 ns bundle")
    _check_inputs(bundles)
    # Refuses unmatched inputs, a step ratio other than two, unequal stop
    # times, and any missing, failed or incomplete point.
    by_point, _ = vdrv.read_ramp_results(bundles)
    grid = vdrv.grid_for("vin-ready")
    if by_point.keys() != {p.corner_id for p in grid}:
        raise ValueError(f"{bundles[0]}: incomplete vin-ready grid")
    windows = ss_windows()
    return [point_row(point, by_point[point.corner_id], windows) for point in grid]


def write_csv(bundles: list[Path], stream) -> None:
    csv.writer(stream, lineterminator="\n").writerows([HEADER, *read_rows(bundles)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundles", type=Path, nargs=2)
    write_csv(parser.parse_args().bundles, sys.stdout)
