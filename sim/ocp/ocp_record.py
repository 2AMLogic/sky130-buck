"""Write the append-only OCP characterization record (issue #44): the Markdown
record, ``results.json`` and the evidence bundle. Called by run_ocp.py."""

from __future__ import annotations

import datetime as _dt
import gzip
import hashlib
import json
import math
import subprocess
from pathlib import Path

from harness import powerstage
from harness.report import finalize_bundle

import run_ocp as r


PROBE_NAMES = {"xhs_channel": "XHS channel", "pmos_source": "PMOS source", None: "--"}
STRESS_CASES = {"st": "static ramp", **{k: f"{v / 1e6:g} A/µs ramp" for k, v in r.RAMPS.items()},
                "nrm": "rated-load edges", **{k: f"{v:g} A pulse" for k, v in r.ABOVE.items()}}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _klt_version() -> str:
    """Reprocessing a bundle only needs klt for local version provenance."""
    try:
        version = subprocess.check_output(["klt", "--version"], text=True, timeout=60)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return "unknown"
    return version.strip() or "unknown"


def _f(x, scale=1.0, nd=3) -> str:
    return "--" if x is None else f"{x * scale:.{nd}f}"


def _rng(values, scale=1.0, nd=3) -> str:
    v = [x for x in values if x is not None]
    return "--" if not v else f"{min(v) * scale:.{nd}f} to {max(v) * scale:.{nd}f}"


def aggregate_excursions(points: list[dict]) -> list[dict]:
    """Worst observed extrema and durations per source job and stress screen."""
    worst: dict[tuple, dict] = {}
    for p in points:
        for e in p["excursions"]:
            key = (e["run"], e["inst"].split("_", 1)[1], e["device"], e["pair"], e["source_job"])
            w = worst.setdefault(key, {"run": key[0], "inst": key[1], "device": key[2], "pair": key[3],
                                       "source_job": key[4], "min_v": None, "max_v": None, "max_time_outside_s": 0.0,
                                       "max_time_past_marginal_s": None, "past_limit_v": 0.0, "points": set()})
            for field, extreme in (("min_v", min), ("max_v", max)):
                value = e[field]
                if value is not None:
                    w[field] = value if w[field] is None else extreme(w[field], value)
            # one unknown duration makes the longest one unknown
            if e["time_outside_s"] is None or w["max_time_outside_s"] is None:
                w["max_time_outside_s"] = None
            else:
                w["max_time_outside_s"] = max(w["max_time_outside_s"], e["time_outside_s"])
            if e.get("time_past_marginal_s") is not None:
                w["max_time_past_marginal_s"] = max(w["max_time_past_marginal_s"] or 0.0, e["time_past_marginal_s"])
            w["past_limit_v"] = max(w["past_limit_v"], e["past_limit_v"])
            w["points"].add(r.point_id(p["corner"], p["temp"], p["vin"]))
    out = []
    for w in worst.values():
        w["points"] = len(w["points"])
        out.append(w)
    return sorted(out, key=lambda w: (w["device"], w["pair"], w["inst"], w["run"], w["source_job"]))


