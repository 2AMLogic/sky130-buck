"""Device-recognition smoke for this block's sky130A layout flow.

Draws one 5 V thick-oxide NFET and one 5 V thick-oxide PFET with ``klt gen``,
composes them with ``klt gen-compose``, and runs the three layout/ verbs every
later runner reuses -- ``klt drc``, ``klt extract``, ``klt lvs`` -- recording
what the pinned build does with the two devices the power stage must use.

This is the layout harness's gating proof, NOT the buck's layout: no schematic
exists yet, so nothing here is DRC or LVS evidence for the block and no T1
item is claimed. What it proves, on the pinned klt build and the pinned
sky130A install, is

- the thick-oxide (``hvi``) marker binds ``sky130_fd_pr__nfet_g5v0d10v5`` and
  ``sky130_fd_pr__pfet_g5v0d10v5`` under ``klt extract --pdk``;
- ``klt lvs`` matches that layout against a reference netlist written in the
  PDK's simulation form and -- with ``compare_mos_flavour`` -- refuses a
  reference that swaps in a 1.8 V device, miswires one, or drops one;
- ``klt drc`` runs the curated sky130 deck on the stream, and the record says
  so when the answer is partial: ``clean_partial`` is recorded as
  ``clean_partial``, never as ``clean``, and it passes only when every
  unchecked rule family is one :data:`DISCLOSED_UNCHECKED` names. Neither
  verdict is a DRC sign-off.

:data:`BLOCKS` is ``(block id, cell, deck class, drain, gate, source, body)``
per device: both FETs carry the ``hvi`` marker (the 5 V-gate / 10.5 V-drain
thick-oxide domain) and a body tap ring, and every terminal gets a top-level
label (:data:`LABELS`) so extraction names every net and ``klt lvs`` has a
pin per net to anchor on. :data:`CONTROLS` maps each negative control to the
reference text that plants the fault and to the string a rejection must carry
to be read as that fault. :data:`DISCLOSED_UNCHECKED` is the rule families,
by ``coverage.skipped`` id, that a ``clean_partial`` may leave unchecked; any
other fails the gate until it has been read and disclosed here and in
``layout/README.md``.

Every gate is a pure function of one ``klt`` report (:func:`gen_problems`,
:func:`compose_problems`, :func:`drc_problems`, :func:`extract_problems`,
:func:`lvs_problems`), so the tests re-derive each committed verdict from the
raw report beside it without ``klt``.

Every verdict is recorded with the raw reports, the stream, the reference
netlists and the request documents under ``layout/smoke/reports/<record-id>/``.
Records are append-only: a run never overwrites one, and a run that replaces
an earlier record as the current evidence names it (``--supersedes``) and says
why (``--because``).

    python3 layout/smoke/run_smoke.py                 # run, write a record
    python3 layout/smoke/run_smoke.py --supersedes ID --because TEXT
    python3 layout/smoke/run_smoke.py --out DIR       # record somewhere else
    python3 layout/smoke/run_smoke.py --klt "uvx --from klayout-tools==0.10.10 klt"

Exit 0 when every gated verdict holds, 1 otherwise. The toolchain pin
(layout/toolchain_pin.py) is checked before anything is drawn: a missing,
malformed or drifted pin exits with the pin's own code (1 / 2 / 3).

Distilled from the sibling sky130-charge-pump's
``layout/smoke/run_smoke.py`` (:data:`UPSTREAM_PATTERN`), which also draws a
MiM capacitor and runs the PDK's native decks; read there for those.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAYOUT_DIR = HERE.parent
ROOT = LAYOUT_DIR.parent
sys.path.insert(0, str(LAYOUT_DIR))
import toolchain_pin

UPSTREAM_PATTERN = (
    "https://github.com/2AMLogic/sky130-charge-pump/tree/main/layout/smoke/run_smoke.py"
)

REPORTS_DIR = HERE / "reports"
LATEST = REPORTS_DIR / "LATEST"
SIM_PINS = ROOT / "sim" / "toolchain.json"
PDK_VARIANT = "sky130A"
DECK = "sky130"
TOP = "smoke_devices"
KLT = ("klt",)
GENERATOR = "mos_array"

EXPECTED_MODELS = {
    "nfet": "sky130_fd_pr__nfet_g5v0d10v5",
    "pfet": "sky130_fd_pr__pfet_g5v0d10v5",
}
TERMINALS = ("d", "g", "s", "b")

BLOCKS = (
    ("nfet5v", "smoke_nfet5v", "nfet", "ND", "NG", "NS", "NB"),
    ("pfet5v", "smoke_pfet5v", "pfet", "PD", "PG", "PS", "PB"),
)

LABELS = tuple(
    (block_id, port, net)
    for block_id, _, _, d, g, s, b in BLOCKS
    for port, net in (("U0_D", d), ("U0_G", g), ("U0_S", s), ("TAP_N", b))
)

_REFERENCE_HEAD = [
    "* smoke reference: one 5 V thick-oxide NFET and one 5 V thick-oxide PFET,",
    "* written in the PDK's simulation form (X cards naming the sky130_fd_pr device",
    "* subcircuits) so `klt lvs` converts them with reference.deck = sky130.",
    ".subckt smoke_devices NB ND NG NS PB PD PG PS",
]
NFET_CARD = "X1 ND NG NS NB sky130_fd_pr__nfet_g5v0d10v5 w=1 l=0.5"
CORE_NFET_CARD = "X1 ND NG NS NB sky130_fd_pr__nfet_01v8 w=1 l=0.5"
PFET_CARD = "X2 PD PG PS PB sky130_fd_pr__pfet_g5v0d10v5 w=1 l=0.5"
MISWIRED_PFET_CARD = "X2 PD ND PS PB sky130_fd_pr__pfet_g5v0d10v5 w=1 l=0.5"


def reference_text(nfet: str = NFET_CARD, pfet: str | None = PFET_CARD) -> str:
    """The reference netlist: the NFET card, then the PFET card unless dropped."""
    cards = [nfet] + ([pfet] if pfet else [])
    return "\n".join([*_REFERENCE_HEAD, *cards, ".ends smoke_devices"]) + "\n"


CONTROLS = {
    "wrong_flavour": (
        "the NFET is a 1.8 V core device (sky130_fd_pr__nfet_01v8) where the "
        "layout drew the 5 V thick-oxide one",
        reference_text(nfet=CORE_NFET_CARD),
        "nfet__hvi",
    ),
    "wrong_connection": (
        "the PFET gate is wired to the NFET drain net (ND) instead of PG",
        reference_text(pfet=MISWIRED_PFET_CARD),
        "PG",
    ),
    "missing_device": (
        "the PFET is absent from the reference",
        reference_text(pfet=None),
        "pfet__hvi",
    ),
}

DISCLOSED_UNCHECKED = {
    'drc.unmodeled_family:["hvi"]': "thick-oxide hvi, hvdifftap, hvpoly and hv.* rules",
}

DEVICE_RULE_FAMILIES = ("hv", "hvi", "hvdifftap", "hvpoly", "hvnwel", "hvnwell")

_XCARD = re.compile(
    r"(?im)^(X\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(sky130_fd_pr__\w+)|"
    r"^(X\S+)\s+(\S+)\s+(\S+)\s+(sky130_fd_pr__\w+)"
)
_CONTINUATION = re.compile(r"(?m)^\+")
_HOST_PATH = re.compile(r"(?<![\w.])/(?:home|Users)/")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block_params(flavor: str) -> dict:
    """The ``klt gen mos_array`` params for one 1 x 0.5 um 5 V FET."""
    return {
        "w_um": 1.0,
        "l_um": 0.50,
        "rows": 1,
        "cols": 1,
        "dummy": 0,
        "flavor": flavor,
        "voltage_flavor": "hvi",
        "gate_contact": True,
        "add_guard_ring": True,
    }


def expected_devices() -> list[dict]:
    """What ``klt extract`` must report for the two drawn devices."""
    return [
        {
            "class": cls,
            "model": EXPECTED_MODELS[cls],
            "nets": dict(zip(TERMINALS, (d, g, s, b))),
        }
        for _, _, cls, d, g, s, b in BLOCKS
    ]


def compose_request() -> dict:
    return {
        "schema": "klt.gen_compose.request/1",
        "pdk": {"variant": PDK_VARIANT},
        "blocks": [
            {"id": block_id, "generator_report": f"gen_{block_id}.json"}
            for block_id, _, *_ in BLOCKS
        ],
        "placement": {
            "strategy": "row",
            "order": [block[0] for block in BLOCKS],
            "spacing_um": 2.0,
        },
        "connectivity": [],
        "pins": [{"net": net, "block": block_id, "port": port} for block_id, port, net in LABELS],
        "options": {"cell_name": TOP, "output": f"{TOP}.gds"},
    }


def lvs_request(reference: str, *, compare_flavour: bool = True) -> dict:
    """The ``klt lvs`` request every compare shares; only the reference differs."""
    options = {"anchor_top_level_pins": True}
    if compare_flavour:
        options["compare_mos_flavour"] = True
    return {
        "schema": "klt.lvs.request/1",
        "engine": "klayout",
        "portable_paths": True,
        "layout": {"file": f"{TOP}.gds", "deck": DECK, "top": TOP},
        "reference": {"netlist": reference, "top": TOP, "form": "subckt-call", "deck": DECK},
        "options": options,
    }


def parse_devices(netlist: str) -> dict[str, tuple[str, list[str]]]:
    """``instance -> (model, nets)`` for every PDK device call in a netlist."""
    found: dict[str, tuple[str, list[str]]] = {}
    for match in _XCARD.finditer(_CONTINUATION.sub(" ", netlist)):
        fields = match.groups()
        if fields[5] is not None:
            found[fields[0][1:]] = (fields[5], list(fields[1:5]))
        else:
            found[fields[6][1:]] = (fields[9], [fields[7], fields[8]])
    return found


def extracted_devices(report: object, netlist: str) -> list[dict]:
    """``{class, model, nets}`` per device: class and nets from the extract
    report, the model from the netlist it wrote for that instance."""
    if not isinstance(report, dict) or not isinstance(report.get("devices"), list):
        return []
    by_instance = parse_devices(netlist)
    devices = []
    for device in report["devices"]:
        model, nets = by_instance[device["name"]]
        if nets != [device["nets"][t] for t in TERMINALS]:
            raise ValueError(f"device {device['name']}: netlist and report disagree on nets")
        devices.append({"class": device["class"], "model": model, "nets": dict(device["nets"])})
    return devices


def _as_report(report: object) -> dict:
    return report if isinstance(report, dict) else {}


def gen_problems(report: object, code: int, cell: str, gds: Path) -> list[str]:
    """Why a ``klt gen`` report does not prove one hvi device was drawn."""
    report = _as_report(report)
    hints = report.get("drc_hints") or {}
    problems = []
    if code != 0:
        problems.append(f"exit {code}")
    if report.get("generator") != GENERATOR or report.get("cell_name") != cell:
        problems.append(f"not a {GENERATOR} report for {cell}")
    if report.get("device_count") != 1:
        problems.append(f"device_count {report.get('device_count')!r}, expected 1")
    if hints.get("voltage_flavor") != "hvi" or hints.get("voltage_flavor_mark_present") is not True:
        problems.append(f"the hvi marker is not reported present (drc_hints {hints!r})")
    if not gds.is_file():
        problems.append(f"{gds.name} was not written")
    return problems


def compose_problems(report: object, code: int, gds: Path) -> list[str]:
    """Why ``klt gen-compose`` did not place both blocks and label every net."""
    report = _as_report(report)
    pins = [
        (p.get("block"), p.get("port"), p.get("net"))
        for p in report.get("pins") or []
        if isinstance(p, dict) and p.get("labelled") is True
    ]
    problems = []
    if code != 0:
        problems.append(f"exit {code}")
    if report.get("generator") != "gen-compose" or report.get("cell_name") != TOP:
        problems.append(f"not a gen-compose report for {TOP}")
    if pins != list(LABELS):
        problems.append(f"labelled {len(pins)} of {len(LABELS)} nets, expected each of {LABELS}")
    if len(report.get("blocks") or []) != len(BLOCKS):
        problems.append(f"{len(report.get('blocks') or [])} blocks placed, expected {len(BLOCKS)}")
    if report.get("unrouted_nets") != []:
        problems.append(f"unrouted nets {report.get('unrouted_nets')!r}")
    if not gds.is_file():
        problems.append(f"{gds.name} was not written")
    return problems


def drc_problems(drc: object, commit: str | None = None) -> list[str]:
    """Why a curated ``klt drc`` report does not pass the gate; empty when it does.

    ``clean`` passes with nothing skipped. ``clean_partial`` passes when each
    skip is an unmodeled rule family listed in :data:`DISCLOSED_UNCHECKED`, so
    a partial answer can never pass as, or be recorded as, clean. Both need
    zero violations and a coverage block that says what was checked. With
    ``commit``, the report must be the curated deck on that build.
    """
    drc = _as_report(drc)
    problems = []
    status = drc.get("status")
    if status not in ("clean", "clean_partial"):
        problems.append(f"status {status!r} is neither clean nor clean_partial")
    if drc.get("violation_count") != 0 or drc.get("violations") != []:
        problems.append(f"violation_count {drc.get('violation_count')!r}, expected no violations")
    provenance = drc.get("provenance")
    deck = provenance.get("deck") if isinstance(provenance, dict) else None
    if (deck or {}).get("name") != DECK or drc.get("deck") != DECK or drc.get("top") != TOP:
        problems.append(f"not the {DECK} curated deck's report on {TOP}")
    if commit is not None and (provenance or {}).get("klt_git_commit") != commit:
        problems.append("not the pinned build's report")
    coverage = drc.get("coverage")
    if not isinstance(coverage, dict):
        return [*problems, "coverage is missing"]
    if coverage.get("known") is not True or coverage.get("nothing_checked") is not False:
        problems.append("coverage does not establish what was checked")
    if not coverage.get("checked"):
        problems.append("coverage.checked names no rule")
    for key in ("unknown", "unchecked_rules"):
        if coverage.get(key) != []:
            problems.append(f"coverage.{key} is {coverage.get(key)!r}, expected []")
    skipped = coverage.get("skipped")
    if not isinstance(skipped, list):
        return [*problems, "coverage.skipped is not a list"]
    if status == "clean" and skipped:
        problems.append("status is clean but coverage.skipped is not empty")
    if status == "clean_partial" and not skipped:
        problems.append("status is clean_partial but coverage.skipped names nothing")
    for entry in skipped:
        if not isinstance(entry, dict) or entry.get("reason") != "unmodeled_rule_family":
            shown = entry.get("id") if isinstance(entry, dict) else repr(entry)
            problems.append(f"skip {shown!r} is not an unmodeled rule family")
        elif entry.get("id") not in DISCLOSED_UNCHECKED:
            problems.append(f"undisclosed unchecked rule family: {entry.get('id')!r}")
    return problems


def extract_problems(report: object, devices: list[dict], code: int, netlist_hash: str) -> list[str]:
    """Why ``klt extract`` did not name exactly the two drawn 5 V devices."""
    report = _as_report(report)
    problems = []
    if code != 0:
        problems.append(f"exit {code}")
    if report.get("status") != "extracted":
        problems.append(f"status {report.get('status')!r}")
    if devices != expected_devices():
        problems.append(f"devices {devices}, expected exactly {expected_devices()}")
    for key in ("unsupported_devices", "unbiased_pmos_body_nets"):
        if report.get(key) != []:
            problems.append(f"{key} {report.get(key)!r}, expected []")
    if report.get("netlist_sha256") != netlist_hash:
        problems.append("netlist_sha256 is not the digest of the netlist written")
    return problems


def _lvs_errors(report: dict) -> list[dict]:
    return [m for m in report.get("mismatches") or [] if m.get("severity") == "error"]


def lvs_problems(
    report: object,
    code: int,
    *,
    expected: str,
    layout_hash: str | None,
    reference_hash: str | None,
    commit: str | None,
    fingerprint: str | None = None,
    devices: int | None = None,
    pins: int | None = None,
) -> list[str]:
    """Why a ``klt lvs`` report does not say what the smoke needs it to.

    ``expected`` is the status the compare must report. With ``fingerprint``,
    a mismatch must carry that string in an error, so a rejection is read as
    the planted fault and not as some other difference. With ``devices`` and
    ``pins``, a match must count every one of them matched.
    """
    report = _as_report(report)
    problems = []
    if code not in (0, 3):
        problems.append(f"exit {code}")
    status = report.get("status")
    if status != expected:
        problems.append(f"status {status!r}, expected {expected!r}")
    options = report.get("options")
    if not isinstance(options, dict) or options.get("compare_mos_flavour") is not True:
        problems.append("the compare did not run with compare_mos_flavour")
    if not isinstance(options, dict) or options.get("anchor_top_level_pins") is not True:
        problems.append("the compare did not run with anchor_top_level_pins")
    environment = report.get("environment")
    environment = environment if isinstance(environment, dict) else {}
    if environment.get("layout_sha256") != layout_hash:
        problems.append("the report does not hash this layout")
    if environment.get("reference_sha256") != reference_hash:
        problems.append("the report does not hash this reference")
    provenance = report.get("provenance")
    provenance = provenance if isinstance(provenance, dict) else {}
    deck = provenance.get("deck")
    if provenance.get("klt_git_commit") != commit or (deck or {}).get("name") != DECK:
        problems.append("not the curated deck's report on the pinned build")
    errors = _lvs_errors(report)
    counts = report.get("counts")
    counts = counts if isinstance(counts, dict) else {}
    if expected == "match":
        if errors or report.get("error_count") != 0:
            problems.append(f"{report.get('error_count')} error(s) in a match")
        for key, count in (("devices", devices), ("pins", pins)):
            if count is None:
                continue
            matched = (counts.get(key) or {}).get("matched")
            if matched != count:
                problems.append(f"{matched} of {count} {key} matched")
    else:
        if not errors or report.get("error_count") < 1:
            problems.append("no error was reported for the planted fault")
        if fingerprint and not any(fingerprint in json.dumps(e) for e in errors):
            problems.append(f"no error names the planted fault ({fingerprint})")
        if devices is not None and ((counts.get("devices") or {}).get("matched") or 0) >= devices:
            problems.append("every device matched despite the planted fault")
    return problems


def host_path_leaks(directory: Path, root: Path | None = None) -> list[str]:
    """Text artifacts in ``directory`` that carry an absolute host path."""
    leaks = []
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.suffix not in (".json", ".spice"):
            continue
        text = path.read_text(errors="replace")
        if _HOST_PATH.search(text) or (root is not None and str(root) in text):
            leaks.append(path.name)
    return leaks


def unmodeled_family(unmodeled: list[str], family: str) -> list[str]:
    return sorted(rule for rule in unmodeled if rule.split(".")[0] == family)


def not_transcribed(entry: dict) -> list[str]:
    """The rule ids a ``coverage.skipped`` entry lists after "Not transcribed:"."""
    _, _, tail = " ".join(entry.get("missing") or []).partition("Not transcribed:")
    return [rule.strip() for rule in tail.rstrip(".").split(",") if rule.strip()]


def verdict(name: str, ok: bool, detail: str, gated: bool = True) -> dict:
    return {"name": name, "status": "pass" if ok else "fail", "detail": detail, "gated": gated}


def outcome(leading: str, problems: list[str], code: int, err: str,
            ok_codes: tuple[int, ...] = (0,)) -> tuple[bool, str]:
    """``(ok, detail)`` for a gate: ``leading`` says what the command reported."""
    ok = not problems and code in ok_codes
    detail = leading
    if problems:
        detail += "; refused: " + "; ".join(problems)
    if err and not ok:
        detail += f"; exit {code}: {err}"
    return ok, detail


def _klt(
    klt: tuple[str, ...], args: list[str], cwd: Path, out: Path | None = None
) -> tuple[int, object, str]:
    """Run one ``klt --format json`` command in ``cwd``.

    Returns ``(exit code, parsed JSON or None, stderr)``. The raw stdout is
    kept in ``out`` when given, written before it is parsed so a report that
    cannot be parsed is still on disk.
    """
    try:
        proc = subprocess.run(
            [*klt, *args, "--format", "json"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        return 127, None, str(exc)
    if out is not None:
        out.write_text(proc.stdout, encoding="utf-8")
    try:
        parsed = json.loads(proc.stdout) if proc.stdout.strip() else None
    except ValueError:
        parsed = None
    return proc.returncode, parsed, _error_text(proc.stderr)


def _error_text(stderr: str) -> str:
    """``klt``'s error envelope (JSON on stderr) reduced to its message."""
    try:
        envelope = json.loads(stderr)
    except ValueError:
        return stderr.strip()
    if isinstance(envelope, dict) and isinstance(envelope.get("error"), dict):
        return str(envelope["error"].get("message") or stderr).strip()
    return stderr.strip()


