#!/usr/bin/env python3
"""Write a new record from finished fleet jobs, without simulating.

    merge.py <first workspace> <static workspace or -> <mc workspace or ->
    merge.py --from-record <record-id>    # reprocess a published bundle

Each call reserves a fresh record ID. A published record built from the same
first job is referenced as superseded and left unchanged."""

from __future__ import annotations

import gzip
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_ocp as r  # noqa: E402
import ocp_record  # noqa: E402

NETLISTS = ("half_bridge.spice", "ocp.spice", "ocp_planted.spice", "half_bridge_mm.spice")
GRID = [(c, t, v) for c in r.PROCESS for t in r.TEMPS for v in r.VINS]
CELLS = [(c, t, r.MC_VIN) for c in r.MC_CORNERS for t in r.TEMPS]


def load(out: Path, job: str) -> tuple[dict, dict]:
    rep = json.loads((out / "report.json").read_text())
    logs = {}
    for u in rep["units"]:
        log = ""
        for s in ("stdout", "stderr"):
            if u.get(s) and (out / u["id"] / Path(u[s]).name).is_file():
                log += (out / u["id"] / Path(u[s]).name).read_text(errors="replace") + "\n"
        logs[u["id"]] = {"status": u["status"], "log": log, "job": job, "unit": u["id"]}
    return rep, logs


def unit_ids() -> dict[str, tuple[str, str]]:
    """Unit id -> (bundle log kind, point id)."""
    ids = {"pt-" + r.point_id(*p): ("point", r.point_id(*p)) for p in GRID}
    ids |= {"mc-" + r.point_id(*p): ("mismatch", r.point_id(*p)) for p in CELLS}
    ids |= {"plant-" + r.point_id(*p): ("planted", r.point_id(*p)) for p in r.PLANT_POINTS}
    return ids


#: Report names of a first job: ``run_ocp.py`` writes ``all``, ``merge.py`` ``points``.
FIRST_JOB = ("all", "points")


def load_record(bundle: Path) -> tuple[dict, dict]:
    reports = {p.name[len("klt-sim-report-"):-len(".json.gz")]: json.loads(gzip.decompress(p.read_bytes()))
               for p in sorted(bundle.glob("klt-sim-report-*.json.gz"))}
    results = bundle / "results.json"
    sources = json.loads(results.read_text()).get("log_sources", {}) if results.is_file() else {}
    logs = {}
    for unit, (kind, pid) in unit_ids().items():
        log = gzip.decompress((bundle / "logs" / f"{kind}-{pid}.log.gz").read_bytes()).decode()
        if unit in sources:
            logs[unit] = {**sources[unit], "log": log, "unit": unit}
            continue
        # records without ``log_sources``: the last passing job, else the first that ran it
        ran = [(job, u["status"]) for job, rep in reports.items() for u in rep["units"] if u["id"] == unit]
        ran.sort(key=lambda x: (x[0] not in FIRST_JOB, x[0]))
        job, status = next((x for x in reversed(ran) if x[1] == "pass"), ran[0])
        logs[unit] = {"status": status, "log": log, "job": job, "unit": unit}
    return reports, logs


def usefulness(unit: str, entry: dict) -> tuple:
    """Rank of one job's result for a unit; an empty failed retry ranks lowest."""
    vals = r.values(entry["log"])
    measured = len(r.analyze_mc(entry["log"])) if unit.startswith("mc-") else int("i_trip" in vals)
    enough = measured > (1 if unit.startswith("mc-") else 0)
    return enough, entry["status"] == "pass", measured, len(vals)


def dynamic_names(log: str) -> set[str]:
    """Values only a point's dynamic run prints, including its stress screens."""
    return {n for n in r.values(log)
            if n.split("_")[0] in (*r.RAMPS, "nrm", *r.ABOVE)
            or n.startswith("s__") and r.run_of(n.split("__")[1]) == "dynamic"}


def adopt(logs: dict, extra: dict) -> None:
    """Take a later job's unit only if it is at least as useful. A static-only
    point retry must not drop the dynamic values of an interrupted log: that log
    is then kept ahead of the retry's, whose values win where both have one."""
    for unit, entry in extra.items():
        old = logs.get(unit)
        if old is not None and usefulness(unit, entry) < usefulness(unit, old):
            continue
        if old is not None and unit.startswith("pt-") and dynamic_names(old["log"]) - dynamic_names(entry["log"]):
            entry = {**entry, "log": old["log"] + "\n" + entry["log"],
                     "also_from": [*old.get("also_from", []), {"job": old["job"], "status": old["status"]}]}
        logs[unit] = entry