def finite(x):
    """Copy of ``x`` with non-finite numbers as ``None`` (JSON ``null``)."""
    if isinstance(x, dict):
        return {k: finite(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [finite(v) for v in x]
    return None if isinstance(x, float) and not math.isfinite(x) else x


def log_name(unit: str, index: int = 0) -> str:
    """Keep the primary log at the original path and each additional run in its own file."""
    prefix, pid = unit.split("-", 1)
    kind = {"pt": "point", "mc": "mismatch", "plant": "planted"}[prefix]
    suffix = f".{index}" if index else ""
    return f"{kind}-{pid}{suffix}.log.gz"


def fleet_id(report: dict) -> str:
    job_id = report.get("environment", {}).get("remote", {}).get("job_id")
    if not job_id:
        raise ValueError("missing fleet job ID")
    return job_id


def check_sources(reports: dict, logs: dict, pins: dict, files: dict) -> dict:
    """Resolve each source to a unit report. A measured unit must identify its
    executed deck, circuit includes, simulator and worker PDK, even if interrupted.
    Return the verified deck digests by job and unit."""
    hashes = {name: _sha(text) for name, text in files.items()}
    reported = {}
    measured = {name: [] for name in reports}
    verified_decks = {}
    job_ids = set()
    for name, report in reports.items():
        job_id = fleet_id(report)
        if job_id in job_ids:
            raise ValueError(f"duplicate report for fleet job {job_id}")
        job_ids.add(job_id)
        for row in report["units"]:
            key = (name, row["id"])
            if key in reported:
                raise ValueError(f"{name}: duplicate unit {row['id']}")
            reported[key] = row

    for unit, sources in logs.items():
        for source in sources:
            name = source["job"]
            row = reported.get((name, unit))
            if row is None:
                raise ValueError(f"{name}: missing report for unit {unit}")
            if source["status"] != row["status"]:
                raise ValueError(f"{name}: status disagrees with report for {unit}")
            if row.get("stdout_sha256") or row.get("stderr_sha256"):
                r.check_stream_digests(row, {"stdout": source["log"].encode(errors="surrogateescape"),
                                             "stderr": source.get("stderr", "").encode(errors="surrogateescape")})
            if source["status"] == "pass" and not r.complete_stdout(source["log"]):
                raise ValueError(f"{name}/{unit}: incomplete passing unit stdout (missing ngspice closing banner)")
            measurements = r.values(source["log"])
            measurements.pop("xhs_channel_probe", None)
            digest = row.get("deck_sha256")
            deck = source.get("deck")
            if measurements or "deck_sha256" in source or (digest and deck is not None):
                if deck is None or hashlib.sha256(deck).hexdigest() != digest:
                    raise ValueError(f"{name}/{unit}: cannot verify executed deck against fleet report; "
                                     "supply the original request decks")
                verified_decks[name, unit] = digest
            if not measurements:
                if source["status"] == "pass":
                    raise ValueError(f"{name}/{unit}: no complete measurements in passing unit stdout")
                continue
            bridge = "half_bridge_mm.spice" if unit.startswith("mc-") else "half_bridge.spice"
            ocp = "ocp_planted.spice" if unit.startswith("plant-") else "ocp.spice"
            expected = {bridge: hashes[bridge], ocp: hashes[ocp]}
            if row.get("include_sha256") != expected:
                raise ValueError(f"{name}/{unit}: reported circuit includes {row.get('include_sha256')} "
                                 f"disagree with frozen netlists {expected}")
            measured[name].append(row)

    for name, units in measured.items():
        if not units:
            continue
        drifts = powerstage.batch_environment({**reports[name], "units": units}, pins)[2]
        bad = [f"{d.tool}: {d.found} (pinned {d.pinned})" for d in drifts if d.tool != "python"]
        if bad:
            raise SystemExit(f"fleet job {name!r} is off the toolchain pins, not publishing: {'; '.join(bad)}")
    return verified_decks


def expected_extrema(files: dict) -> dict[str, set[str]]:
    """Enumerate both voltage extrema for each drawn MOS pair and SW in each case."""
    # The blanking capacitor is observed by the existing, signed M_BKN VDS probe.
    # Check the connection in the frozen fixture before attributing those values.
    parts = {t[0]: t for line in files["ocp.spice"].splitlines() if (t := line.lower().split())}
    bkn = parts["xm_bkn"]
    if parts["xc_blank"][1:3] != [bkn[1], bkn[3]]:
        raise ValueError("blanking capacitor terminals differ from the M_BKN VDS probe")
    expected = {case: {f"s__{case}__swmin", f"s__{case}__swmax"} for case in STRESS_CASES}
    for inst, name in (("xo", "ocp.spice"), ("xhb", "half_bridge.spice")):
        for device in r.parse_subckt(files[name])[1]:
            for case, keys in expected.items():
                prefix = f"s__{inst}_{case}__{device['name'].lower()}"
                keys.update(f"{prefix}__{pair}__{end}"
                            for pair in r.WINDOWS[device["flavor"]] for end in ("min", "max"))
    return expected


def point_result(p, sources: list[dict], flavors: dict, expected: dict) -> dict:
    """Analyze whole runs independently. The primary run supplies the static table."""
    runs = []
    excursions = []
    screens = []
    for source in sources:
        vals = r.values(source["log"])
        for case, keys in expected.items():
            seen = keys.intersection(vals)
            cap = f"s__xo_{case}__xm_bkn__vds__"
            screen = {"source_job": source["job"], "case": case,
                      "observed_extrema": len(seen), "expected_extrema": len(keys),
                      "blank_cap_min_v": vals.get(cap + "min"), "blank_cap_max_v": vals.get(cap + "max")}
            if seen and seen != keys:
                screen["missing_extrema"] = sorted(keys - seen)
            screens.append(screen)
        if runs and not vals:
            continue
        run = r.analyze_point(*p, vals)
        run["static"]["source_job"] = source["job"]
        if source["status"] != "pass" and run["static"]["i_trip_a"] is None:
            run["static"]["unexcited"] = f"unit {source['status']}, no result"
        if run["dynamic"]:
            run["dynamic"]["source_job"] = source["job"]
        excursions.extend({**e, "source_job": source["job"]} for e in r.excursions(vals, p[2], flavors))
        runs.append(run)

    result = runs[0]
    result["unit_status"] = sources[0]["status"]
    result["excursions"] = excursions
    result["stress_screens"] = screens
    dynamics = [run["dynamic"] for run in runs if run["dynamic"]]
    result["dynamic"] = dynamics[0] if dynamics else {}
    if len(runs) > 1:
        result["additional_static"] = [run["static"] for run in runs[1:]]
    if len(dynamics) > 1:
        result["additional_dynamic"] = dynamics[1:]
    return result


def extrema_rows(grid, logs: dict) -> list[tuple]:
    """Every measured signed extremum, in window or not: one row per point,
    source job, stress case and terminal pair (or SW node)."""
    rows = {}
    for p in grid:
        for source in logs["pt-" + r.point_id(*p)]:
            for key, value in r.values(source["log"]).items():
                if not key.startswith("s__"):
                    continue
                part = key.split("__")
                if len(part) == 3:  # s__<case>__swmin / swmax
                    case, inst, device, pair, end = part[1], "sw", "SW node", "sw", part[2][2:]
                else:
                    (inst, case), device, pair, end = part[1].split("_", 1), part[2], part[3], part[4]
                row = (*p, source["job"], case, inst, device, pair)
                rows.setdefault(row, {})[end] = value
    return [(*row, ends.get("min"), ends.get("max")) for row, ends in rows.items()]


def write_extrema(path: Path, rows: list[tuple]) -> None:
    lines = ["corner,temp_c,vin_v,source_job,case,instance,device,pair,min_v,max_v"]
    lines += [",".join("" if x is None else str(x) for x in row) for row in rows]
    path.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode(), mtime=0))