class _Stage:
    """One run's ``klt`` command, record directory and report registry."""

    def __init__(self, klt: tuple[str, ...], work: Path, record: dict) -> None:
        self.klt = klt
        self.work = work
        self.record = record
        self.commit: str = record["provenance"]["klt"]["git_commit"]

    def report(self, name: str, args: list[str]) -> tuple[int, object, str]:
        """Run a command and keep its stdout as ``<name>.json`` in the bundle."""
        self.record["reports"][name] = f"{name}.json"
        return _klt(self.klt, args, self.work, self.work / f"{name}.json")

    def add(self, name: str, ok: bool, detail: str, gated: bool = True) -> bool:
        self.record["verdicts"].append(verdict(name, ok, detail, gated))
        return ok


def _deck_info(stage: _Stage) -> None:
    """Record the curated deck's identity and what it does not model."""
    code, info, err = stage.report("deck_info", ["deck", "info", "--deck", DECK])
    decks = info.get("decks") if isinstance(info, dict) else None
    deck = decks[0] if isinstance(decks, list) and decks and isinstance(decks[0], dict) else {}
    unmodeled = deck.get("unmodeled_rules") or []
    stage.record["provenance"]["deck"] = {
        "name": deck.get("deck"),
        "content_hash": deck.get("content_hash"),
        "released": deck.get("released"),
        "release": deck.get("release"),
        "enforced_rule_count": deck.get("enforced_rule_count"),
        "unmodeled_rule_count": len(unmodeled),
        "unmodeled_for_these_devices": {
            family: unmodeled_family(unmodeled, family) for family in DEVICE_RULE_FAMILIES
        },
    }
    ok, detail = outcome(
        f"klt deck info --deck {DECK}: {deck.get('enforced_rule_count')} rule(s) enforced, "
        f"{len(unmodeled)} not modelled, released {deck.get('released')!r}",
        [] if code == 0 and deck.get("deck") == DECK and deck.get("content_hash") else ["no deck identity"],
        code,
        err,
    )
    stage.add("deck_info", ok, detail)


