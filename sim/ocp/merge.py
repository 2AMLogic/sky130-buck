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
import importlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_ocp as r  # noqa: E402
import ocp_record  # noqa: E402
from harness.report import INCOMPLETE_MARKER, git_provenance, mark_incomplete, reserve_record_id  # noqa: E402

NETLISTS = ("half_bridge.spice", "ocp.spice", "ocp_planted.spice", "half_bridge_mm.spice")
GRID = [(c, t, v) for c in r.PROCESS for t in r.TEMPS for v in r.VINS]
CELLS = [(c, t, r.MC_VIN) for c in r.MC_CORNERS for t in r.TEMPS]


def unit_ids() -> dict[str, tuple[str, str]]:
    """Unit id -> (bundle log kind, point id)."""
    ids = {"pt-" + r.point_id(*p): ("point", r.point_id(*p)) for p in GRID}
    ids |= {"mc-" + r.point_id(*p): ("mismatch", r.point_id(*p)) for p in CELLS}
    ids |= {"plant-" + r.point_id(*p): ("planted", r.point_id(*p)) for p in r.PLANT_POINTS}
    return ids


#: Each record family is identified by its first physical fleet job.
FIRST_JOB = ("all", "points", "nominal")


def legacy_payload(streams: dict[str, bytes]) -> bytes:
    """Reproduce the old text reader's newline conversion and per-stream padding for verification."""
    return "".join(streams[k].decode(errors="replace").replace("\r\n", "\n").replace("\r", "\n") + "\n"
                   for k in ("stdout", "stderr") if k in streams).encode()


def read_source_logs(bundle: Path, unit: str, sources: list[dict], supplied: dict) -> list[bytes]:
    paths = [bundle / "logs" / ocp_record.log_name(unit, i) for i in range(len(sources))]
    primary = gzip.decompress(paths[0].read_bytes())
    if all(path.is_file() for path in paths[1:]):
        return [primary, *(gzip.decompress(path.read_bytes()) for path in paths[1:])]

    # Before per-source files, merge.py appended the selected run to the
    # earlier logs with a newline. Arbitrary ngspice output has no delimiter
    # we can split safely. Verify the original streams against the archive.
    logs = []
    for source in sources:
        name = source["job"]
        if "log_sha256" in source:
            raise ValueError(f"{bundle.name}: missing archived log for {unit}")
        if unit not in supplied.get(name, {}):
            raise ValueError(f"{bundle.name}: separate log required for {name}/{unit}; "
                             "supply the original contributing workspaces")
        logs.append(legacy_payload(supplied[name][unit]))
    if primary != b"\n".join([*logs[1:], logs[0]]):
        raise ValueError(f"{bundle.name}: original logs disagree with archived {unit}")
    return logs


def restore_output(unit: str, source: dict, payload: bytes, streams: dict | None) -> dict:
    label = f"{source['job']}/{unit}"
    if "log_sha256" in source and hashlib.sha256(payload).hexdigest() != source["log_sha256"]:
        raise ValueError(f"{label}: archived log checksum disagrees")
    if "stdout_bytes" in source:
        end = source["stdout_bytes"]
        if type(end) is not int or not 0 <= end <= len(payload):
            raise ValueError(f"{label}: invalid stdout boundary")
        saved = {"stdout": payload[:end], "stderr": payload[end:]}
        if streams is not None and any(data != streams.get(key, b"") for key, data in saved.items()):
            # Some older records published a passing unit while stdout was
            # still arriving. Only a completed extension of the exact prefix,
            # with identical diagnostics, can recover that unit.
            full = r.source_output(streams)
            if (source["status"] == "pass" and saved["stderr"] == streams.get("stderr", b"")
                    and streams.get("stdout", b"").startswith(saved["stdout"])
                    and not r.complete_stdout(r.source_output(saved)["log"]) and r.complete_stdout(full["log"])):
                return full
            raise ValueError(f"{label}: workspace streams disagree with archive")
        return r.source_output(saved)

    # Older writers added a newline even to an unterminated stdout and then
    # appended stderr. Recover the real boundaries from the original inputs.
    if streams is not None:
        if legacy_payload(streams) != payload:
            # A legacy pass could archive just diagnostics if stdout had
            # not arrived. Accept its recovered stdout only when the bytes
            # that were archived match that missing/empty-stdout case.
            diagnostics = legacy_payload({k: v for k, v in streams.items() if k == "stderr"})
            if source["status"] != "pass" or payload not in (diagnostics, b"\n" + diagnostics):
                raise ValueError(f"{label}: workspace streams disagree with legacy archive")
        return r.source_output(streams)
    legacy = payload.decode()
    if source["status"] == "pass":
        # The old writer padded stdout with LF and appended padded stderr.
        # The ngspice closing banner identifies the boundary of a finished run.
        end = r.CONTROL_END.search(legacy)
        if end is None or not legacy[end.end():].startswith("\n"):
            raise ValueError(f"{label}: incomplete passing stdout in legacy archive; supply its workspace")
        stderr = legacy[end.end() + 1:].removesuffix("\n")
        return {"log": legacy[:end.end()], "stderr": stderr}
    if r.values(legacy):
        raise ValueError(f"{label}: original workspace required for interrupted legacy output")
    return {"log": legacy}


