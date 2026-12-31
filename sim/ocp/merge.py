#!/usr/bin/env python3
"""Write a new record from finished fleet jobs, without simulating.

    merge.py <first workspace> <static workspace or -> <mc workspace or ->
    merge.py --from-record <record-id>    # reprocess a published bundle

Each call reserves a fresh record ID. A published record built from the same
first job is referenced as superseded and left unchanged."""

from __future__ import annotations

import fcntl
import gzip
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_ocp as r  # noqa: E402
import ocp_record  # noqa: E402
from harness.report import INCOMPLETE_MARKER  # noqa: E402

NETLISTS = ("half_bridge.spice", "ocp.spice", "ocp_planted.spice", "half_bridge_mm.spice")
GRID = [(c, t, v) for c in r.PROCESS for t in r.TEMPS for v in r.VINS]
CELLS = [(c, t, r.MC_VIN) for c in r.MC_CORNERS for t in r.TEMPS]


def unit_ids() -> dict[str, tuple[str, str]]:
    """Unit id -> (bundle log kind, point id)."""
    ids = {"pt-" + r.point_id(*p): ("point", r.point_id(*p)) for p in GRID}
    ids |= {"mc-" + r.point_id(*p): ("mismatch", r.point_id(*p)) for p in CELLS}
    ids |= {"plant-" + r.point_id(*p): ("planted", r.point_id(*p)) for p in r.PLANT_POINTS}
    return ids


#: Report names of a first job: ``run_ocp.py`` writes ``all``, ``merge.py`` ``points``.
FIRST_JOB = ("all", "points")


def read_source_logs(bundle: Path, unit: str, sources: list[dict], reports: dict, workspaces: dict) -> list[str]:
    paths = [bundle / "logs" / ocp_record.log_name(unit, i) for i in range(len(sources))]
    primary = gzip.decompress(paths[0].read_bytes()).decode()
    if all(path.is_file() for path in paths[1:]):
        return [primary, *(gzip.decompress(path.read_bytes()).decode() for path in paths[1:])]

    # Before per-source files, merge.py appended the selected run to the
    # earlier logs with a newline. Arbitrary ngspice output has no delimiter
    # we can split safely. Verify the original streams against the archive.
    logs = []
    for source in sources:
        name = source["job"]
        if name not in reports:
            raise ValueError(f"{name}: missing report for unit {unit}")
        archived = reports[name]
        job = workspaces.get(ocp_record.fleet_id(archived))
        if job is None or job[1] != archived:
            raise ValueError(f"{bundle.name}: separate log required for {name}/{unit}; "
                             "supply the original contributing workspaces")
        row = next((row for row in archived["units"] if row["id"] == unit), None)
        if row is None:
            raise ValueError(f"{name}: missing report for unit {unit}")
        logs.append(r.read_unit_log(job[0], row))
    if primary != "\n".join([*logs[1:], logs[0]]):
        raise ValueError(f"{bundle.name}: original logs disagree with archived {unit}")
    return logs