def _stamp_pdk(stage: _Stage) -> bool:
    """Tie the run to the PDK revision ``sim/toolchain.json`` pins.

    ``klt pdk find`` reports the install's host paths and has no portable
    mode (klayout-tools#11261), so only its identity is kept and the raw
    report is not written.
    """
    code, pdk, err = _klt(stage.klt, ["pdk", "find", "--pdk", PDK_VARIANT], stage.work)
    pdk = _as_report(pdk)
    try:
        expected = json.loads(SIM_PINS.read_text(encoding="utf-8")).get("pdk_version")
    except (OSError, ValueError):
        expected = None
    found = pdk.get("version")
    stage.record["provenance"]["pdk"] = {
        "variant": pdk.get("variant"),
        "version": found,
        "resolved_via": pdk.get("resolved_via"),
        "install_sha256": (pdk.get("install") or {}).get("sha256"),
    }
    problems = []
    if found is None or found != expected:
        problems.append(f"{found!r} is not the pinned {expected!r}")
    if pdk.get("variant") != PDK_VARIANT:
        problems.append(f"variant {pdk.get('variant')!r}")
    ok, detail = outcome(f"klt pdk find --pdk {PDK_VARIANT} reports {found!r}", problems, code, err)
    return stage.add("pdk_version", ok, detail)