def sw_summary(rows: list[tuple]) -> list[str]:
    out = [f"SW extrema over the measured points (window {r.SW_WINDOW[0]:g} to {r.SW_WINDOW[1]:g} V). Every "
           "point's signed minimum and maximum for each terminal pair and SW, in window or not, is in "
           "`extrema.csv.gz` in the bundle.", "",
           "| stress case | SW minimum V (range over points) | SW maximum V (range over points) |", "|---|---|---|"]
    for case, label in STRESS_CASES.items():
        sw = [row for row in rows if row[4] == case and row[5] == "sw"]
        out.append(f"| {label} | {_rng([row[8] for row in sw])} | {_rng([row[9] for row in sw])} |")
    return out


def write(record_id, bundle, git, pins, grid, cells, logs, reports, files,
          commands=None, supersedes=None) -> None:
    verified_decks = check_sources(reports, logs, pins, files)
    flavors = r.device_flavors(files["ocp.spice"], files["half_bridge.spice"])
    expected = expected_extrema(files)
    points = [point_result(p, logs["pt-" + r.point_id(*p)], flavors, expected) for p in grid]

    mc = []
    for p in cells:
        log = logs["mc-" + r.point_id(*p)][0]
        draws = r.analyze_mc(log["log"])
        entry = {"corner": p[0], "temp": p[1], "vin": p[2], "unit_status": log["status"],
                 "source_job": log["job"], "requested": log["requested"], "draws": draws}
        entry.update(r.mc_stats(draws, p[2]))
        mc.append(entry)

    prediction = json.loads((bundle / "planted-prediction.json").read_bytes())
    nominal_job = None
    if "predicted_a" in prediction:
        names = [name for name, report in reports.items() if fleet_id(report) == prediction["nominal_job_id"]]
        if len(names) != 1:
            raise ValueError("cannot identify the nominal job used for the planted prediction")
        nominal_job = names[0]
    planted = []
    by_point = dict(zip(grid, points))
    for p in r.PLANT_POINTS:
        pid = r.point_id(*p)
        got = r.values(logs["plant-" + pid][0]["log"]).get("i_trip")
        nominal = by_point[p]["static"]
        if nominal_job:
            # A later supplement can replace the primary static run. Recover
            # the calibration that was available ahead of the planted job.
            sources = [s for s in logs["pt-" + pid] if s["job"] == nominal_job]
            if len(sources) != 1:
                raise ValueError(f"{pid}: missing or ambiguous nominal calibration")
            nominal = r.analyze_point(*p, r.values(sources[0]["log"]))["static"]
        nom, pred = nominal["i_trip_a"], r.planted_prediction(nominal)
        if nominal_job and (nom, pred) != (prediction["nominal_a"][pid], prediction["predicted_a"][pid]):
            raise ValueError(f"{pid}: pre-run planted prediction disagrees with the nominal calibration")
        known = got is not None and pred is not None and nom is not None
        planted.append({"point": pid, "nominal_a": nom, "predicted_a": pred, "planted_a": got,
                        "error_frac": got / pred - 1 if known else None,
                        "within_3pct": abs(got / pred - 1) <= 0.03 and got < nom if known else None})

    envs = {}
    for name, rep in reports.items():
        provenance, ngspice, drifts = powerstage.batch_environment(rep, pins)
        remote = (rep.get("environment") or {}).get("remote") or {}
        envs[name] = {"pdk": provenance, "ngspice": ngspice, "job_id": remote.get("job_id"),
                      "instance_type": remote.get("instance_type"), "state": remote.get("state"),
                      "units": len(rep.get("units", [])),
                      "units_passed": sum(u["status"] == "pass" for u in rep.get("units", [])),
                      "drift": [f"{d.tool}: {d.found} (pinned {d.pinned})" for d in drifts]}
        (bundle / f"klt-sim-report-{name}.json.gz").write_bytes(
            gzip.compress(json.dumps(rep, indent=1).encode(), mtime=0))

    logs_dir = bundle / "logs"
    logs_dir.mkdir()
    decks_dir = bundle / "decks"
    decks_dir.mkdir()
    log_sources = {}
    for unit, runs in logs.items():
        sources = []
        for index, source in enumerate(runs):
            path = logs_dir / log_name(unit, index)
            descriptor = {k: source[k] for k in ("job", "status", "requested") if k in source}
            digest = verified_decks.get((source["job"], unit))
            if digest:
                descriptor["deck_sha256"] = digest
                deck_path = decks_dir / f"{digest}.spice.gz"
                if not deck_path.exists():
                    deck_path.write_bytes(gzip.compress(source["deck"], mtime=0))
            payload = source["log"].encode(errors="surrogateescape")
            if "stderr" in source:
                descriptor["stdout_bytes"] = len(payload)
                payload += source["stderr"].encode(errors="surrogateescape")
            descriptor["log_sha256"] = hashlib.sha256(payload).hexdigest()
            path.write_bytes(gzip.compress(payload, mtime=0))
            sources.append(descriptor)
        log_sources[unit] = sources[0]
        if sources[1:]:
            log_sources[unit]["also_from"] = sources[1:]
    frozen = bundle / "frozen"
    frozen.mkdir()
    for name, text in files.items():
        (frozen / name).write_text(text)
    processing = bundle / "processing"
    processing.mkdir()
    scripts = [Path(r.__file__), Path(__file__)]
    if commands:  # workspace merge or archive replay
        scripts.append(Path(__file__).with_name("merge.py"))
    for script in scripts:
        (processing / script.name).write_bytes(script.read_bytes())

    rows = extrema_rows(grid, logs)
    write_extrema(bundle / "extrema.csv.gz", rows)

    exc = aggregate_excursions(points)
    data = {"record_id": record_id, "written_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(),
            "git": git, "klt": _klt_version(), "environments": envs,
            "netlist_sha256": {n: _sha(t) for n, t in files.items()},
            "assumptions": {"iref_a": r.IREF_A, "ibias_a": r.IBIAS_A, "iref_tol_frac": r.IREF_TOL},
            "log_sources": log_sources,
            "points": points, "mismatch": mc, "planted": planted, "excursions": exc,
            "commands": commands or ["python3 sim/ocp/run_ocp.py"], "supersedes": supersedes}
    data = finite(data)
    (bundle / "results.json").write_text(json.dumps(data, indent=1, allow_nan=False) + "\n")

    records = r.EXPERIMENT / "records"
    records.mkdir(exist_ok=True)
    summary = render(data, flavors, sw_summary(rows))
    pointer = records / f".{record_id}.latest"
    pointer.write_text(record_id + "\n")
    finalize_bundle(bundle)
    (records / f"{record_id}.md").write_text(summary)
    pointer.replace(records / "LATEST")


