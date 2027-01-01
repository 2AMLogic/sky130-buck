"""Command-line entry point wiring the generic core together.

GENERIC CORE. Three subcommands, each a thin driver over the modules next to
this file:

    list      discover(sim/) and print every experiment with a testbench
    run       load a testbench, select its corners (--corners if given, else
              the manifest's ``corners``, else corners.DEFAULT_CORNER_SET),
              resolve the PDK, check toolchain pins, build the PVT grid, run
              it, and (unless --no-write) write an append-only Markdown
              record. Selection is validated before anything is written, and
              a recorded run that is a subset of the mandated PVT matrix is
              refused unless --subset-reason gives a nonblank reason. A
              recorded run first reserves its record id by creating
              corners/<record-id>/, so each point's raw log and composed deck
              land in a bundle no other run shares; a bundle whose record was
              never written keeps an INCOMPLETE marker instead of being
              deleted
    selftest  run a testbench's selected corners (same selection rule as
              ``run``; needs >= 2 distinct corners) twice -- once normally,
              once sabotaged (corners.sabotage) -- and fail if the sabotaged
              run's per-axis sensitivity does not collapse. This is the
              harness's own negative control; see corners.sabotage's
              docstring for what it catches. Runs the same toolchain pin
              preflight as ``run`` (after corner/PDK resolution, before any
              workspace or grid); --allow-toolchain-drift overrides drift
              with a printed warning but never malformed pins.

One block-specific subcommand is added on top (the EXTENSION POINT below,
exercised): ``smoke`` runs the ideal-switch smoke bench of sim/common/
through buck.run_smoke, which skips with an explicit reason when the pinned
PDK or ngspice is not installed.

Scratch workspaces: every ``run`` / ``selftest`` invocation simulates in its
own freshly created directory under the scratch parent -- ``--workdir`` when
given (relative paths resolve against the caller's cwd), else
``sim/<slug>/_build/`` (run) or ``sim/<slug>/_selftest/`` (selftest). Two
concurrent invocations of the same experiment therefore never share a deck,
log or simulator output file, while per-point filenames inside one
invocation's workspace stay ``<corner-id>.*``. Workspaces are kept after the
run (its location is printed) so failed runs stay diagnosable; nothing a
record links to lives there, so a workspace no run is using can be deleted
at any time.

EXTENSION POINT: a block wanting additional CLI flags (e.g.
``--allow-toolchain-drift``'s sibling for a block-specific override, or a
flag surfacing an extension corner set by name) should add a subparser here
that imports and calls into this module's functions rather than duplicating
them -- see gf180-sar-adc's harness/cli.py, which is this file's fuller,
block-specific descendant.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import difflib
import sys
import tempfile
from pathlib import Path

from . import HARNESS_VERSION
from . import buck as buck_mod
from . import erroramp as erroramp_mod
from . import gatedrive as gatedrive_mod
from . import oscillator as oscillator_mod
from . import powerstage as powerstage_mod
from . import toolchain as toolchain_mod
from . import vdrv as vdrv_mod
from .corners import (
    Corner,
    CornerSelectionError,
    DuplicateArtifactError,
    build_grid,
    check_unique_artifact_ids,
    parse_corner_list,
    resolve_corners,
    sabotage,
    select_corner_names,
    supply_points,
)
from .pdk import Pdk, PdkConfigError, PdkNotFound, find_pdk
from .report import (
    RECORDS_DIR,
    RecordExists,
    analyze_results,
    axis_sensitivity,
    build_record,
    describe_failure,
    finalize_bundle,
    git_provenance,
    mark_incomplete,
    subset_reason_ok,
    reconcile_results,
    record_exists,
    reserve_record_id,
    write_netlist_snapshot,
    write_record,
)
from .runner import NgspiceMissing, absolute_path, ngspice_version, run_grid
from .testbench import discover, freeze, load

SIM_DIR = Path(__file__).resolve().parent.parent


def cmd_list(args: argparse.Namespace) -> int:
    experiments = discover(SIM_DIR)
    if not experiments:
        print("no experiments with a testbench/tb.json under sim/ yet")
        return 0
    for path in experiments:
        print(path.name)
    return 0


def _resolve_pdk() -> Pdk | None:
    try:
        return find_pdk(SIM_DIR)
    except (PdkNotFound, PdkConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return None


def _select_corners(args: argparse.Namespace, tb) -> list[Corner] | None:
    """Resolve the run's corner selection, or print why not and return None.

    ``--corners`` (when given) overrides the manifest; otherwise the
    testbench manifest's ``corners`` is used (which itself defaults to
    corners.DEFAULT_CORNER_SET when the manifest omits it). Called before
    PDK resolution, simulator launch, or any evidence write, so a bad
    selection costs nothing.
    """
    try:
        cli_names = parse_corner_list(args.corners) if args.corners is not None else None
        return resolve_corners(select_corner_names(cli_names, tb.corners))
    except CornerSelectionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return None


def _allocate_workspace(parent: Path | str, kind: str) -> Path | None:
    """Create this invocation's exclusive scratch workspace under ``parent``.

    ``parent`` is ``--workdir`` (or the experiment's default scratch root);
    it is created if missing and made absolute against the caller's cwd.
    The workspace itself is ``<parent>/<kind>-<UTC timestamp>-<random>/``,
    created atomically by :func:`tempfile.mkdtemp`, so concurrent
    invocations sharing a parent each get a directory no other run writes
    to. Called once per invocation, before any record is reserved or
    simulator worker started; returns ``None`` (after printing why) if the
    workspace cannot be created.
    """
    parent = absolute_path(parent)
    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    try:
        parent.mkdir(parents=True, exist_ok=True)
        workspace = Path(tempfile.mkdtemp(prefix=f"{kind}-{stamp}-", dir=parent))
    except OSError as exc:
        print(f"error: could not create a scratch workspace under {parent}: {exc}",
              file=sys.stderr)
        return None
    print(f"scratch workspace: {workspace}")
    return workspace


#: Subdirectory (of the evidence bundle or scratch workspace) holding the
#: run's frozen copy of the manifest and netlist fragment.
FROZEN_DIRNAME = "frozen"


def _freeze_inputs(tb, destination: Path) -> bool:
    """Freeze ``tb``'s captured inputs into ``destination``; False (after
    printing why) if that fails. Nothing has been simulated yet."""
    try:
        freeze(tb, destination)
    except OSError as exc:
        print(f"error: could not freeze testbench inputs into {destination}: {exc}",
              file=sys.stderr)
        return False
    return True


def _supersedes_ok(tb, supersedes: str) -> bool:
    """Does a *recorded* run's ``--supersedes`` name a prior record?

    ``supersedes`` is the append-only evidence trail's only link from a
    correction to the record it replaces, and a record cannot be edited
    once written, so a dangling reference would be permanent. Blank means
    "no supersession". Otherwise the (already stripped) value must name a
    finished Markdown record of this same experiment
    (report.record_exists: ``records/<id>.md`` only -- a snapshot or bundle
    alone does not count, and a malformed id never reaches a path join).
    On failure print the nearest existing ids and return False; nothing is
    auto-corrected. Called before any workspace is allocated, bundle
    reserved, or simulator worker launched. Disposable runs (--no-write /
    --sabotage) never reach this check.
    """
    if not supersedes or record_exists(tb.experiment_dir, supersedes):
        return True
    records_dir = tb.experiment_dir / RECORDS_DIR
    known = sorted(p.stem for p in records_dir.glob("*.md")) if records_dir.is_dir() else []
    if not known:
        hint = "this experiment has no records yet"
    else:
        near = difflib.get_close_matches(supersedes, known, n=3)
        hint = ("nearest existing records: " + ", ".join(near)) if near else \
            ("no similar record id; most recent: " + ", ".join(known[-3:]))
    print(f"error: --supersedes {supersedes!r} does not name an existing record in "
          f"{records_dir} ({hint}); nothing was simulated", file=sys.stderr)
    return False


def _toolchain_preflight(
    pdk, allow_drift: bool, warn_on_override: bool = False
) -> "int | tuple[str, dict]":
    """Shared pin preflight for ``run`` and ``selftest``.

    Returns ``(ngspice_version, toolchain_summary)`` when simulation may
    proceed, else the exit code to return (diagnostic already printed).
    Malformed pins are never bypassable; drift is refused unless
    ``allow_drift``. Absent pin files keep the unpinned semantics.
    ``warn_on_override`` prints the drift when it is overridden (for
    commands with no saved Environment section to record it in).
    """
    try:
        ngspice = ngspice_version()
    except NgspiceMissing as exc:
        print(str(exc), file=sys.stderr)
        return 1

    try:  # a malformed pin file must not read as a satisfied toolchain
        pins = toolchain_mod.load_pins(SIM_DIR)
    except toolchain_mod.PinsError as exc:
        print(f"error: invalid toolchain pins: {exc}\n"
              "Fix sim/toolchain.json (or remove the bad key); nothing was simulated.",
              file=sys.stderr)
        return 1
    drifts = toolchain_mod.check(pdk.version, ngspice, sys.version.split()[0], pins)
    if drifts and not allow_drift:
        print(toolchain_mod.format_drifts(drifts), file=sys.stderr)
        return 3
    if drifts and warn_on_override:
        print("warning: --allow-toolchain-drift given; proceeding on a toolchain that "
              "does not match sim/toolchain.json. This result is qualified by the "
              "drift below.", file=sys.stderr)
        for drift in drifts:
            print(f"  - {drift}", file=sys.stderr)
    return ngspice, toolchain_mod.summary(drifts, pins, allowed=allow_drift)


def cmd_run(args: argparse.Namespace) -> int:
    try:
        tb = load(args.experiment)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    corners = _select_corners(args, tb)
    if corners is None:
        return 2

    pdk = _resolve_pdk()
    if pdk is None:
        return 1

    pre = _toolchain_preflight(pdk, args.allow_toolchain_drift)
    if isinstance(pre, int):
        return pre
    ngspice, tc_summary = pre

    if args.sabotage:
        corners = sabotage(corners)
        args.no_write = True  # a sabotaged run must never enter the evidence tree

    temperatures = tb.temperatures_c
    supplies = supply_points(tb.nominal_supply_v, tb.supply_tolerance)
    points = build_grid(corners, temperatures, supplies)
    try:  # before any record/bundle is reserved or worker launched
        check_unique_artifact_ids(points)
    except DuplicateArtifactError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not args.no_write and not subset_reason_ok(tb, points, getattr(args, "subset_reason", "")):
        return 2
    args.supersedes = (args.supersedes or "").strip()
    if not args.no_write and not _supersedes_ok(tb, args.supersedes):
        return 2

    started = _dt.datetime.now(_dt.timezone.utc)
    git = git_provenance(SIM_DIR.parent)

    # This invocation's own scratch workspace (see the module docstring),
    # allocated before any record is reserved so a failure here leaves
    # nothing behind that looks like evidence.
    workdir = _allocate_workspace(
        args.workdir or tb.experiment_dir / "_build",
        "sabotage" if args.sabotage else "nowrite" if args.no_write else "run",
    )
    if workdir is None:
        return 1
    if args.no_write:
        # Disposable run: decks, logs and the frozen inputs stay in the
        # workspace, nothing is reserved or recorded.
        if not _freeze_inputs(tb, workdir / FROZEN_DIRNAME):
            return 1
        return _simulate_and_record(
            args, tb, pdk, points, workdir, None,
            started, git, ngspice, tc_summary, record_id=None,
        )

    # Recorded run: reserve the record id -- and with it the evidence bundle
    # corners/<record-id>/ -- *before* simulating, so every raw log and deck
    # lands in a directory this run alone owns and no later run overwrites.
    try:
        record_id, bundle = reserve_record_id(SIM_DIR.parent, tb.experiment_dir, started, git)
    except OSError as exc:
        print(f"error: could not reserve an evidence bundle: {exc}", file=sys.stderr)
        return 1
    try:
        # Freeze before any point launches: every deck includes this copy,
        # and the bundle keeps the exact inputs beside the evidence.
        if not _freeze_inputs(tb, bundle / FROZEN_DIRNAME):
            mark_incomplete(bundle, "could not freeze testbench inputs")
            return 1
        rc = _simulate_and_record(
            args, tb, pdk, points, workdir, bundle, started, git, ngspice, tc_summary,
            record_id=record_id,
        )
    except BaseException as exc:
        # Interrupted or crashed: keep the diagnostics, say plainly that this
        # bundle has no finished record, and let the exception propagate.
        mark_incomplete(bundle, f"run aborted: {type(exc).__name__}: {exc}")
        raise
    if rc is None:
        mark_incomplete(bundle, "record could not be written (see stderr of that run)")
        return 1
    finalize_bundle(bundle)
    return rc


def _simulate_and_record(
    args, tb, pdk, points, workdir, log_dir, started, git, ngspice, tc_summary, record_id
) -> int | None:
    """Run the grid and, for a recorded run (``record_id`` set), write its
    snapshot and record. Returns the exit code, or ``None`` if a reserved
    record could not be written."""
    results = run_grid(
        tb, pdk, points, workdir, jobs=args.jobs, log_dir=log_dir, num_threads=args.num_threads
    )

    if record_id is None:
        # Disposable run: the same shared analysis the record builder runs
        # (report.analyze_results) drives the diagnostics directly.
        analysis = analyze_results(tb, points, results)
        _print_diagnostics(
            analysis["n_ok"], len(results), analysis["failures"], analysis["reconciliation"]
        )
        print("--no-write (or --sabotage): nothing recorded")
        print(f"decks and logs: {workdir}")
        ok = (analysis["reconciliation"]["complete"] and not analysis["failures"]
              and analysis["n_ok"] == len(results))
        return 0 if ok else 1

    wall_seconds = (_dt.datetime.now(_dt.timezone.utc) - started).total_seconds()
    record = build_record(
        tb, pdk, points, results, ngspice, SIM_DIR.parent, record_id,
        started.isoformat(), wall_seconds, claim=args.claim or tb.claim,
        supersedes=args.supersedes or "", subset_reason=getattr(args, "subset_reason", ""),
        git=git, toolchain=tc_summary, evidence_dir=log_dir,
    )
    # The record already carries the run's one analysis (build_record ran
    # it); print its failures and reconciliation so the terminal output,
    # exit status and saved evidence cannot disagree.
    _print_diagnostics(
        record["grid"]["points_ok"], len(results),
        record["checks"]["failures"], record["reconciliation"],
    )
    try:
        write_netlist_snapshot(tb, tb.experiment_dir, record_id)
        path = write_record(record, tb.experiment_dir)
    except RecordExists as exc:
        print(f"error: {exc}", file=sys.stderr)
        return None
    print(f"wrote {path}")
    print(f"raw logs and decks: {log_dir}")
    # The exit status is the record's verdict, so the two cannot disagree.
    return 0 if record["status"] in PASSING_STATUSES else 1


#: Record verdicts a recorded `run` exits 0 for (``error`` / ``fail`` exit 1).
PASSING_STATUSES = frozenset({"pass", "characterized"})


def _print_diagnostics(n_ok: int, n_results: int, failures, reconciliation: dict) -> None:
    """A run's terminal diagnostics, printed from one shared analysis: a
    disposable run from its own report.analyze_results call, a recorded run
    from the record that analysis already produced."""
    print(f"{n_ok}/{n_results} points ok")
    for failure in failures:
        print(f"FAIL: {describe_failure(failure)}", file=sys.stderr)
    _print_reconciliation(reconciliation)


def _print_reconciliation(reconciliation: dict) -> None:
    """Explain, on stderr, why a result set does not match its grid."""
    if reconciliation["complete"]:
        return
    print(f"ERROR: results do not reconcile with the requested grid "
          f"({reconciliation['results']} result(s) for "
          f"{reconciliation['requested']} requested point(s))", file=sys.stderr)
    for problem in reconciliation["problems"]:
        print(f"  - {problem}", file=sys.stderr)
    for kind in ("missing", "duplicate", "unexpected"):
        samples = reconciliation.get(f"{kind}_samples") or []
        if samples:
            shown = ", ".join(
                f"{s['corner']}/{s['temp_c']:g}C/{s['vdd']:g}V" for s in samples)
            more = reconciliation[kind] - len(samples)
            print(f"    {kind}: {shown}" + (f" (+{more} more)" if more > 0 else ""),
                  file=sys.stderr)


def _grid_incomplete(results, points, measure_names) -> str | None:
    """Why a selftest grid cannot support a sensitivity verdict, or None.

    A grid is usable only if it returned one result per requested point and
    every result is status ``ok`` with no ``missing`` and every requested
    measurement present (``axis_sensitivity`` silently drops anything else).
    """
    # Identity, not count: a duplicate replacing a missing point preserves
    # the length, so reconcile by PVT identity exactly as `run` does.
    reconciliation = reconcile_results(points, results)
    if not reconciliation["complete"]:
        return "; ".join(reconciliation["problems"])
    bad = [r for r in results if r.status != "ok"]
    if bad:
        return f"{len(bad)}/{len(results)} points did not succeed (status {bad[0].status})"
    for r in results:
        absent = sorted({*r.missing, *(n for n in measure_names if n not in r.measurements)})
        if absent:
            return f"point is missing measurements: {', '.join(absent)}"
    return None


def cmd_selftest(args: argparse.Namespace) -> int:
    """Negative-control self-test: sabotaged corners must fail sensitivity."""
    try:
        tb = load(args.experiment)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    # Same selection contract as `run`: --corners, else the manifest, else
    # the generic default -- so the negative control exercises the corners
    # the testbench actually records evidence with.
    normal = _select_corners(args, tb)
    if normal is None:
        return 2
    if len({corner.sections for corner in normal}) < 2:
        names = ", ".join(corner.name for corner in normal)
        print(f"error: selftest needs at least two corners with different model sections "
              f"to show corner switching takes effect; selection resolves to: {names}",
              file=sys.stderr)
        return 2

    pdk = _resolve_pdk()
    if pdk is None:
        return 1

    # Same pin preflight as `run`, before any workspace or grid launch.
    pre = _toolchain_preflight(pdk, args.allow_toolchain_drift, warn_on_override=True)
    if isinstance(pre, int):
        return pre

    sabotaged = sabotage(normal)
    temperatures = tb.temperatures_c
    supplies = supply_points(tb.nominal_supply_v, tb.supply_tolerance)

    normal_points = build_grid(normal, temperatures, supplies)
    sabotaged_points = build_grid(sabotaged, temperatures, supplies)

    # One exclusive workspace per invocation, with the two grids as children,
    # so concurrent selftests never share a deck.
    workdir = _allocate_workspace(args.workdir or tb.experiment_dir / "_selftest", "selftest")
    if workdir is None:
        return 1
    if not _freeze_inputs(tb, workdir / FROZEN_DIRNAME):
        return 1
    normal_results = run_grid(tb, pdk, normal_points, workdir / "normal", jobs=args.jobs)
    sabotaged_results = run_grid(tb, pdk, sabotaged_points, workdir / "sabotaged", jobs=args.jobs)

    measure_names = list(tb.measure)
    # Simulator failure is not a collapsed sensitivity: both grids must be
    # complete and successful before process movement is judged. Scratch
    # dirs are kept for diagnosis.
    for label, results, points in (
        ("normal", normal_results, normal_points),
        ("sabotaged", sabotaged_results, sabotaged_points),
    ):
        problem = _grid_incomplete(results, points, measure_names)
        if problem:
            print(f"FAIL: {label} grid incomplete or failed — {problem}; "
                  f"diagnostics kept in {workdir}", file=sys.stderr)
            return 1
    normal_sensitivity = axis_sensitivity(normal_results, measure_names)
    sabotaged_sensitivity = axis_sensitivity(sabotaged_results, measure_names)

    process_moved_normally = any(
        (normal_sensitivity.get(name) or {}).get("process", {}).get("max_pct") not in (None, 0)
        for name in measure_names
    )
    process_moved_sabotaged = any(
        (sabotaged_sensitivity.get(name) or {}).get("process", {}).get("max_pct") not in (None, 0)
        for name in measure_names
    )

    # Sabotage keeps corner names, so a verifiable process comparison still
    # shows >= 2 levels; a measure with a zero mean has no defined spread, so
    # at least one measure must yield a measured (possibly zero) spread.
    sab_process = [(sabotaged_sensitivity.get(n) or {}).get("process", {}) for n in measure_names]
    if any(p.get("levels", 0) < 2 for p in sab_process) or all(
        p.get("max_pct") is None for p in sab_process
    ):
        print("FAIL: sabotaged grid has no measurable process comparison "
              "(fewer than two process levels or no defined spread)", file=sys.stderr)
        return 1
    if not process_moved_normally:
        print("FAIL: process corner had no measurable effect even without sabotage — "
              "the corner sweep may not be taking effect at all", file=sys.stderr)
        return 1
    if process_moved_sabotaged:
        print("FAIL: sabotaged run still shows process-corner sensitivity — corner "
              "switching is not taking effect (every corner simulated as typical)",
              file=sys.stderr)
        return 1
    print("ok: corner switching demonstrably changes the simulated result")
    return 0


def cmd_erroramp(args: argparse.Namespace) -> int:
    """Characterize the design/ error amplifier (sim/error_amp/) and write its record.

    ``--backend batch`` (default) runs every point's deck on the fleet through
    ``klt sim``; ``local`` is the harness's own ngspice, for a single-point
    probe. ``--quick`` runs the three axis-extreme points and writes nothing.
    """
    if args.corners is not None:
        try:
            corners = parse_corner_list(args.corners)
        except CornerSelectionError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    else:
        corners = list(erroramp_mod.PROCESS_CORNERS)
    return erroramp_mod.run_erroramp(
        backend=args.backend,
        quick=args.quick,
        corners=corners,
        workdir=args.workdir or None,
        allow_toolchain_drift=args.allow_toolchain_drift,
        require_pdk=args.require_pdk,
        capacity_wait_s=args.wait_for_capacity,
    )


def cmd_erroramp_offset(args: argparse.Namespace) -> int:
    """Run the error-amplifier offset mismatch cell (sim/error_amp_offset/) and
    write its record: N >= 300 draws of ``tt_mm`` at 27 C / 1.80 V with 0.6 V
    common mode, and the same seeds with mismatch off, on the fleet."""
    return erroramp_mod.run_offset_mc(
        backend=args.backend,
        n=args.n,
        seed0=args.seed,
        workdir=args.workdir or None,
        allow_toolchain_drift=args.allow_toolchain_drift,
        require_pdk=args.require_pdk,
        capacity_wait_s=args.wait_for_capacity,
    )


def cmd_oscillator(args: argparse.Namespace) -> int:
    """Characterize the design/ oscillator and PWM ramp (sim/oscillator/)."""
    return oscillator_mod.run(quick=args.quick, capacity_wait_s=args.wait_for_capacity, workdir=args.workdir,
                              allow_toolchain_drift=args.allow_toolchain_drift, resume=args.resume)


def cmd_powerstage(args: argparse.Namespace) -> int:
    """Characterize the design/ half bridge (sim/powerstage/) and write its record.

    ``--backend batch`` (default) runs every point's deck on the fleet through
    ``klt sim``; ``local`` is the harness's own ngspice, for a single-point
    probe. ``--quick`` runs the three DR-0001 comparison points and writes
    nothing; ``--plant-overvoltage V`` lifts the LS gate by V while on (the
    circuit-level negative control of the stress check) and writes nothing.
    """
    if args.corners is not None:
        try:
            corners = parse_corner_list(args.corners)
        except CornerSelectionError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    else:
        corners = list(buck_mod.PROCESS_CORNERS)
    return powerstage_mod.run_powerstage(
        backend=args.backend,
        quick=args.quick,
        corners=corners,
        workdir=args.workdir or None,
        allow_toolchain_drift=args.allow_toolchain_drift,
        require_pdk=args.require_pdk,
        plant_v=args.plant_overvoltage,
        capacity_wait_s=args.wait_for_capacity,
        jobs=args.jobs,
    )


def cmd_gatedrive(args: argparse.Namespace) -> int:
    """Characterize the design/ gate driver driving the half bridge
    (sim/gatedrive/). A full klt sim run writes a record."""
    return gatedrive_mod.run_gatedrive(
        backend=args.backend,
        quick=args.quick,
        plant=args.plant_no_deadtime,
        workdir=args.workdir,
        resume=args.resume,
        allow_toolchain_drift=args.allow_toolchain_drift,
        capacity_wait_s=args.wait_for_capacity,
        jobs=args.jobs,
    )


def _int_at_least(minimum: int):
    """argparse type: an integer >= minimum, else a usage error (exit 2)."""
    def parse(text: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"invalid integer value: {text!r}") from None
        if value < minimum:
            raise argparse.ArgumentTypeError(f"must be >= {minimum} (got {value})")
        return value
    return parse


def cmd_smoke(args: argparse.Namespace) -> int:
    """Run the ideal-switch smoke bench (sim/common/) and grade every point.

    The selection rule is ``run``'s: ``--corners`` when given, else the five
    process corners. ``--full`` runs the whole process x temperature x VIN
    grid; the default is the quick subset. With neither the pinned PDK nor
    ngspice installed the command prints its skip reason and exits 0
    (``--require-pdk`` makes that exit 1).
    """
    try:
        corners = (
            parse_corner_list(args.corners) if args.corners is not None
            else list(buck_mod.PROCESS_CORNERS)
        )
    except CornerSelectionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return buck_mod.run_smoke(
        quick=not args.full,
        corners=corners,
        workdir=args.workdir or None,
        allow_toolchain_drift=args.allow_toolchain_drift,
        require_pdk=args.require_pdk,
    )


def cmd_vdrv(args: argparse.Namespace) -> int:
    """Run one VDRV-clamp experiment (sim/vdrv-clamp/, design/vdrv_clamp.sch)
    over its declared grid and write its append-only record."""
    corners = parse_corner_list(args.corners) if args.corners is not None else None
    return vdrv_mod.run_experiment(
        args.experiment,
        jobs=args.jobs,
        corners=corners,
        no_write=args.no_write,
        workdir=args.workdir or None,
        allow_toolchain_drift=args.allow_toolchain_drift,
        backend=args.backend,
        capacity_wait_s=args.wait_for_capacity,
        supersedes=args.supersedes.strip(),
        subset_reason=args.subset_reason.strip(),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sim-harness", description=__doc__)
    parser.add_argument("--version", action="version", version=f"sim-harness-core {HARNESS_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list experiments with a testbench")
    p_list.set_defaults(func=cmd_list)

    p_run = sub.add_parser("run", help="run a testbench's PVT grid")
    p_run.add_argument("experiment", help="sim/<experiment-slug>/ (or its testbench/ dir)")
    p_run.add_argument("--corners", default=None,
                       help="comma-separated corner or corner-set names; overrides the "
                            "manifest's 'corners' (default: the manifest's selection)")
    p_run.add_argument("--jobs", type=_int_at_least(1), default=1)
    p_run.add_argument("--num-threads", type=_int_at_least(0), default=0)
    p_run.add_argument("--workdir", default="",
                       help="parent directory for this run's own scratch workspace "
                            "(default: sim/<slug>/_build/)")
    p_run.add_argument("--claim", default="")
    p_run.add_argument("--supersedes", default="")
    p_run.add_argument("--subset-reason", default="",
                       help="why this recorded run covers only part of the mandated PVT "
                            "matrix; required (nonblank) for a recorded subset, recorded "
                            "verbatim beside the subset warning; not needed for a "
                            "full-matrix, --no-write or --sabotage run")
    p_run.add_argument("--no-write", action="store_true", help="simulate but write no record")
    p_run.add_argument("--sabotage", action="store_true",
                        help="force every corner to typical (implies --no-write)")
    p_run.add_argument("--allow-toolchain-drift", action="store_true")
    p_run.set_defaults(func=cmd_run)

    p_selftest = sub.add_parser("selftest", help="negative-control corner-switching self-test")
    p_selftest.add_argument("experiment")
    p_selftest.add_argument("--corners", default=None,
                            help="comma-separated corner or corner-set names; overrides the "
                                 "manifest's 'corners' (default: the manifest's selection)")
    p_selftest.add_argument("--jobs", type=_int_at_least(1), default=1)
    p_selftest.add_argument("--workdir", default="",
                            help="parent directory for this selftest's own scratch "
                                 "workspace (default: sim/<slug>/_selftest/)")
    p_selftest.add_argument("--allow-toolchain-drift", action="store_true",
                            help="proceed despite toolchain drift (printed as a warning; "
                                 "malformed pins still fail)")
    p_selftest.set_defaults(func=cmd_selftest)

    p_osc = sub.add_parser("oscillator", help="characterize the design/ oscillator and PWM ramp "
                                              "(sim/oscillator/) on the fleet and write its record")
    p_osc.add_argument("--quick", action="store_true", help="one local nominal point; writes no record")
    p_osc.add_argument("--wait-for-capacity", type=_int_at_least(0), default=600, help="seconds to wait for fleet capacity")
    p_osc.add_argument("--workdir", help="scratch parent (default: sim/oscillator/_build/)")
    p_osc.add_argument("--allow-toolchain-drift", action="store_true")
    p_osc.add_argument("--resume", help="scratch workspace of an interrupted run; finished jobs are reused")
    p_osc.set_defaults(func=cmd_oscillator)

    p_ps = sub.add_parser("powerstage", help="characterize the design/ half bridge "
                                               "(sim/powerstage/) and write its record")
    p_ps.add_argument("--backend", choices=("batch", "local"), default="batch",
                      help="batch: klt sim on the fleet (default); local: the harness's own ngspice")
    p_ps.add_argument("--quick", action="store_true",
                      help="run the three DR-0001 comparison points and write no record")
    p_ps.add_argument("--corners", default=None, help="comma-separated corner or corner-set names "
                                                       "(default: tt,ff,ss,fs,sf)")
    p_ps.add_argument("--jobs", type=_int_at_least(1), default=1, help="local backend worker count")
    p_ps.add_argument("--workdir", default="", help="parent directory for this run's scratch workspace "
                                                     "(default: sim/powerstage/_build/)")
    p_ps.add_argument("--wait-for-capacity", type=_int_at_least(0), default=600,
                      help="seconds to wait for fleet capacity on a batch submit (default 600)")
    p_ps.add_argument("--plant-overvoltage", type=float, default=None, metavar="VOLTS",
                      help="negative control: lift the LS gate by VOLTS while it is on; writes no record")
    p_ps.add_argument("--allow-toolchain-drift", action="store_true")
    p_ps.add_argument("--require-pdk", action="store_true",
                      help="exit 1 instead of skipping when the pinned PDK or ngspice is not installed")
    p_ps.set_defaults(func=cmd_powerstage)

    p_gd = sub.add_parser("gatedrive", help="characterize the design/ gate driver "
                                               "(sim/gatedrive/) and write its record")
    p_gd.add_argument("--backend", choices=("batch", "local-parallel", "local"), default="batch",
                      help="fleet (default), local klt sim grid, or local ngspice probe")
    p_gd.add_argument("--jobs", type=_int_at_least(1), help="worker count for local-parallel")
    p_gd.add_argument("--quick", action="store_true",
                      help="three points at +/-250 mA; writes no record")
    p_gd.add_argument("--plant-no-deadtime", action="store_true",
                      help="negative control: remove the interlock on a scratch copy; writes no record")
    p_gd.add_argument("--workdir", default="")
    p_gd.add_argument("--resume", help="reuse verified local-parallel checkpoints from a prior scratch workspace")
    p_gd.add_argument("--wait-for-capacity", type=_int_at_least(0), default=600)
    p_gd.add_argument("--allow-toolchain-drift", action="store_true")
    p_gd.set_defaults(func=cmd_gatedrive)

    p_ea = sub.add_parser("erroramp", help="characterize the design/ error amplifier "
                                              "(sim/error_amp/) and write its record")
    p_ea.add_argument("--backend", choices=("batch", "local"), default="batch",
                      help="batch: klt sim on the fleet (default); local: the harness's own ngspice")
    p_ea.add_argument("--quick", action="store_true",
                      help="run the three axis-extreme points and write no record")
    p_ea.add_argument("--corners", default=None, help="comma-separated corner or corner-set names "
                                                       "(default: tt,ff,ss,fs,sf)")
    p_ea.add_argument("--workdir", default="", help="parent directory for this run's scratch workspace "
                                                     "(default: sim/error_amp/_build/)")
    p_ea.add_argument("--wait-for-capacity", type=_int_at_least(0), default=600,
                      help="seconds to wait for fleet capacity on a batch submit (default 600)")
    p_ea.add_argument("--allow-toolchain-drift", action="store_true")
    p_ea.add_argument("--require-pdk", action="store_true",
                      help="exit 1 instead of skipping when the pinned PDK or ngspice is not installed")
    p_ea.set_defaults(func=cmd_erroramp)

    p_eo = sub.add_parser("erroramp-offset", help="run the error-amplifier offset mismatch cell "
                                                     "(sim/error_amp_offset/) and write its record")
    p_eo.add_argument("--backend", choices=("batch",), default="batch",
                      help="klt sim on the fleet (the only backend: a grid of 2N decks)")
    p_eo.add_argument("--n", type=_int_at_least(300), default=erroramp_mod.MC_N,
                      help="draws per cohort (default: %(default)s; spec 0.5 needs N >= 300)")
    p_eo.add_argument("--seed", type=_int_at_least(1), default=erroramp_mod.MC_SEED0,
                      help="first seed; draws use seed, seed+1, ... (default: %(default)s)")
    p_eo.add_argument("--workdir", default="", help="parent directory for this run's scratch workspace "
                                                     "(default: sim/error_amp_offset/_build/)")
    p_eo.add_argument("--wait-for-capacity", type=_int_at_least(0), default=600,
                      help="seconds to wait for fleet capacity on a batch submit (default 600)")
    p_eo.add_argument("--allow-toolchain-drift", action="store_true")
    p_eo.add_argument("--require-pdk", action="store_true",
                      help="exit 1 instead of skipping when the pinned PDK or ngspice is not installed")
    p_eo.set_defaults(func=cmd_erroramp_offset)

    p_smoke = sub.add_parser("smoke", help="run the ideal-switch smoke bench (sim/common/) "
                                           "and grade its waveform; skips without the PDK")
    p_smoke.add_argument("--full", action="store_true",
                         help="run the whole process x temperature x VIN grid (60 points) "
                              "instead of the quick subset")
    p_smoke.add_argument("--corners", default=None,
                         help="comma-separated corner or corner-set names (default: the five "
                              "process corners tt,ff,ss,fs,sf)")
    p_smoke.add_argument("--workdir", default="",
                         help="parent directory for this run's own scratch workspace "
                              "(default: sim/_smoke/)")
    p_smoke.add_argument("--allow-toolchain-drift", action="store_true",
                         help="proceed despite toolchain drift (printed; malformed pins "
                              "still fail)")
    p_smoke.add_argument("--require-pdk", action="store_true",
                         help="exit 1 instead of skipping when the pinned PDK or ngspice "
                              "is not installed")
    p_smoke.set_defaults(func=cmd_smoke)

    p_vdrv = sub.add_parser("vdrv", help="run a VDRV-clamp experiment (sim/vdrv-clamp/) "
                                          "over the C-full VIN grid and record it; one of "
                                          + ", ".join((*vdrv_mod.EXPERIMENTS, *vdrv_mod.LOOP_EXPERIMENTS)))
    p_vdrv.add_argument("experiment", choices=(*vdrv_mod.EXPERIMENTS, *vdrv_mod.LOOP_EXPERIMENTS))
    p_vdrv.add_argument("--corners", default=None,
                        help="comma-separated process corners (default: tt,ff,ss,fs,sf)")
    p_vdrv.add_argument("--jobs", type=_int_at_least(1), default=1)
    p_vdrv.add_argument("--workdir", default="",
                        help="parent directory for this run's scratch workspace "
                             "(default: sim/vdrv-clamp/_build/)")
    p_vdrv.add_argument("--no-write", action="store_true", help="simulate but write no record")
    p_vdrv.add_argument("--allow-toolchain-drift", action="store_true")
    p_vdrv.add_argument("--backend", choices=("batch", "local"), default="batch",
                        help="batch: klt sim on the Spot fleet (default); local: ngspice here")
    p_vdrv.add_argument("--wait-for-capacity", type=_int_at_least(0), default=600)
    p_vdrv.add_argument("--supersedes", default="", help="id of the record this run supersedes")
    p_vdrv.add_argument("--subset-reason", default="", help="why a reduced grid is being recorded")
    p_vdrv.set_defaults(func=cmd_vdrv)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