def _draw(stage: _Stage) -> bool:
    """Draw each device with ``klt gen``; the ``hvi`` marker must be present."""
    ok = True
    for block_id, cell, cls, *_ in BLOCKS:
        gds = stage.work / f"{cell}.gds"
        code, report, err = stage.report(
            f"gen_{block_id}",
            [
                "gen",
                GENERATOR,
                "--pdk",
                PDK_VARIANT,
                "--cell-name",
                cell,
                "--params",
                json.dumps(block_params(cls)),
                "-o",
                gds.name,
            ],
        )
        ok = stage.add(
            f"gen_{block_id}",
            *outcome(
                f"klt gen {GENERATOR} drew one {cls} as {gds.name} with the hvi marker "
                f"({EXPECTED_MODELS[cls]})",
                gen_problems(report, code, cell, gds),
                code,
                err,
            ),
        ) and ok
    return ok


def _compose(stage: _Stage) -> bool:
    (stage.work / "compose.request.json").write_text(
        json.dumps(compose_request(), indent=2) + "\n", encoding="utf-8"
    )
    code, composed, err = stage.report("compose", ["gen-compose", "compose.request.json"])
    gds = stage.work / f"{TOP}.gds"
    return stage.add(
        "compose",
        *outcome(
            f"klt gen-compose placed the two blocks in a row and labelled {len(LABELS)} "
            f"top-level nets as {gds.name}",
            compose_problems(composed, code, gds),
            code,
            err,
        ),
    )