def load_record(bundle: Path, workspaces: dict | None = None) -> tuple[dict, dict]:
    """Restore each unit's primary run followed by its other contributing runs."""
    reports = {p.name[len("klt-sim-report-"):-len(".json.gz")]: json.loads(gzip.decompress(p.read_bytes()))
               for p in sorted(bundle.glob("klt-sim-report-*.json.gz"))}
    results = json.loads((bundle / "results.json").read_text())
    if (bundle / INCOMPLETE_MARKER).exists():
        raise ValueError(f"{bundle.name}: incomplete evidence bundle")
    for name in NETLISTS:
        digest = hashlib.sha256((bundle / "frozen" / name).read_bytes()).hexdigest()
        if digest != results["netlist_sha256"][name]:
            raise ValueError(f"{bundle.name}: frozen netlist {name} disagrees with results.json")
    for job, env in results["environments"].items():
        if job not in reports or ocp_record.fleet_id(reports[job]) != env["job_id"]:
            raise ValueError(f"{bundle.name}: missing or mismatched fleet report for {job}")

    sources = results.get("log_sources")
    requested = {"mc-" + r.point_id(m["corner"], m["temp"], m["vin"]): m["requested"]
                 for m in results["mismatch"]}
    logs = {}
    for unit in unit_ids():
        if sources is None:
            # The oldest bundles have no source manifest. Only an unambiguous
            # unit report can identify their single archived log.
            matches = [{"job": job, "status": row["status"]} for job, rep in reports.items()
                       for row in rep["units"] if row["id"] == unit]
            if len(matches) != 1:
                raise ValueError(f"{bundle.name}: cannot identify source report for {unit}")
            primary = matches[0]
        else:
            if unit not in sources:
                raise ValueError(f"{bundle.name}: missing log source for {unit}")
            primary = dict(sources[unit])
        additional = primary.pop("also_from", [])
        descriptors = [primary, *additional]
        streams = read_source_logs(bundle, unit, descriptors, reports, workspaces or {})
        runs = []
        for source, stream in zip(descriptors, streams):
            if "log_sha256" in source and hashlib.sha256(stream.encode()).hexdigest() != source["log_sha256"]:
                raise ValueError(f"{bundle.name}: log checksum disagrees for {source['job']}/{unit}")
            runs.append({**source, "log": stream})
        if unit in requested:
            runs[0].setdefault("requested", requested[unit])
        logs[unit] = runs
    return reports, logs


def usefulness(unit: str, entry: dict) -> tuple:
    """Rank of one job's result for a unit; an empty failed retry ranks lowest."""
    vals = r.values(entry["log"])
    measured = len(r.analyze_mc(entry["log"])) if unit.startswith("mc-") else int("i_trip" in vals)
    enough = measured > (1 if unit.startswith("mc-") else 0)
    return enough, entry["status"] == "pass", measured, len(vals)


def adopt(logs: dict, extra: dict) -> None:
    """Select the primary result. Keep other measured point runs intact so
    their independent calibrations and stress screens can be analyzed."""
    for unit, entry in extra.items():
        previous = logs.get(unit, [])
        if not previous or usefulness(unit, entry) >= usefulness(unit, previous[0]):
            ranked = [entry, *previous]
        else:
            ranked = [*previous, entry]
        logs[unit] = ranked[:1]
        if unit.startswith("pt-"):
            logs[unit].extend(source for source in ranked[1:] if r.values(source["log"]))


def published(job_id: str) -> str | None:
    """Find the newest published parent even if a report is missing from its bundle."""
    for md in sorted((r.EXPERIMENT / "records").glob("*.md"), reverse=True):
        bundle = r.EXPERIMENT / "corners" / md.stem
        if (bundle / INCOMPLETE_MARKER).exists():
            continue
        results = json.loads((bundle / "results.json").read_text())
        if any(results["environments"].get(name, {}).get("job_id") == job_id for name in FIRST_JOB):
            return md.stem
    return None