def original_point_decks(files: dict) -> dict:
    """Regenerate the first fleet job from its checked-in, immutable generator.

    Later legacy bundles froze the reprocessor instead. Never import code
    selected by a workspace or record. Match each deck to the worker digest.
    """
    original = importlib.import_module("ocp.corners.20261229-134016-b1824ec.frozen.run_ocp")
    nets = [original.parse_subckt(files[name]) for name in ("ocp.spice", "half_bridge.spice")]
    grid = [(c, t, v) for c in original.PROCESS for t in original.TEMPS for v in original.VINS]
    return {"pt-" + original.point_id(*p): original.point_deck(*p, ("half_bridge.spice", "ocp.spice"), *nets).encode()
            for p in grid}


def restore_deck(bundle: Path, unit: str, source: dict, submitted: bytes | None) -> bytes | None:
    """Older bundles need their submitted decks. New bundles carry the verified bytes."""
    if "deck_sha256" not in source:
        return submitted
    label = f"{source['job']}/{unit}"
    digest = source["deck_sha256"]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError(f"{label}: invalid archived deck digest")
    path = bundle / "decks" / f"{digest}.spice.gz"
    if not path.is_file():
        raise ValueError(f"{label}: missing archived deck")
    deck = gzip.decompress(path.read_bytes())
    if hashlib.sha256(deck).hexdigest() != digest:
        raise ValueError(f"{label}: archived deck checksum disagrees")
    if submitted is not None and deck != submitted:
        raise ValueError(f"{label}: workspace deck disagrees with archive")
    return deck


def load_record(bundle: Path, workspaces: dict | None = None) -> tuple[dict, dict]:
    """Restore each unit's primary run followed by its other contributing runs."""
    reports = {p.name[len("klt-sim-report-"):-len(".json.gz")]: json.loads(gzip.decompress(p.read_bytes()))
               for p in sorted(bundle.glob("klt-sim-report-*.json.gz"))}
    results = json.loads((bundle / "results.json").read_text())
    if (bundle / INCOMPLETE_MARKER).exists():
        raise ValueError(f"{bundle.name}: incomplete evidence bundle")
    files = {}
    for name in NETLISTS:
        raw = (bundle / "frozen" / name).read_bytes()
        files[name] = raw.decode()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != results["netlist_sha256"][name]:
            raise ValueError(f"{bundle.name}: frozen netlist {name} disagrees with results.json")
    for job, env in results["environments"].items():
        if job not in reports or ocp_record.fleet_id(reports[job]) != env["job_id"]:
            raise ValueError(f"{bundle.name}: missing or mismatched fleet report for {job}")

    supplied, decks = {}, {}
    for job, report in reports.items():
        job_id = ocp_record.fleet_id(report)
        original = (workspaces or {}).get(job_id)
        if original is not None:
            if original[0]["units"] != report["units"]:
                raise ValueError(f"{job}: conflicting unit reports")
            supplied[job] = original[1]
            decks[job] = original[2]
        elif job_id == "klt-sim-19a46005b68a" and not (bundle / "decks").exists():
            decks[job] = original_point_decks(files)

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
        payloads = read_source_logs(bundle, unit, descriptors, supplied)
        runs = []
        for source, payload in zip(descriptors, payloads):
            job = source["job"]
            streams = supplied.get(job, {}).get(unit)
            deck = restore_deck(bundle, unit, source, decks.get(job, {}).get(unit))
            runs.append({**source, **restore_output(unit, source, payload, streams), "deck": deck})
        if unit in requested:
            runs[0].setdefault("requested", requested[unit])
        logs[unit] = runs
    return reports, logs