def _drc(stage: _Stage) -> bool:
    code, drc, err = stage.report(
        "drc",
        ["drc", f"{TOP}.gds", "--deck", DECK, "--pdk", PDK_VARIANT, "--top", TOP, "--portable-paths"],
    )
    report = _as_report(drc)
    problems = drc_problems(report, stage.commit)
    coverage = report.get("coverage") if isinstance(report.get("coverage"), dict) else {}
    status = report.get("status")
    skipped = coverage.get("skipped") if isinstance(coverage.get("skipped"), list) else []
    unchecked = sum(int(entry.get("count") or 0) for entry in skipped if isinstance(entry, dict))
    stage.record["drc"] = {
        "status": status,
        "partial": status == "clean_partial",
        "violation_count": report.get("violation_count"),
        "rules_checked": sorted(coverage.get("checked") or []),
        "skipped": skipped,
        "voltage_domain_warnings": coverage.get("voltage_domain_warnings") or [],
        "layers_in_stream_without_rules": coverage.get("layers_in_stream_without_rules") or [],
        "unmodeled_rule_count": len(coverage.get("unmodeled_rules") or []),
    }
    partial = (
        f" (PARTIAL: {', '.join(str(e.get('id')) for e in skipped if isinstance(e, dict))}, "
        f"{unchecked} rule(s) not modelled)"
        if status == "clean_partial"
        else ""
    )
    return stage.add(
        "drc",
        *outcome(
            f"klt drc --deck {DECK}: status {status!r}{partial}, "
            f"{report.get('violation_count')} violation(s), "
            f"{len(coverage.get('checked') or [])} rule(s) checked",
            problems,
            code,
            err,
        ),
    )


