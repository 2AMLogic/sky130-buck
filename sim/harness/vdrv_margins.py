"""Report sampled VDRV loop crossings from a completed loop-ac bundle.

From sim/: python3 -m harness.vdrv_margins vdrv-clamp/corners/<record-id>
"""

from __future__ import annotations

import cmath
import csv
import json
import math
import sys
from pathlib import Path

from . import vdrv
from .report import INCOMPLETE_MARKER
from .runner import first_simulator_error, parse_measurements


def response(log: str, load: str) -> list[tuple[float, complex]]:
    """Read a whole sweep; a truncated printout cannot establish absence."""
    start, stop = f"BEGIN_LOOP {load}\n", f"END_LOOP {load}\n"
    if log.count(start) != 1 or log.count(stop) != 1:
        raise ValueError(f"missing or duplicated {load} sweep")
    table = log.split(start)[1].split(stop)[0]
    samples = []
    for line in table.splitlines():
        fields = line.split()
        if fields and fields[0].isdigit():
            i, f, re, im = fields
            hz, gain = float(f), complex(float(re), float(im))
            if int(i) != len(samples) or not cmath.isfinite(gain):
                raise ValueError(f"invalid {load} sample {i}")
            if not math.isclose(hz, 10 ** (int(i) / 100), rel_tol=1e-9):
                raise ValueError(f"unexpected {load} frequency {f}")
            samples.append((hz, gain))
    if len(samples) != 901:
        raise ValueError(f"expected 901 {load} samples, got {len(samples)}")
    return samples


def _fraction(left: float, right: float, last: bool) -> float | None:
    """Fraction through a half-open interval where the signed value crosses zero."""
    if left == 0:
        return 0.0
    if left * right < 0 or (right == 0 and last):
        return -left / (right - left)
    return None


def crossings(samples: list[tuple[float, complex]]):
    """Interpolate gain (dB) and unwrapped phase versus log frequency.

    Each bracket includes its left sample; the last includes its right sample
    as well. A contact exactly on a sample is therefore reported once.
    """
    contacts = {"unity": [], "negative-real": []}
    for idx, ((fa, a), (fb, b)) in enumerate(zip(samples, samples[1:])):
        last = idx + 2 == len(samples)
        if a == 0 or b == 0:
            # An exact transfer null has no phase or dB value. Along the
            # radial segment to the other sample use linear magnitude.
            t = _fraction(abs(a) - 1, abs(b) - 1, last)
            if t is not None:
                pm = math.degrees(cmath.phase(-(a or b)))
                contacts["unity"].append((fa * (fb / fa)**t, 180 if pm == -180 else pm, fa, fb))
            continue
        da, db = 20 * math.log10(abs(a)), 20 * math.log10(abs(b))
        pa = math.degrees(cmath.phase(a))
        pb = pa + math.remainder(math.degrees(cmath.phase(b)) - pa, 360)
        t = _fraction(da, db, last)
        if t is not None:
            phase = pa + t * (pb - pa)
            pm = (phase + 360) % 360 - 180
            contacts["unity"].append((fa * (fb / fa)**t, 180 if pm == -180 else pm, fa, fb))
        for target in (-180, 180):
            t = _fraction(pa - target, pb - target, last)
            if t is not None:
                gm = -(da + t * (db - da))
                contacts["negative-real"].append((fa * (fb / fa)**t, gm, fa, fb))
    return contacts


def grade_at_crossings(results) -> None:
    """Make the loop screens of ``results`` see the interpolated crossings.

    The deck's scalar ``pm_deg`` / ``g180_db`` read solver samples, so a
    crossing between two samples can pass a screen it misses. Each scalar is
    replaced, before any check is applied, by the worse of the sampled value
    and the value at every crossing in the point's log. The log itself keeps
    the sampled scalars.
    """
    for result in results:
        if result.status != "ok":
            continue
        log = result.log_path.read_text()
        for tag in vdrv.AC_LOADS_A:
            contacts = crossings(response(log, tag))
            values = result.measurements
            values[f"{tag}_pm_deg"] = min(
                [values[f"{tag}_pm_deg"], *(c[1] for c in contacts["unity"])])
            values[f"{tag}_g180_db"] = max(
                [values[f"{tag}_g180_db"], *(-c[1] for c in contacts["negative-real"])])


def write_csv(bundle: Path, stream) -> None:
    manifest = json.loads((bundle / "frozen" / "tb.json").read_text())
    if manifest["name"] not in {"vdrv-clamp-loop-ac", "vdrv-clamp-loop-ac-baseline"} or (bundle / INCOMPLETE_MARKER).exists():
        raise ValueError(f"{bundle}: expected a completed loop-ac bundle")
    expected = {p.corner_id for p in vdrv.grid_for("loop-ac")}
    logs = sorted(bundle.glob("*.log"))
    if {log.stem for log in logs} != expected:
        raise ValueError(f"{bundle}: incomplete loop-ac grid")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(("record", "point", "load", "current_a", "rail_v", "ea_out_v", "crossing",
                     "frequency_hz", "phase_margin_deg", "gain_margin_db", "lower_hz", "upper_hz", "status"))
    for path in logs:
        log = path.read_text()
        bias = parse_measurements(log)
        if (first_simulator_error(log) or set(bias) != set(manifest["measure"])
                or not all(map(math.isfinite, bias.values()))):
            raise ValueError(f"{path}: invalid or incomplete loop measurements")
        for tag, amps in vdrv.AC_LOADS_A.items():
            samples = response(log, tag)
            for kind, contacts in crossings(samples).items():
                prefix = [bundle.name, path.stem, tag, amps, bias[f"{tag}_rail_v"],
                          bias[f"{tag}_ea_v"], kind]
                if not contacts:
                    reason = "no observed crossing"
                    if kind == "unity" and max(abs(z) for _, z in samples) < 1:
                        reason = "gain below unity throughout sweep"
                    writer.writerow(prefix + ["", "", "", 1.0, 1e9, reason])
                for hz, margin, low, high in contacts:
                    writer.writerow(prefix + [hz, margin if kind == "unity" else "",
                                              margin if kind == "negative-real" else "",
                                              low, high, "non-positive" if margin <= 0 else "positive"])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    write_csv(parser.parse_args().bundle, sys.stdout)