def usefulness(unit: str, entry: dict) -> tuple:
    """Rank of one job's result for a unit; an empty failed retry ranks lowest."""
    vals = r.values(entry["log"])
    measured = (sum(d["itrip"] is not None for d in r.analyze_mc(entry["log"]))
                if unit.startswith("mc-") else int("i_trip" in vals))
    enough = measured > (1 if unit.startswith("mc-") else 0)
    return enough, entry["status"] == "pass", measured, len(vals)


def adopt(logs: dict, extra: dict) -> None:
    """Select the primary result and retain each source for verification on retry."""
    for unit, entry in extra.items():
        previous = logs.get(unit, [])
        if not previous or usefulness(unit, entry) >= usefulness(unit, previous[0]):
            logs[unit] = [entry, *previous]
        else:
            previous.append(entry)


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
    git = git_provenance(r.REPO)
    # Another merge may have published a supplement while we were collecting
    # inputs. Serialize the final parent check and publication across writers.
    records = r.EXPERIMENT / "records"
    records.mkdir(exist_ok=True)
    fd = os.open(records, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        first = [rep for name, rep in reports.items() if name in FIRST_JOB]
        if len(first) != 1:
            raise ValueError("expected one first-job report (points, all or nominal)")
        latest = published(ocp_record.fleet_id(first[0]))
        if latest is not None and latest != supersedes:
            raise ValueError(f"newer record {latest} exists for this fleet job; extend it instead")
        rid, bundle = reserve_record_id(r.REPO, r.EXPERIMENT, git=git)
        try:
            shutil.copyfile(planted_prediction, bundle / "planted-prediction.json")
            ocp_record.write(rid, bundle, git, pins, GRID, CELLS, logs, reports, files, commands, supersedes)
        except BaseException as exc:
            mark_incomplete(bundle, f"{type(exc).__name__}: {exc}")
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


def submitted_decks(work: Path, tag: str) -> dict[str, bytes]:
    request = json.loads((work / f"{tag}.request.json").read_text())
    return {entry["id"]: (work / entry["deck"]).read_bytes() for entry in request["decks"]}


def requested_draws(decks: dict[str, bytes]) -> int:
    """Count the OCP copies in each submitted mismatch deck, including failed units."""
    counts = {sum(line.startswith(b"Xo_") for line in deck.splitlines())
              for unit, deck in decks.items() if unit.startswith("mc-")}
    if len(counts) != 1 or 0 in counts:
        raise ValueError(f"expected a single positive mismatch draw count, got {sorted(counts)}")
    return counts.pop()


def from_workspaces(first: str, static: str, mc: str) -> str:
    first_work = Path(first)
    inputs = {}
    workspaces = {}
    for path, tag, role in ((first, "ocp", "points"), (static, "static", "static-supplement"), (mc, "mc", "mismatch")):
        if path != "-":
            out = Path(path) / f"{tag}-out"
            report = json.loads((out / "report.json").read_text())
            unexpected = {row["id"] for row in report["units"]} - unit_ids().keys()
            if unexpected:
                raise ValueError(f"{role}: unexpected units {sorted(unexpected)}")
            streams = {row["id"]: r.read_unit_streams(out, row) for row in report["units"]}
            decks = submitted_decks(out.parent, tag)
            job_id = ocp_record.fleet_id(report)
            if job_id in workspaces:
                if workspaces[job_id] != (report, streams, decks):
                    raise ValueError(f"fleet job {job_id} has conflicting workspaces")
                continue
            workspaces[job_id] = (report, streams, decks)
            inputs[role] = (out, report, streams, decks)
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
        reports, logs = load_record(bundle, workspaces)
        files = {n: (bundle / "frozen" / n).read_text() for n in NETLISTS}
        planted = bundle / "planted-prediction.json"
        commands = [*prior.get("commands", commands), f"# extend record {parent}"]

    known = {ocp_record.fleet_id(report): name for name, report in reports.items()}
    for role, (out, report, streams, decks) in inputs.items():
        job_id = ocp_record.fleet_id(report)
        if job_id in known:
            name = known[job_id]
            # load_record already verified retained streams. Older records
            # discarded losing retries, so import any previously omitted units.
            rows = [row for row in report["units"]
                    if not any(entry["job"] == name for entry in logs.get(row["id"], []))]
            if not rows:
                continue
        else:
            name = role
            suffix = 1
            while name in reports:
                suffix += 1
                name = f"{role}-{suffix}"
            reports[name] = report
            rows = report["units"]
        extra = {row["id"]: {"status": row["status"], "job": name, "deck": decks.get(row["id"]),
                             **r.source_output(streams[row["id"]])}
                 for row in rows}
        tag = out.name.removesuffix("-out")
        if role in ("points", "mismatch"):
            draws = requested_draws(decks)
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