def published(job_id: str) -> str | None:
    """Newest published record whose first fleet job is ``job_id``."""
    found = []
    for md in (r.EXPERIMENT / "records").glob("*.md"):
        for name in FIRST_JOB:
            report = r.EXPERIMENT / "corners" / md.stem / f"klt-sim-report-{name}.json.gz"
            if report.is_file():
                rep = json.loads(gzip.decompress(report.read_bytes()))
                if rep["environment"]["remote"]["job_id"] == job_id:
                    found.append(md.stem)
    return max(found, default=None)


def build(reports: dict, logs: dict, files: dict, planted_prediction: Path, draws: int,
          commands: list[str], supersedes: str | None) -> str:
    st_logs = {r.point_id(*p): logs["pt-" + r.point_id(*p)] for p in GRID}
    mc_logs = {r.point_id(*p): logs["mc-" + r.point_id(*p)] for p in CELLS}
    pl_logs = {r.point_id(*p): logs["plant-" + r.point_id(*p)] for p in r.PLANT_POINTS}
    st = {p: r.values(st_logs[r.point_id(*p)]["log"]) for p in GRID}
    pins = r.toolchain_mod.load_pins(r.SIM_DIR)
    ocp_record.check_simulator(reports, [st_logs, mc_logs, pl_logs], pins)
    git = r.git_provenance(r.REPO)
    rid, bundle = r.reserve_record_id(r.REPO, r.EXPERIMENT, git=git)

    class Args:
        pass

    Args.draws = draws
    try:
        shutil.copyfile(planted_prediction, bundle / "planted-prediction.json")
        ocp_record.write(Args, rid, bundle, git, pins, GRID, CELLS, st, st, st_logs, mc_logs, pl_logs,
                         r.planted_predictions(st), reports, files, commands, supersedes)
    except BaseException as exc:
        r.mark_incomplete(bundle, f"{type(exc).__name__}: {exc}")
        raise
    r.finalize_bundle(bundle)
    return rid


def from_record(old: str) -> str:
    bundle = r.EXPERIMENT / "corners" / old
    prior = json.loads((bundle / "results.json").read_text())
    reports, logs = load_record(bundle)
    files = {n: (bundle / "frozen" / n).read_text() for n in NETLISTS}
    # the decks were generated by the scripts of the first record in the chain
    root, parent = old, prior.get("supersedes")
    while parent:
        root = parent
        parent = json.loads((r.EXPERIMENT / "corners" / root / "results.json").read_text()).get("supersedes")
    jobs = [f"# fleet job {n}: {rep['environment']['remote']['job_id']} (decks: scripts in corners/{root}/frozen/)"
            for n, rep in reports.items()]
    return build(reports, logs, files, bundle / "planted-prediction.json", prior["mismatch"][0]["requested"],
                 ["python3 sim/ocp/run_ocp.py", *jobs, f"python3 sim/ocp/merge.py --from-record {old}"], old)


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
    first_report, logs = load(first_work / "ocp-out", "points")
    draws = requested_draws(first_work, "ocp")
    for unit, entry in logs.items():
        if unit.startswith("mc-"):
            entry["requested"] = draws

    reports = {"points": first_report}
    commands = ["python3 sim/ocp/run_ocp.py"]
    if static != "-":
        reports["static-supplement"], extra = load(Path(static) / "static-out", "static-supplement")
        adopt(logs, extra)
        commands.append("python3 sim/ocp/supplement.py static <first workspace>")
    if mc != "-":
        reports["mismatch"], extra = load(Path(mc) / "mc-out", "mismatch")
        retry = requested_draws(Path(mc), "mc")
        adopt(logs, {k: {**v, "requested": retry} for k, v in extra.items()})
        commands.append("python3 sim/ocp/supplement.py mc <first workspace>")
    commands.append(f"python3 sim/ocp/merge.py <first workspace> {'<static>' if static != '-' else '-'} "
                    f"{'<mc>' if mc != '-' else '-'}")
    files = {n: (first_work / "ocp" / n).read_text() for n in NETLISTS}
    # the first run reserved its bundle, holding the prediction, under the workspace's record id
    planted = r.EXPERIMENT / "corners" / "-".join(first_work.name.split("-")[1:4]) / "planted-prediction.json"
    return build(reports, logs, files, planted, draws, commands,
                 published(reports["points"]["environment"]["remote"]["job_id"]))


def main() -> None:
    if sys.argv[1] == "--from-record":
        print(from_record(sys.argv[2]))
    else:
        print(from_workspaces(*sys.argv[1:4]))


if __name__ == "__main__":
    main()