def stress_summary(points: list[dict]) -> list[str]:
    out = ["Coverage counts PVT points. A complete case has both extrema for every MOS pair and SW "
           "in one run. Partial and missing cases leave the unmeasured extrema unknown.", "",
           "| stress case | complete | partial | missing |", "|---|---|---|---|"]
    observations = [(p, s) for p in points for s in p["stress_screens"]]
    for case, label in STRESS_CASES.items():
        complete = partial = 0
        for p in points:
            screens = [s for s in p["stress_screens"] if s["case"] == case]
            if any(s["observed_extrema"] == s["expected_extrema"] for s in screens):
                complete += 1
            elif any(s["observed_extrema"] for s in screens):
                partial += 1
        out.append(f"| {label} | {complete} | {partial} | {len(points) - complete - partial} |")

    lows = [s["blank_cap_min_v"] for _, s in observations if s["blank_cap_min_v"] is not None]
    highs = [(p, s) for p, s in observations if s["blank_cap_max_v"] is not None]
    cap = ("The blanking MIM capacitor (BKB to VGND) shares the M_BKN VDS probe. "
           "Its voltage is outside the scope of §0.6. ")
    cap += (f"Observed minimum {_f(min(lows), nd=6)} V. " if lows else "Minimum unknown. ")
    if highs:
        p, s = max(highs, key=lambda obs: obs[1]["blank_cap_max_v"])
        cap += (f"Observed maximum {s['blank_cap_max_v']:.6f} V at {p['corner'].upper()}, {p['temp']:g} °C, "
                f"VIN {p['vin']:g} V on the {STRESS_CASES[s['case']]} (job `{s['source_job']}`).")
        p, s = max(highs, key=lambda obs: obs[1]["blank_cap_max_v"] - obs[0]["vin"])
        excess = s["blank_cap_max_v"] - p["vin"]
        if excess > r.ROUNDOFF_V:
            cap += (f" Largest measured overshoot above the local VIN was {excess * 1e3:.3f} mV "
                    f"at {p['corner'].upper()}, {p['temp']:g} °C, VIN {p['vin']:g} V "
                    f"on the {STRESS_CASES[s['case']]} (job `{s['source_job']}`).")
    else:
        cap += "Maximum unknown."
    return [*out, "", cap]