def build(reports: dict, logs: dict, files: dict, planted_prediction: Path,
          commands: list[str], supersedes: str | None) -> str:
    pins = r.toolchain_mod.load_pins(r.SIM_DIR)
    git = r.git_provenance(r.REPO)
    # Another merge may have published a supplement while we were collecting
    # inputs. Serialize the final parent check and publication across writers.
    records = r.EXPERIMENT / "records"
    records.mkdir(exist_ok=True)
    fd = os.open(records, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        first = [rep for name, rep in reports.items() if name in FIRST_JOB]
        if len(first) != 1:
            raise ValueError("expected one first-job report (points or all)")
        latest = published(ocp_record.fleet_id(first[0]))
        if latest is not None and latest != supersedes:
            raise ValueError(f"newer record {latest} exists for this fleet job; extend it instead")
        rid, bundle = r.reserve_record_id(r.REPO, r.EXPERIMENT, git=git)
        try:
            shutil.copyfile(planted_prediction, bundle / "planted-prediction.json")
            ocp_record.write(rid, bundle, git, pins, GRID, CELLS, logs, reports, files, commands, supersedes)
        except BaseException as exc:
            r.mark_incomplete(bundle, f"{type(exc).__name__}: {exc}")
            raise
    finally:
        os.close(fd)
    return rid


def from_record(old: str) -> str:
    bundle = r.EXPERIMENT / "corners" / old
    reports, logs = load_record(bundle)
    files = {n: (bundle / "frozen" / n).read_text() for n in NETLISTS}
    jobs = [f"# fleet job {name}: {ocp_record.fleet_id(rep)}" for name, rep in reports.items()]
    return build(reports, logs, files, bundle / "planted-prediction.json",
                 [*jobs, f"python3 sim/ocp/merge.py --from-record {old}"], old)


def requested_draws(work: Path, tag: str) -> int:
    """Count the OCP copies in each submitted mismatch deck, including failed units."""
    request = json.loads((work / f"{tag}.request.json").read_text())
    counts = set()
    for entry in request["decks"]:
        if entry["id"].startswith("mc-"):
            deck = (work / entry["deck"]).read_text()
            counts.add(sum(line.startswith("Xo_") for line in deck.splitlines()))
    if len(counts) != 1 or 0 in counts:
        raise ValueError(f"{tag}: expected a single positive mismatch draw count, got {sorted(counts)}")
    return counts.pop()


def from_workspaces(first: str, static: str, mc: str) -> str:
    first_work = Path(first)
    inputs = {}
    for path, tag, role in ((first, "ocp", "points"), (static, "static", "static-supplement"), (mc, "mc", "mismatch")):
        if path != "-":
            out = Path(path) / f"{tag}-out"
            inputs[role] = (out, json.loads((out / "report.json").read_text()))
    parent = published(ocp_record.fleet_id(inputs["points"][1]))
    commands = ["python3 sim/ocp/run_ocp.py"]
    if parent is None:
        reports, logs = {}, {}
        files = {n: (first_work / "ocp" / n).read_text() for n in NETLISTS}
        root = "-".join(first_work.name.split("-")[1:4])
        planted = r.EXPERIMENT / "corners" / root / "planted-prediction.json"
    else:
        bundle = r.EXPERIMENT / "corners" / parent
        prior = json.loads((bundle / "results.json").read_text())
        workspaces = {ocp_record.fleet_id(report): (out, report) for out, report in inputs.values()}
        reports, logs = load_record(bundle, workspaces)
        files = {n: (bundle / "frozen" / n).read_text() for n in NETLISTS}
        planted = bundle / "planted-prediction.json"
        commands = [*prior.get("commands", commands), f"# extend record {parent}"]

    known = {ocp_record.fleet_id(report): report for report in reports.values()}
    for role, (out, report) in inputs.items():
        job_id = ocp_record.fleet_id(report)
        if job_id in known:
            if report["units"] != known[job_id]["units"]:
                raise ValueError(f"fleet job {job_id} has conflicting unit reports")
            continue
        name = role
        suffix = 1
        while name in reports:
            suffix += 1
            name = f"{role}-{suffix}"
        reports[name] = known[job_id] = report
        unexpected = {row["id"] for row in report["units"]} - unit_ids().keys()
        if unexpected:
            raise ValueError(f"{name}: unexpected units {sorted(unexpected)}")
        extra = {row["id"]: {"status": row["status"], "job": name, "log": r.read_unit_log(out, row)}
                 for row in report["units"]}
        tag = out.name.removesuffix("-out")
        if role in ("points", "mismatch"):
            draws = requested_draws(out.parent, tag)
            for unit, entry in extra.items():
                if unit.startswith("mc-"):
                    entry["requested"] = draws
        adopt(logs, extra)
        if role != "points":
            commands.append(f"python3 sim/ocp/supplement.py {tag} <first workspace>")
    commands.append(f"python3 sim/ocp/merge.py <first workspace> {'<static>' if static != '-' else '-'} "
                    f"{'<mc>' if mc != '-' else '-'}")
    return build(reports, logs, files, planted, commands, parent)


def main() -> None:
    if sys.argv[1] == "--from-record":
        print(from_record(sys.argv[2]))
    else:
        print(from_workspaces(*sys.argv[1:4]))


if __name__ == "__main__":
    main()
