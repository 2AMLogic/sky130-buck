"""One row per point of a matched 1 / 0.5 / 0.25 ns VDRV ramp triple.

From sim/: python3 -m harness.vdrv_ramps <startup dirs x3> <step dirs x3>
with each triple in decreasing timestep order. Peaks and times are the sampled
values each run logged; the states are the three-step screen of
:func:`harness.vdrv.crossings`. No simulator is needed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

from . import vdrv
from .runner import parse_measurements

STEPS = ("1ns", "0p5ns", "0p25ns")
STEPS_S = (1e-9, 0.5e-9, 0.25e-9)
EXPERIMENTS = ("vin-startup", "vin-step")
QUANTITIES = ("vdrv_peak_v", "t_above_5v0_s", "t_above_5v5_s", "vdrv_end_v")
CHECKED = ("vdrv_over_target_v", "vdrv_excess_v")


def _check_inputs(bundles: list[Path]) -> None:
    """Each position must hold its own experiment and timestep, and all six
    one DUT: the CSV's rows and column names claim exactly that."""
    digests = set()
    for index, bundle in enumerate(bundles):
        manifest = json.loads((bundle / "frozen" / "tb.json").read_text())
        slug, step = EXPERIMENTS[index // 3], STEPS_S[index % 3]
        if manifest["name"] != f"vdrv-clamp-{slug}":
            raise ValueError(f"{bundle}: expected {slug}, got {manifest['name']}")
        fragment = (bundle / "frozen" / manifest["netlist"]).read_bytes()
        block, separator, _ = fragment.partition(b"* ---- testbench stimulus")
        if not separator or hashlib.sha256(block).hexdigest() != manifest["dut_sha256"]:
            raise ValueError(f"{bundle}: frozen fragment does not match its DUT hash")
        digests.add(manifest["dut_sha256"])
        for point in vdrv.grid_for(slug):
            deck = bundle / f"{point.corner_id}.spice"
            if vdrv.ramp_timing(deck.read_text())[0] != step:
                raise ValueError(f"{deck}: expected a {step * 1e9:g} ns ramp")
    if len(digests) != 1:
        raise ValueError("start-up and line-step bundles simulate different DUTs")


def write_csv(bundles: list[Path], stream) -> None:
    if len(bundles) != 6:
        raise ValueError("expected three start-up and then three line-step bundles")
    _check_inputs(bundles)
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["experiment", "point", *(f"{q}_{s}" for q in QUANTITIES for s in STEPS),
                     "over_5v0_state", "over_5v5_state", "inside_count",
                     "outside_checks", "open_checks"])
    for slug, triple in zip(EXPERIMENTS, (bundles[:3], bundles[3:])):
        states = vdrv.crossings(*triple)
        for point in sorted(p.corner_id for p in vdrv.grid_for(slug)):
            runs = [parse_measurements((b / f"{point}.log").read_text()) for b in triple]
            found = {check: state for check, groups in states.items()
                     for state, points in groups.items() if point in points}
            writer.writerow([
                slug, point, *(run[q] for q in QUANTITIES for run in runs),
                *(found[check] for check in CHECKED),
                sum(state == "inside" for state in found.values()),
                *(" ".join(sorted(c for c, s in found.items() if s == state))
                  for state in ("outside", "open")),
            ])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundles", type=Path, nargs=6)
    write_csv(parser.parse_args().bundles, sys.stdout)