def render(d: dict, flavors: dict, sw: list[str]) -> str:
    rid, pts = d["record_id"], d["points"]
    st = [p["static"] for p in pts]
    trips = [s["i_trip_a"] for s in st]
    lo, hi = r.WINDOW_A
    unexcited = [p for p in pts if p["static"]["i_trip_a"] is None]
    below = [p for p in pts if (p["static"]["i_trip_a"] or lo) < lo]
    above = [p for p in pts if (p["static"]["i_trip_a"] or hi) > hi]
    inside = len(pts) - len(unexcited) - len(below) - len(above)
    done = sum(p["unit_status"] == "pass" for p in pts)
    with_dyn = sum(bool(p["dynamic"]) for p in pts)
    out = [
        f"# {rid}", "",
        "**Status**: characterized (no spec row is claimed or graded)",
        "**Experiment**: ocp (high-side current-limit sense and comparator, issue #44)",
        f"**Written (UTC)**: {d['written_utc']}",
        f"**Git**: `{d['git']['short']}`" + (" (dirty tree)" if d["git"]["dirty"] else ""),
        "",
        "This is a standalone schematic bench. It does **not** apply the full spec §0.4 `OCP` method (no settled "
        "converter, no series-inductor current or §0.2 bias inductor, no inductor peak, no latch or gate driver), "
        "so it is **not an `OCP` grade**. The current-probe column identifies the measurement from each run. "
        "XHS channel current is positive from VIN to SW. Legacy PMOS source current includes gate-edge charging.",
        "",
        f"**Completeness**: {done} of {len(pts)} points have a passing primary run; {with_dyn} have dynamic "
        f"measurements (delay, blanking, false trip, above-trip pulses; a partial log supplies only some); "
        f"{sum('trip_mean_a' in m for m in d['mismatch'])} of {len(d['mismatch'])} mismatch cells and "
        f"{sum(p['planted_a'] is not None for p in d['planted'])} of {len(d['planted'])} planted-error points "
        "have a result. "
        + " ".join(f"Fleet job `{n}` ended `{e['state']}` with {e['units_passed']} of {e['units']} units passed."
                   for n, e in d["environments"].items())
        + " Missing values are `null` in `results.json`. Worker versions are checked for every unit "
        "that supplies measurements. An interrupted unit can have an unknown engine version.",
        *(["", f"**Supersedes**: `{d['supersedes']}` (kept unchanged). This record was written by `merge.py` "
           "from the fleet jobs listed below. The voltage summary gives observed capacitor extrema and "
           "identifies missing stress coverage. Durations from logs that timed excursions against a limit plus "
           f"{r.MARGINAL_V * 1000:.0f} mV are reported only against that threshold, and `static_current_a` is "
           "`null` where a log has no isolated supply probe."]
          if d.get("supersedes") else []),
        "", "## Command and provenance", "",
        "```", *d["commands"], "```", "",
        f"- klt on the record-writing host: `{d['klt']}`",
    ]
    for name, e in d["environments"].items():
        out.append(f"- fleet `{name}`: job `{e['job_id']}`, {e['ngspice']}, PDK {e['pdk']['version']}"
                   + (f"; **drift**: {'; '.join(e['drift'])}" if e["drift"] else "; matches sim/toolchain.json pins"))
    for n, h in d["netlist_sha256"].items():
        out.append(f"- `{n}` sha256 `{h[:16]}…`")
    out += [f"- Bundle `sim/ocp/corners/{rid}/`: `results.json` (every per-point value, every mismatch draw), "
            "unit logs, klt reports, frozen circuit includes and the planted prediction. "
            "Each source's fleet-verified deck is at `decks/<deck_sha256>.spice.gz`. "
            "`processing/` contains the scripts used to write this record.",
            "", "## Fixture", "",
            "- Main device: committed `half_bridge` with LG = 0; HS gate from an ideal source, "
            "VIN to VIN − min(VIN, 5.0 V), 5 ns edges. Load: ideal current sink at SW.",
            "- Stand-in: ideal diode (`is=1e-12, rs=10 mΩ`) across the LS for the body diode. Junction area is "
            "zero and no switch-node capacitance is added, so SW slews faster and rings less than a real node.",
            "- No package, no inductor, no supply impedance; ideal VIN.",
            f"- Assumed external references: trip reference input {r.IREF_A * 1e6:.0f} µA (mirrored 1:10), "
            f"comparator bias {r.IBIAS_A * 1e6:.0f} µA, both ideal sources. The trip reference input has an "
            f"**assumed** ±{r.IREF_TOL * 100:.0f} % tolerance. Sense-gate rail `SGON` = VIN − min(VIN, 5.0 V), ideal.",
            "- Comparator output `OC`: VIN/VGND domain, **high = turn the PMOS off**, gated by the on-die blanking.",
            "- The full point deck uses one ngspice run. Static part: 10 mA/µs ramp 0.2 to 2.0 A (max step 50 ns). Then, in the same run: fast ramps from 0.45 A, "
            "two 2 MHz pulses at 0.478 A, constant 1.5 A and 2.0 A pulses (max step 0.2 ns).",
            "", "## Trip current (static, 10 mA/µs), all 60 C-full points", "",
            f"Trip point: the unblanked comparator decision (`RAW` crossing VIN/2), offset included. "
            f"Window {lo} to {hi} A (Proposed row, not graded here).",
            "",
            f"- inside: {inside}; below {lo} A: {len(below)}; above {hi} A: {len(above)}; "
            f"unexcited: {len(unexcited)}",
            f"- trip current: {_rng(trips)} A",
            f"- points without delay or blanking data: process/temperature "
            + (", ".join(dict.fromkeys(f"{p['corner']}/{p['temp']:.0f}" for p in pts if not p["dynamic"])) or "none"),
            f"- sense differential at the trip, V(SWS) − V(SNS): {_rng([s.get('d_trip_v') for s in st], 1e3, 2)} mV",
            f"- VSD main − VSD sense finger at the trip: {_rng([s.get('vsd_mismatch_v') for s in st], 1e3, 2)} mV "
            f"on a main VSD of {_rng([s.get('vsd_main_v') for s in st], 1e3, 0)} mV",
            "",
            "| corner | T °C | VIN | current probe | I_trip A | window | VSD main mV | VSD finger mV | d_trip mV |",
            "|---|---|---|---|---|---|---|---|---|"]
    for p in pts:
        s = p["static"]
        i = s["i_trip_a"]
        verdict = "UNEXCITED: " + s.get("unexcited", "") if i is None else (
            "below" if i < lo else "above" if i > hi else "inside")
        out.append(f"| {p['corner']} | {p['temp']:.0f} | {p['vin']} | {PROBE_NAMES[s['current_probe']]} | {_f(i)} | {verdict} | "
                   f"{_f(s.get('vsd_main_v'), 1e3, 1)} | {_f(s.get('vsd_sense_v'), 1e3, 1)} | "
                   f"{_f(s.get('d_trip_v'), 1e3, 2)} |")

    out += ["", "## Static transfer (main current to comparator input)", "",
            "V(SWS) − V(SNS) in mV (positive = below trip) and VSD main − VSD finger in mV, range over the points that completed.",
            "", "| main PMOS current A | comparator input mV | VSD main − finger mV |", "|---|---|---|"]
    for n, a in enumerate(r.TRANSFER_A):
        rows = [s["transfer"][n] for s in st]
        out.append(f"| {a} | {_rng([t['d_v'] for t in rows], 1e3, 1)} | "
                   + _rng([None if None in (t['vsd_main_v'], t['vsd_sense_v']) else t['vsd_main_v'] - t['vsd_sense_v']
                        for t in rows],
                          1e3, 1) + " |")
    slopes = [(s["transfer"][3]["d_v"] - s["transfer"][1]["d_v"]) / (r.TRANSFER_A[3] - r.TRANSFER_A[1])
              for s in st if s["transfer"][3]["d_v"] is not None and s["transfer"][1]["d_v"] is not None]
    out += ["", f"Slope between {r.TRANSFER_A[1]} and {r.TRANSFER_A[3]} A: {_rng(slopes, 1e3, 0)} mV/A."]

    out += ["", "## Delay, crossing to turn-off command", "",
            "The trip table uses the primary static run for each point. "
            "Timing starts when the indicated current probe crosses its own run's static trip current. "
            "Each dynamic result names its source job and calibration in `results.json`. End: `OC` crossing VIN/2. "
            "\"Left\" is 50 ns minus this delay, for latch, level shift, driver and time to the inductor peak. "
            "A negative delay means `OC` led the static level.", "",
            "| current probe | slope A/µs or pulse | measured runs | delay ns | left of 50 ns (worst to best) | "
            "sense differential crossing after origin ns | main current at OC A |", "|---|---|---|---|---|---|---|"]
    dynamic_runs = [(p, d) for p in pts if p["dynamic"]
                    for d in (p["dynamic"], *p.get("additional_dynamic", []))]
    dyn = [d for _, d in dynamic_runs]
    for probe in sorted({x["current_probe"] for x in dyn}):
        label = PROBE_NAMES[probe]
        group = [x for x in dyn if x["current_probe"] == probe]
        for k, slope in r.RAMPS.items():
            rows = [x[k] for x in group]
            n = sum(x["delay_s"] is not None for x in rows)
            out.append(f"| {label} | {slope / 1e6} | {n} | {_rng([x['delay_s'] for x in rows], 1e9, 2)} | "
                       f"{_rng([x['left_of_50ns_s'] for x in rows], 1e9, 2)} | "
                       f"{_rng([x['sense_cross_after_origin_s'] for x in rows], 1e9, 2)} | "
                       f"{_rng([x['i_at_oc_a'] for x in rows])} |")
        for k, amps in r.ABOVE.items():
            delays = [x[k]["oc_from_crossing_s"] for x in group]
            out.append(f"| {label} | pulse {amps} A | {sum(x is not None for x in delays)} | {_rng(delays, 1e9, 2)} | "
                       f"{_rng([None if x is None else 50e-9 - x for x in delays], 1e9, 2)} | -- | -- |")
    over50 = [x[k]["oc_from_crossing_s"] for x in dyn for k in r.ABOVE
              if (x[k]["oc_from_crossing_s"] or 0) > 50e-9]
    out += ["", "Pulses cross the static trip current during blanking. Their delay runs from that current "
            f"crossing to the measured `OC` crossing. {len(over50)} pulse results exceed 50 ns before latch and driver"
            + (f" (worst left: {(50e-9 - max(over50)) * 1e9:.2f} ns)" if over50 else "")
            + ". The ramp rows apply only to crossings after blanking. The integrated `OCP` grade stays open."]
    early = sum(any((d[k]["early_oc_v"] or 0) > 0.1 * p["vin"] for k in r.RAMPS) for p, d in dynamic_runs)
    observed = sum(any(x[k]["early_oc_v"] is not None for k in r.RAMPS) for x in dyn)
    false = [x["normal"]["false_trip"] for x in dyn if x["normal"]["false_trip"] is not None]
    out += ["", f"Runs where `OC` was already high before a fast ramp started: {early} of {observed} observed.",
            "", "## Blanking, false trip and pulses that start above threshold", "",
            "Blanking: `BLANKOK` is the HS gate signal delayed by a weak NMOS discharging a MIM capacitor; "
            "`OC` = comparator decision AND `BLANKOK`. It resets as soon as the HS gate returns high.", "",
            f"- blanking from the HG 50 % crossing: {_rng([x['normal']['blank_s'] for x in dyn], 1e9, 1)} ns",
            f"- normal turn-on at {r.RATED_PEAK_A} A (two pulses, two turn-offs): `OC` asserted at "
            f"{sum(false)} of {len(false)} observed runs; "
            f"max V(OC) {_rng([x['normal']['oc_max_v'] for x in dyn])} V",
            f"- unblanked comparator decision during the rated-load pulses: max V(RAW) "
            f"{_rng([x['normal']['raw_max_v'] for x in dyn])} V (what blanking and the AND gate have to mask)", ""]
    out += ["Compare the first rising VIN/2 crossings of `OC` and `BLANKOK`. "
            "A negative OC − BLANKOK time means the output crossed first. Missing crossings leave "
            "the ordering unresolved. A difference smaller than the "
            f"{r.PULSE_MAX_STEP_S * 1e9:g} ns maximum step is `timestep_sensitive`: its sign can change with "
            "the step, so it is counted as neither before nor after. This is a screen, not a per-point "
            "convergence run. At SS, −40 °C, 3.3 V, a review replay of the archived deck on ngspice 47 "
            "gave −17 ps at a 200 ps step, −3 ps at 50 ps and +1 ps at 25 and 12.5 ps for both pulses.",
            "",
            "| pulse current A | OC asserted / observed runs | before | after | timestep-sensitive | unresolved assertions | OC after HG 50 % ns |",
            "|---|---|---|---|---|---|---|"]
    for k, amps in r.ABOVE.items():
        rows = [x[k] for x in dyn]
        seen = [x["asserted"] for x in rows if x["asserted"] is not None]
        order = [x["oc_vs_blank"] for x in rows if x["asserted"]]
        out.append(f"| {amps} | {sum(seen)} / {len(seen)} | {order.count('before')} | {order.count('after')} | "
                   f"{order.count('timestep_sensitive')} | {order.count('unresolved')} | {_rng([x['oc_from_hg_s'] for x in rows], 1e9, 1)} |")
    out += ["", "| corner | T °C | VIN | source job | pulse A | OC crossing ns | BLANKOK crossing ns | OC − BLANKOK ns | "
            "ordering | delay from trip ns |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for p in pts:
        for dynamic in (p["dynamic"], *p.get("additional_dynamic", [])):
            job = dynamic.get("source_job", p["static"]["source_job"])
            for k, amps in r.ABOVE.items():
                row = dynamic.get(k, {})
                asserted = row.get("asserted")
                ordering = "unobserved" if asserted is None else row["oc_vs_blank"] if asserted else "no OC crossing"
                out.append(f"| {p['corner']} | {p['temp']:.0f} | {p['vin']} | {job} | {amps} | "
                           f"{_f(row.get('oc_t_s'), 1e9, 3)} | {_f(row.get('blank_t_s'), 1e9, 3)} | "
                           f"{_f(row.get('oc_minus_blank_s'), 1e9, 3)} | {ordering} | "
                           f"{_f(row.get('oc_from_crossing_s'), 1e9, 2)} |")
    out += ["", "## Signed device windows (spec §0.6) and SW", "",
            f"The requested screens measure VDS, VGS and VBS at the drawn MOS terminals and include switching "
            f"edges. Every observed excursion past the spec limit is listed (worst over points and "
            f"instances within each job), and those within {r.MARGINAL_V * 1000:.0f} mV are flagged `marginal`: observed, but "
            "not convergence-checked. A duration of `--` is unknown: the time past the limit itself was not "
            f"measured. The `+{r.MARGINAL_V * 1000:.0f} mV` column is time past the limit plus that allowance, "
            "a lower bound only. The frozen netlists use 5 V devices.", "", *stress_summary(pts), "", *sw]
    over = []
    for e in d["excursions"]:
        if e["pair"] == "sw":
            continue
        low, high = r.WINDOWS[flavors[e["device"]]][e["pair"]]
        observed = [v for v in (e["min_v"], e["max_v"]) if v is not None]
        below, above = low - min(observed), max(observed) - high
        over.append((max(below if low else 0, above if high else 0),
                     max(above if not high else 0, below if not low else 0), e))
    for i, bound in enumerate(("a magnitude limit (5.5 or 11 V)", "a 0 V bound (reverse polarity)")):
        if over:
            worst = max(over, key=lambda row: row[i])
            if worst[i] > r.ROUNDOFF_V:
                out += ["", f"Largest observed excursion past {bound} was {worst[i]:.2f} V "
                        f"({worst[2]['device']} {worst[2]['pair']})."]
    if any(e["device"] == "xls" and e["pair"] == "vds" and (e["min_v"] or 0) < -r.ROUNDOFF_V
           for e in d["excursions"]):
        out += ["", "The observed `xls` VDS below 0 V corresponds to conduction through the body-diode stand-in."]
    out += ["", "**`VABS` remains open.**"]
    if d["excursions"]:
        out += ["", "| job | device | pair | instance | run | min V | max V | past limit mV | longest time outside limit ns "
                f"| longest time past limit +{r.MARGINAL_V * 1000:.0f} mV ns | points |",
                "|---|---|---|---|---|---|---|---|---|---|---|"]
        for e in d["excursions"]:
            flag = " marginal" if e["past_limit_v"] <= r.MARGINAL_V else ""
            out.append(f"| {e['source_job']} | {e['device']} | {e['pair']} | {e['inst']} | {e['run']} | "
                       f"{_f(e['min_v'])} | {_f(e['max_v'])} | {e['past_limit_v'] * 1e3:.3f}{flag} | "
                       f"{_f(e['max_time_outside_s'], 1e9, 1)} | {_f(e['max_time_past_marginal_s'], 1e9, 1)} | "
                       f"{e['points']} |")
    elif any(s["observed_extrema"] for p in pts for s in p["stress_screens"]):
        out += ["", "No excursion was observed in the measured extrema."]
    else:
        out += ["", "Voltage excursions are unknown. No terminal or SW extrema were measured."]

    out += ["", "## Largest contributors to trip current", "",
            f"Mismatch: PDK `*_mm` sections, "
            f"{'/'.join(str(n) for n in sorted({m['requested'] for m in d['mismatch']}))} dies requested per cell, VIN {r.MC_VIN} V. Each die has its own "
            "draw for every device. The committed half bridge gives "
            "the main device `m=300` without `mult`, so the draw used a scratch copy with `mult=300` (area of "
            "all units). The DC sweep drives SW and the main drain together. Each die's trip current is "
            "sampled where its RAW output crosses VIN/2. The fixed 0.2 V VSD sample contributes only to "
            "the on-resistance ratio. Legacy draws without a sampled trip current supply no trip statistics. "
            "DC only: no layout gradient, metal resistance or thermal term.", "",
            "| cell | dies (trip / contributors / requested) | trip mean A | total σ % | sense/main Ron ratio σ % | "
            "XSENSE current σ % | "
            "comparator+switch offset mean / σ mV | offset σ % of trip |", "|---|---|---|---|---|---|---|---|"]
    for m in d["mismatch"]:
        out.append(f"| {m['corner']} {m['temp']:.0f} °C | {m['n_trip']} / {m['n']} / {m['requested']} | "
                   f"{_f(m.get('trip_mean_a'))} | {_f(m.get('trip_sigma_frac'), 100, 2)} | "
                   f"{_f(m.get('ratio_sigma_frac'), 100, 2)} | {_f(m.get('sense_finger_sigma_frac'), 100, 2)} | "
                   f"{_f(m.get('offset_mean_v'), 1e3, 2)} / {_f(m.get('offset_sigma_v'), 1e3, 2)} | "
                   f"{_f(m.get('offset_sigma_frac'), 100, 2)} |")
    if not any("ratio_sigma_frac" in m for m in d["mismatch"]):
        out += ["", "Ratio and offset spread require at least two complete sets of contributor measurements "
                "in a cell. The static trip table gives the nominal-device sense differential across VIN."]
    ref_share = 10 * r.IREF_A / (10 * r.IREF_A + 4 * r.IBIAS_A)
    out += ["", "The XSENSE channel-current sample (`isns` in each draw) includes the XM_RO2 reference "
            "mirror output and the comparator reference-leg bias. `sense_finger_sigma_frac` gives the "
            "relative sample deviation of that combined current. The archived draws have no separate XM_RO2 "
            "probe, so mirror-only variation is unmeasured here.",
            "", f"The external IREF is held fixed during mismatch draws. At fixed comparator bias, the "
            f"**assumed** ±{r.IREF_TOL * 100:.0f} % IREF tolerance corresponds to about ±{ref_share * r.IREF_TOL * 100:.1f} % "
            "of nominal XSENSE current (10·IREF + 4·IBIAS, ideal mirrors). Process, temperature and VIN dependence "
            "is the spread of the completed points in the trip table.",
            "", "## Planted sense-ratio error", "",
            "Scratch copy of `ocp.spice` with two sense fingers instead of one. Prediction, written to "
            "`planted-prediction.json` before the run: I' = (I − I_os)/2 + I_os, with I_os = (VSD main − VSD "
            "finger)/R_on from the nominal run; the trip must move down and land within 3 %.", "",
            "| point | nominal A | predicted A | planted A | error % | within |", "|---|---|---|---|---|---|"]
    for p in d["planted"]:
        verdict = ("not run" if p["planted_a"] is None else "prediction unavailable (no nominal)"
                   if p["within_3pct"] is None else "yes" if p["within_3pct"] else "NO")
        out.append(f"| {p['point']} | {_f(p['nominal_a'])} | {_f(p['predicted_a'])} | {_f(p['planted_a'])} | "
                   f"{_f(p['error_frac'], 100, 2)} | {verdict} |")
    out.append("")
    return "\n".join(out)