def _extract(stage: _Stage) -> bool:
    netlist = stage.work / f"{TOP}.spice"
    code, extract, err = stage.report(
        "extract",
        ["extract", f"{TOP}.gds", "--deck", DECK, "--pdk", PDK_VARIANT, "--top", TOP, "-o", netlist.name],
    )
    try:
        devices = extracted_devices(extract, netlist.read_text(encoding="utf-8"))
        netlist_hash = sha256(netlist)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        devices, netlist_hash = [], None
        err = f"{err}; {exc}".strip("; ")
    stage.record["extracted_devices"] = devices
    found = ", ".join(f"{d['class']} -> {d['model']}" for d in devices) or "nothing"
    return stage.add(
        "extract_devices",
        *outcome(
            f"klt extract --pdk names {found}",
            extract_problems(extract, devices, code, netlist_hash),
            code,
            err,
        ),
    )


def _lvs(stage: _Stage) -> bool:
    """The match, then one compare per negative control."""
    layout_hash = sha256(stage.work / f"{TOP}.gds")
    outcomes = {
        "match": ("reference.spice", reference_text(), "the reference names the two drawn devices", None),
        **{
            name: (f"reference.{name}.spice", text, what, fingerprint)
            for name, (what, text, fingerprint) in CONTROLS.items()
        },
    }
    for filename, text, *_ in outcomes.values():
        (stage.work / filename).write_text(text, encoding="utf-8")
    ok = True
    for name, (filename, _, what, fingerprint) in outcomes.items():
        stem = "lvs" if name == "match" else f"lvs.{name}"
        (stage.work / f"{stem}.request.json").write_text(
            json.dumps(lvs_request(filename), indent=2) + "\n", encoding="utf-8"
        )
        code, report, err = stage.report(stem, ["lvs", f"{stem}.request.json"])
        if name == "match":
            expected, fingerprint = "match", None
            expected_counts = {"devices": len(BLOCKS), "pins": len(LABELS)}
        else:
            expected = "mismatch"
            expected_counts = {"devices": len(BLOCKS)}
        problems = lvs_problems(
            report,
            code,
            expected=expected,
            layout_hash=layout_hash,
            reference_hash=sha256(stage.work / filename),
            commit=stage.commit,
            fingerprint=fingerprint,
            **expected_counts,
        )
        flat = _as_report(report)
        matched = ((flat.get("counts") or {}).get("devices") or {}).get("matched")
        if name == "match":
            stage.record["lvs_counts"] = flat.get("counts") or {}
        ok = stage.add(
            f"lvs_{name}",
            *outcome(
                f"klt lvs against {filename} ({what}): status {flat.get('status')!r}, "
                f"{flat.get('error_count')} error(s), devices matched {matched}",
                problems,
                code,
                err,
                ok_codes=(0, 3),
            ),
        ) and ok

    stem = "lvs.wrong_flavour_unchecked"
    (stage.work / f"{stem}.request.json").write_text(
        json.dumps(lvs_request("reference.wrong_flavour.spice", compare_flavour=False), indent=2) + "\n",
        encoding="utf-8",
    )
    code, report, err = stage.report(stem, ["lvs", f"{stem}.request.json"])
    unchecked = _as_report(report).get("status")
    stage.record["flavour_flag"] = {
        "status_without_compare_mos_flavour": unchecked,
        "status_with_compare_mos_flavour": "mismatch",
    }
    stage.add(
        "lvs_wrong_flavour_unchecked",
        unchecked is not None,
        f"the same 1.8 V reference without compare_mos_flavour: status {unchecked!r}"
        + (f"; exit {code}: {err}" if code not in (0, 3) else ""),
        gated=False,
    )
    return ok


