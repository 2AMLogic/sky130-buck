"""One row per point of a matched 1 / 0.5 / 0.25 ns VDRV ramp triple.

From sim/: python3 -m harness.vdrv_ramps <startup dirs x3> <step dirs x3>
with each triple in decreasing timestep order. Peaks and times are the sampled
values each run logged; the states are the three-step screen of
:func:`harness.vdrv.crossings`. No simulator is needed.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from . import vdrv
from .runner import parse_measurements

STEPS = ("1ns", "0p5ns", "0p25ns")
QUANTITIES = ("vdrv_peak_v", "t_above_5v0_s", "t_above_5v5_s", "vdrv_end_v")
CHECKED = ("vdrv_over_target_v", "vdrv_excess_v")


def write_csv(bundles: list[Path], stream) -> None:
    if len(bundles) != 6:
        raise ValueError("expected three start-up and then three line-step bundles")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["experiment", "point", *(f"{q}_{s}" for q in QUANTITIES for s in STEPS),
                     "over_5v0_state", "over_5v5_state", "inside_count",
                     "outside_checks", "open_checks"])
    for triple in (bundles[:3], bundles[3:]):
        name = json.loads((triple[0] / "frozen" / "tb.json").read_text())["name"]
        slug = name.removeprefix("vdrv-clamp-")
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
