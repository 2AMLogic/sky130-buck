#!/usr/bin/env python3
"""Write one record from a first run and its supplement jobs:
``merge.py <first workspace> <static workspace or -> <mc workspace or ->``."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_ocp as r  # noqa: E402
import ocp_record  # noqa: E402


def load(out: Path) -> tuple[dict, dict]:
    rep = json.loads((out / "report.json").read_text())
    logs = {}
    for u in rep["units"]:
        log = ""
        for s in ("stdout", "stderr"):
            if u.get(s) and (out / u["id"] / Path(u[s]).name).is_file():
                log += (out / u["id"] / Path(u[s]).name).read_text(errors="replace") + "\n"
        logs[u["id"]] = {"status": u["status"], "log": log}
    return rep, logs


def main() -> None:
    first, static, mc = sys.argv[1:4]
    rid = "-".join(Path(first).name.split("-")[1:4])
    reports, logs = {}, {}
    reports["points"], logs = load(Path(first) / "ocp-out")
    if static != "-":
        reports["static-supplement"], extra = load(Path(static) / "static-out")
        logs.update({k: v for k, v in extra.items() if logs.get(k, {}).get("status") != "pass"})
    draws = 100
    if mc != "-":
        reports["mismatch"], extra = load(Path(mc) / "mc-out")
        logs.update(extra)
        draws = 40
    grid = [(c, t, v) for c in r.PROCESS for t in r.TEMPS for v in r.VINS]
    cells = [(c, t, r.MC_VIN) for c in r.MC_CORNERS for t in r.TEMPS]
    st_logs = {r.point_id(*p): logs["pt-" + r.point_id(*p)] for p in grid}
    mc_logs = {r.point_id(*p): logs["mc-" + r.point_id(*p)] for p in cells}
    plant = [("tt", 27.0, 3.3), ("ss", 125.0, 3.0), ("ff", -40.0, 5.5)]
    pl_logs = {r.point_id(*p): logs["plant-" + r.point_id(*p)] for p in plant}
    st = {p: r.values(st_logs[r.point_id(*p)]["log"]) for p in grid}
    dy = {p: st[p] for p in grid if "i_trip" in st[p]}
    predicted = {}
    for p in plant:
        s = st[p]
        i_os = (s["vm_trip"] - s["vs_trip"]) / (s["vm_trip"] / s["i_trip"])
        predicted[r.point_id(*p)] = (s["i_trip"] - i_os) / 2 + i_os
    short = rid.split("-")[-1]
    git = {"short": short, "dirty": False}
    files = {n: (Path(first) / "ocp" / n).read_text()
             for n in ("half_bridge.spice", "ocp.spice", "ocp_planted.spice", "half_bridge_mm.spice")}
    bundle = r.EXPERIMENT / "corners" / rid
    for stale in ("logs", "frozen"):
        if (bundle / stale).exists():
            raise SystemExit(f"{bundle / stale} exists; refusing to overwrite a bundle")

    class Args:
        pass

    Args.draws = draws
    pins = r.toolchain_mod.load_pins(r.SIM_DIR)
    ocp_record.write(Args, rid, bundle, git, pins, grid, cells, st, dy, st_logs, mc_logs, pl_logs, predicted,
                     reports, files)
    r.finalize_bundle(bundle)
    print(rid)


if __name__ == "__main__":
    main()