def _finish(work: Path, record: dict) -> tuple[int, dict]:
    """Digest the inputs, render the findings, write the record; exit by verdicts."""
    record["inputs"] = {
        path.name: {"sha256": sha256(path), "bytes": path.stat().st_size}
        for path in sorted(work.iterdir())
        if path.is_file() and (path.suffix in (".gds", ".spice") or path.name.endswith(".request.json"))
    }
    leaks = host_path_leaks(work)
    record["host_path_leaks"] = leaks
    record["verdicts"].append(
        verdict(
            "no_host_paths",
            not leaks,
            "no report carries an absolute host path" if not leaks else f"absolute host paths in {leaks}",
        )
    )
    record["record_dir"] = str(work.relative_to(ROOT)) if work.is_relative_to(ROOT) else None
    record["status"] = (
        "pass" if all(v["status"] == "pass" for v in record["verdicts"] if v["gated"]) else "fail"
    )
    (work / "record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    (work / "findings.md").write_text(render_findings(record), encoding="utf-8")
    (work / "INCOMPLETE").unlink()
    if work.parent == REPORTS_DIR:
        LATEST.write_text(record["record_id"] + "\n", encoding="utf-8")
    return (0 if record["status"] == "pass" else 1), record


def run(
    klt: tuple[str, ...] = KLT, out: Path | None = None, supersedes: dict | None = None
) -> tuple[int, dict]:
    """Draw, compose, check and record. Returns ``(exit code, record)``.

    ``supersedes`` is ``{"record_id": ..., "reason": ...}`` for a run that
    replaces an earlier record as the current evidence. ``out`` is a record
    directory that does not exist yet; the default is ``layout/smoke/reports/
    <record-id>``.
    """
    pins, state = toolchain_pin.require_pinned(klt)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    record_id = f"{stamp}-{state.git_commit[:8]}"
    work = out if out is not None else REPORTS_DIR / record_id
    work.mkdir(parents=True, exist_ok=False)
    (work / "INCOMPLETE").write_text("record not written\n", encoding="utf-8")
    record: dict = {
        "schema_version": 1,
        "kind": "layout-smoke-device-recognition",
        "record_id": record_id,
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "top": TOP,
        "provenance": {"klt": state.as_dict(), "pins": dict(pins)},
        "verdicts": [],
        "reports": {},
    }
    if supersedes:
        record["supersedes"] = dict(supersedes)
    stage = _Stage(klt, work, record)

    _deck_info(stage)
    if _stamp_pdk(stage) and _draw(stage) and _compose(stage):
        _drc(stage)
        if _extract(stage):
            _lvs(stage)
    return _finish(work, record)


def _table(rows: list[list[str]], header: list[str]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def _supersedes_section(supersedes: dict | None) -> list[str]:
    if not supersedes:
        return []
    return [
        "## What this record supersedes",
        "",
        f"It supersedes `{supersedes['record_id']}`, which stays unchanged as the record of its own run. "
        f"{supersedes['reason']}",
        "",
    ]


def render_findings(record: dict) -> str:
    """The human-readable record: every verdict, then what each verb found."""
    prov = record["provenance"]
    klt = prov["klt"]
    deck = prov.get("deck") or {}
    pdk = prov.get("pdk") or {}
    released = (
        ", a released deck (a release label, not a DRC sign-off of these devices)"
        if deck.get("released")
        else ", **not a released deck**"
    )
    out = [
        f"# Layout device-recognition smoke -- {record['record_id']}",
        "",
        f"Status: **{record['status'].upper()}**. Run {record['created_utc']} with klt {klt['version']} "
        f"at `{klt['git_commit']}` (klayout {klt['klayout_version']}) on {pdk.get('variant')} "
        f"`{pdk.get('version')}` (resolved via {pdk.get('resolved_via')}). Curated deck `sky130`: "
        f"`{deck.get('content_hash')}`{released}.",
        "",
        "This is the layout harness's gating proof on sky130A -- one `sky130_fd_pr__nfet_g5v0d10v5` "
        "and one `sky130_fd_pr__pfet_g5v0d10v5` drawn with `klt gen` and composed with "
        "`klt gen-compose` -- not the buck's layout. No T1 item is claimed.",
        "",
        *_supersedes_section(record.get("supersedes")),
        "## Verdicts",
        "",
        _table(
            [
                [v["name"], v["status"], "yes" if v["gated"] else "no", v["detail"]]
                for v in record["verdicts"]
            ],
            ["verdict", "result", "gated", "what was seen"],
        ),
        "",
    ]
    devices = record.get("extracted_devices") or []
    if devices:
        out += [
            "## What `klt extract --pdk` recognized",
            "",
            _table(
                [
                    [d["class"], f"`{d['model']}`", " ".join(d["nets"][t] for t in TERMINALS)]
                    for d in devices
                ],
                ["deck class", "model written", "D G S B"],
            ),
            "",
            "The `hvi` (75/20) marker is what selects the 5 V device: a layout without the marker "
            "binds the deck's default 1.8 V flavour.",
            "",
        ]
    flag = record.get("flavour_flag") or {}
    if flag:
        without = flag.get("status_without_compare_mos_flavour")
        with_ = flag.get("status_with_compare_mos_flavour")
        out += [
            "`compare_mos_flavour` is what makes `klt lvs` refuse the wrong-flavour control: "
            f"the same 1.8 V reference compares `{without}` without the flag and `{with_}` with it. "
            "Every LVS request this repo writes sets it.",
            "",
        ]
    drc = record.get("drc") or {}
    if drc:
        families = {k: len(v) for k, v in (deck.get("unmodeled_for_these_devices") or {}).items() if v}
        missing = sorted({rule for entry in drc.get("skipped") or [] for rule in not_transcribed(entry)})
        scope = "PARTIAL, not clean" if drc.get("partial") else "not marked partial by the deck"
        checked = len(drc.get("rules_checked") or [])
        out += [
            "## How far `klt drc` reaches on these devices",
            "",
            f"`klt drc --deck sky130` answered `{drc.get('status')}` with {drc.get('violation_count')} "
            f"violation(s): {scope}. The curated deck models {deck.get('enforced_rule_count')} rules "
            f"({checked} of them applied to this stream) and lists {drc.get('unmodeled_rule_count')} "
            "it does not model. Of those, "
            + ", ".join(f"{n} `{f}.*`" for f, n in families.items())
            + (" concern the 5 V devices' own rule families." if families else " none concern these devices."),
            "",
            "A `" + str(drc.get("status")) + "` verdict does **not** establish that the thick-oxide "
            "devices meet their own design rules; it establishes that the rules the deck did apply "
            "found no more than the violation count above. No DRC sign-off for this block's devices exists.",
            "",
            "As `klt drc` reported it (`drc.json`), verbatim:",
            "",
            f"- `status`: `{drc.get('status')}`",
            f"- `violation_count`: `{drc.get('violation_count')}`",
            f"- `coverage.checked`: {checked} rule ids",
            f"- `coverage.skipped`: `{json.dumps(drc.get('skipped'))}`",
            f"- `coverage.voltage_domain_warnings`: `{json.dumps(drc.get('voltage_domain_warnings'))}`",
            "- `coverage.layers_in_stream_without_rules`: "
            f"`{json.dumps(drc.get('layers_in_stream_without_rules'))}`",
            "",
        ]
        if missing:
            listed = ", ".join(f"`{rule}`" for rule in missing)
            out += [f"Not transcribed by this deck ({len(missing)} rules): {listed}", ""]
    out += [
        "## Reading the record",
        "",
        "Every file beside this one is the run's own: `*.json` are verbatim `klt --format json` "
        "reports, `*.request.json` the request documents, `reference*.spice` the LVS references, "
        "`smoke_devices.gds` the composed stream and `record.json` the digests and verdicts "
        "(`provenance.klt` is the build; the pin it was checked against is layout/toolchain.json). "
        "Re-running the smoke writes a new record beside this one and never changes this one.",
        "",
    ]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Device-recognition smoke for the sky130A layout flow."
    )
    parser.add_argument(
        "--out", default=None, help="record directory to create (default: layout/smoke/reports/<id>)"
    )
    parser.add_argument("--klt", default=" ".join(KLT), help="command that runs klt (default: klt)")
    parser.add_argument(
        "--supersedes", metavar="ID", help="record id this run replaces as current evidence"
    )
    parser.add_argument("--because", metavar="TEXT", help="why it does (required with --supersedes)")
    args = parser.parse_args(argv)
    if bool(args.supersedes) != bool(args.because):
        parser.error("--supersedes and --because go together")
    if args.supersedes and not (REPORTS_DIR / args.supersedes / "record.json").is_file():
        parser.error(f"--supersedes: no record {args.supersedes!r} under {REPORTS_DIR}/")
    supersedes = {"record_id": args.supersedes, "reason": args.because} if args.supersedes else None
    klt = tuple(shlex.split(args.klt)) or KLT
    try:
        code, result = run(klt, Path(args.out).resolve() if args.out else None, supersedes)
    except toolchain_pin.PinsError as exc:
        print(exc, file=sys.stderr)
        return toolchain_pin.EXIT_MALFORMED
    except toolchain_pin.ToolchainMissing as exc:
        print(exc, file=sys.stderr)
        return toolchain_pin.EXIT_MISSING
    except toolchain_pin.ToolchainDrift as exc:
        print(exc, file=sys.stderr)
        return toolchain_pin.EXIT_DRIFT
    except FileExistsError as exc:
        print(f"record directory already exists, nothing was written: {exc.filename}", file=sys.stderr)
        return 1
    print(f"{result['status'].upper()}: layout device-recognition smoke")
    for entry in result["verdicts"]:
        mark = "PASS" if entry["status"] == "pass" else "FAIL"
        print(f"  {mark} {entry['name']}: {entry['detail']}")
    if result.get("record_dir"):
        print(f"record: {result['record_dir']} ({result['status']})")
    return code


if __name__ == "__main__":
    sys.exit(main())
