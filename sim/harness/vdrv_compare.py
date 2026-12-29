"""Compare a revised DC or pulse bundle against the matched issue #25 grid.

Run from sim/: python3 -m harness.vdrv_compare vdrv-clamp/corners/<id>
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

from . import vdrv
from .report import INCOMPLETE_MARKER
from .runner import first_simulator_error, parse_measurements


BASELINES = {
    "vdrv-clamp-rail-dc": ("rail-dc", "20261228-204827-9a9fc9a"),
    "vdrv-clamp-rail-pulse-both": ("rail-pulse", "20261228-205044-576b50f"),
    "vdrv-clamp-rail-pulse-ls": ("rail-pulse-ls", "20261228-205306-7216e2b"),
}


def _conditions(deck: str) -> list[str]:
    # Compare stimulus parameters, model corner and run/measurement windows.
    # Ignore the path to the frozen DUT, which must differ between revisions.
    conditions = []
    for line in deck.splitlines():
        line = line.strip()
        if line.startswith(".lib "):
            conditions.append(line.split()[-1])
        elif line.startswith(("* temp=", ".param ", ".temp ", "tran ", "meas tran vdrv_")):
            conditions.append(line)
    return conditions


def write_csv(after: Path, stream) -> None:
    new = json.loads((after / "frozen" / "tb.json").read_text())
    slug, record = BASELINES[new["name"]]
    before = vdrv.EXPERIMENT_DIR / "corners" / record
    points = {p.corner_id for p in vdrv.grid_for(slug)}
    old_manifest = json.loads((before / "frozen" / "tb.json").read_text())
    manifests = (old_manifest, new)
    stimuli = []
    for bundle, manifest in zip((before, after), manifests):
        if (bundle / INCOMPLETE_MARKER).exists() or {p.stem for p in bundle.glob("*.log")} != points:
            raise ValueError(f"{bundle}: incomplete {slug} grid")
        fragment = (bundle / "frozen" / manifest["netlist"]).read_text()
        _, sep, stimulus = fragment.partition("* ---- testbench stimulus")
        if not sep:
            raise ValueError(f"{bundle}: missing frozen stimulus")
        stimuli.append(stimulus)
    if stimuli[0] != stimuli[1] or any(old_manifest.get(k) != new.get(k)
                                       for k in ("name", "params", "point_params")):
        raise ValueError("unmatched stimulus or charge targets")

    dc = slug == "rail-dc"
    quantities = ("vdrv_dc_v", "iq_ua") if dc else ("vdrv_min_v", "vdrv_loaded_peak_v", "ripple_v")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["before_record", "after_record", "point",
                     *(f"{version}_{q}" for q in quantities for version in ("before", "after", "delta")),
                     *(("after_iq_above_budget_ua",) if dc else ("after_peak_gt_5v", "after_peak_gt_5v5"))])
    for point in sorted(points):
        decks = [_conditions((d / f"{point}.spice").read_text()) for d in (before, after)]
        if decks[0] != decks[1]:
            raise ValueError(f"{point}: unmatched bench parameters or observation windows")
        values = []
        for bundle, manifest in zip((before, after), manifests):
            log = (bundle / f"{point}.log").read_text()
            m = parse_measurements(log)
            if (first_simulator_error(log) or set(m) != set(manifest["measure"])
                    or not all(map(math.isfinite, m.values()))):
                raise ValueError(f"{bundle.name}/{point}: invalid measurements")
            if dc:
                m["iq_ua"] = m["iq_a"] * 1e6
            else:
                if any(v > vdrv.CHARGE_TOLERANCE_PC for k, v in m.items() if k.endswith("_error_pc")):
                    raise ValueError(f"{bundle.name}/{point}: unmatched delivered charge")
                m["ripple_v"] = m["vdrv_max_v"] - m["vdrv_min_v"]
            values.append(m)
        old, revised = values
        row = [before.name, after.name, point]
        for q in quantities:
            row.extend((old[q], revised[q], revised[q] - old[q]))
        if dc:
            row.append(revised["iq_ua"] - 1e6 * (vdrv.IQ_BOUND_A - vdrv.IQ_ALLOCATED_A))
        else:
            row.extend((revised["vdrv_loaded_peak_v"] > vdrv.VDRV_TARGET_V, revised["vdrv_excess_v"] > 0))
        writer.writerow(row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    write_csv(parser.parse_args().bundle, sys.stdout)
