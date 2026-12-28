"""PDK-deck DRC on the smoke layout: the thick-oxide rules the curated deck skips.

``run_smoke.py`` records that ``klt drc --deck sky130`` cannot check the 5 V
devices' own rules: its ``clean_partial`` skips the ``hvi`` family, the 30
``hvi`` / ``hvdifftap`` / ``hvpoly`` / ``hv.*`` rule ids that deck does not
transcribe. The PDK install ships decks that hold most of them, but not the
deck ``klt drc --pdk sky130A`` picks, and not with its shipped settings. This
runner runs the right deck with the right switches on the same layout and on
a planted violation, and records what each deck answered. It is still not
the buck's layout and claims no T1 item; what it establishes, on the pinned
klt build and the pinned sky130A install, is

- ``sky130A.lydrc`` is the PDK's default native deck and declares 28 of the
  30, all inside its ``if FEOL`` block. It sets ``FEOL = false`` as a Ruby
  constant and reads no script global, so no ``--deck-var`` reaches it. The
  runner derives a copy with that one line set to ``true``, records the
  source's hash, the copy's hash and the exact change, and never edits the
  install.
- ``sky130A_mr.drc`` is what ``--deck-var feol=true`` selects under
  ``--pdk``. It reads ``$feol``, but declares only ``hvi.1`` and ``hvi.2a``
  of the 30.
- ``hv.poly.6`` is commented out in ``sky130A.lydrc`` and absent from
  ``sky130A_mr.drc``: no deck here checks it.
- A deck *declaring* a rule id is not proof the rule is faithful; only
  :data:`PLANTED_RULE` is proven to execute, by the planted violation.

:data:`PLANTED` is the planted thick-oxide violation: a lone 0.2 um wide
``diff`` (65/20) inside ``hvi`` (75/20), below the 0.29 um ``hvdifftap.14``
minimum, written by :func:`gds_with_boxes` (a stdlib GDSII writer: ``klt
gen`` has no plain-rectangle generator). :data:`RUNS` is every ``klt drc``
request the record holds. The gates (:func:`deck_problems`,
:func:`layout_problems`, :func:`caught_problems`, :func:`answer_problems`)
are pure functions of one ``klt`` report, so the tests re-derive each
committed verdict from the raw report beside it without ``klt``. The native
engine exits ``4`` with ``coverage_unknown`` when a deck finds nothing,
because klt cannot measure which rules an external deck executed; that
status is recorded as itself, never as ``clean``.

The layout under test is the committed ``smoke_devices.gds`` of the record
``layout/smoke/reports/LATEST`` names, verified against that record's digest,
so the PDK deck runs on the same stream the curated deck answered for, and
the 30 rules are the ones that record's ``coverage.skipped`` names.

Every verdict is recorded with the raw reports and the request documents
under ``layout/smoke/reports/pdk-drc/<record-id>/``. Records are append-only:
a run never overwrites one, and a run that replaces an earlier record as the
current evidence names it (``--supersedes``) and says why (``--because``).
The deck copies the runs hand to ``klt`` are the PDK's own bytes (or one line
of them, changed) and are not committed: the record keeps their digests and
the diff.

    python3 layout/smoke/run_pdk_drc.py                 # run, write a record
    python3 layout/smoke/run_pdk_drc.py --supersedes ID --because TEXT
    python3 layout/smoke/run_pdk_drc.py --out DIR       # record somewhere else
    python3 layout/smoke/run_pdk_drc.py --klt "uvx --from klayout-tools==0.10.10 klt"

Exit 0 when every gated verdict holds, 1 otherwise. The toolchain pin
(layout/toolchain_pin.py) is checked before anything is read: a missing,
malformed or drifted pin exits with the pin's own code (1 / 2 / 3).
"""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import json
import math
import re
import shlex
import shutil
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_smoke as smoke  # noqa: E402
import toolchain_pin  # noqa: E402

REPORTS_DIR = smoke.REPORTS_DIR / "pdk-drc"
LATEST = REPORTS_DIR / "LATEST"
KLT = smoke.KLT
DECK = smoke.DECK
PDK_VARIANT = smoke.PDK_VARIANT
TOP = smoke.TOP
SMOKE_LAYOUT = f"{TOP}.gds"

SOURCE_DECK = "sky130A.lydrc"
SIBLING_DECK = "sky130A_mr.drc"
DERIVED_NAME = "sky130A.feol.lydrc"
DECK_LABEL = {
    "pdk_feol": f"{SOURCE_DECK}, FEOL = true",
    "pdk_shipped": f"{SOURCE_DECK} as shipped",
    "pdk_mr": SIBLING_DECK,
    "curated": f"curated {DECK}",
}
SWITCHES = ("FEOL", "BEOL", "OFFGRID")
DERIVED_SWITCH = "FEOL"
KLAYOUT_FLOOR = "0.30.12"
TIMEOUT_S = 900

PLANTED_CELL = "planted_hvdifftap14"
PLANTED_LAYOUT = f"{PLANTED_CELL}.gds"
PLANTED_RULE = "hvdifftap.14"
PLANTED = {
    "what": "a lone 0.2 um x 2.0 um diff (65/20) rectangle enclosed in hvi (75/20), "
    f"below the 0.29 um {PLANTED_RULE} minimum",
    "boxes": ((65, 20, 0.0, 0.0, 0.2, 2.0), (75, 20, -0.4, -0.5, 0.6, 2.5)),
}

RUNS = (
    ("drc_pdk_feol", SMOKE_LAYOUT, TOP, "pdk_feol", "layout"),
    ("drc_pdk_feol_planted", PLANTED_LAYOUT, PLANTED_CELL, "pdk_feol", "caught"),
    ("drc_curated_planted", PLANTED_LAYOUT, PLANTED_CELL, "curated", "answer"),
    ("drc_pdk_shipped_planted", PLANTED_LAYOUT, PLANTED_CELL, "pdk_shipped", "answer"),
    ("drc_pdk_mr_planted", PLANTED_LAYOUT, PLANTED_CELL, "pdk_mr", "answer"),
)

DECLARING_RUNS = {"pdk_feol": "drc_pdk_feol", "pdk_shipped": "drc_pdk_shipped_planted", "pdk_mr": "drc_pdk_mr_planted"}
FIDELITY_CAVEAT = "hvpoly.13"

_SWITCH = re.compile(r"(?m)^(FEOL|BEOL|OFFGRID)\s*=\s*(true|false)\b")
_RULE = re.compile(r'output\(\s*"([^"]+)"')
_FULL_LINE_COMMENT = re.compile(r"(?m)^[ \t]*#[^\n]*")


class DeckError(RuntimeError):
    """The PDK deck is not what this runner knows how to enable."""


# --- reading a deck source -----------------------------------------------------


def without_comment_lines(text: str) -> str:
    """``text`` with every full-line Ruby comment blanked; a rule named on one is not declared."""
    return _FULL_LINE_COMMENT.sub("", text)


def declared_rules(text: str) -> dict[str, int]:
    """``rule id -> 1-based line`` of every ``output("<id>"`` a deck source declares."""
    found: dict[str, int] = {}
    for match in _RULE.finditer(text):
        found.setdefault(match.group(1), text.count("\n", 0, match.start()) + 1)
    return found


def switches(text: str) -> dict[str, str]:
    """The ``FEOL`` / ``BEOL`` / ``OFFGRID`` constants a deck source assigns; the last one wins."""
    return dict(_SWITCH.findall(text))


def derive_deck(text: str, switch: str = DERIVED_SWITCH) -> tuple[str, dict]:
    """The deck with ``switch`` set to ``true``, and the exact change made.

    Exactly one line may assign the switch to ``false``; anything else is a
    :class:`DeckError`, because a derived deck nobody can describe in one
    line is not a deck a record can vouch for.
    """
    pattern = re.compile(rf"(?m)^({re.escape(switch)}\s*=\s*)false\b")
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise DeckError(f"{len(matches)} lines assign {switch} = false, expected exactly one")
    match = matches[0]
    line = text.count("\n", 0, match.start()) + 1
    derived = text[: match.start()] + match.group(1) + "true" + text[match.end() :]
    return derived, {
        "switch": switch,
        "line": line,
        "from": text.splitlines()[line - 1],
        "to": derived.splitlines()[line - 1],
        "diff": "".join(
            difflib.unified_diff(
                text.splitlines(keepends=True),
                derived.splitlines(keepends=True),
                fromfile=SOURCE_DECK,
                tofile=DERIVED_NAME,
                n=0,
            )
        ),
    }


# --- the planted fixture -------------------------------------------------------


def _gds_real(value: float) -> bytes:
    """One 8-byte GDSII real: sign, excess-64 base-16 exponent, 56-bit mantissa."""
    if value == 0:
        return b"\x00" * 8
    sign = 0x00
    if value < 0:
        sign, value = 0x80, -value
    exponent = math.floor(math.log(value, 16))
    mantissa = value / 16.0**exponent
    while mantissa >= 1.0:
        mantissa /= 16.0
        exponent += 1
    while mantissa < 1.0 / 16.0:
        mantissa *= 16.0
        exponent -= 1
    m_int = int(mantissa * (1 << 56))
    if m_int >= (1 << 56):
        m_int >>= 4
        exponent += 1
    return bytes([sign | (exponent + 64)]) + m_int.to_bytes(7, "big")


def _gds_record(rectype: int, datatype: int, data: bytes) -> bytes:
    return struct.pack(">HBB", 4 + len(data), rectype, datatype) + data


def _gds_string(text: str) -> bytes:
    data = text.encode("ascii")
    return data + (b"\x00" if len(data) % 2 else b"")


def gds_with_boxes(cell: str, boxes, dbu_m: float = 1e-9) -> bytes:
    """A one-cell GDSII stream (user unit 1 um) holding one axis-aligned box per
    ``(layer, datatype, x0, y0, x1, y1)`` um tuple. Byte-for-byte the same on
    every call: the timestamps are zero, as KLayout's own writer leaves them,
    and the HEADER record carries KLayout's data type, without which its
    reader reports the stream as an unknown format."""
    stamp = struct.pack(">12H", *([0] * 12))
    out = [
        _gds_record(0x00, 0x02, struct.pack(">H", 600)),
        _gds_record(0x01, 0x02, stamp),
        _gds_record(0x02, 0x06, _gds_string("PLANTED")),
        _gds_record(0x03, 0x05, _gds_real(dbu_m / 1e-6) + _gds_real(dbu_m)),
        _gds_record(0x05, 0x02, stamp),
        _gds_record(0x06, 0x06, _gds_string(cell)),
    ]
    for layer, datatype, x0, y0, x1, y1 in boxes:
        xy = b"".join(
            struct.pack(">ii", round(x * 1e-6 / dbu_m), round(y * 1e-6 / dbu_m))
            for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))
        )
        out += [
            _gds_record(0x08, 0x00, b""),
            _gds_record(0x0D, 0x02, struct.pack(">H", layer)),
            _gds_record(0x0E, 0x02, struct.pack(">H", datatype)),
            _gds_record(0x10, 0x03, xy),
            _gds_record(0x11, 0x00, b""),
        ]
    out += [_gds_record(0x07, 0x00, b""), _gds_record(0x04, 0x00, b"")]
    return b"".join(out)


def planted_bytes() -> bytes:
    return gds_with_boxes(PLANTED_CELL, PLANTED["boxes"])


# --- the requests --------------------------------------------------------------


def _native_request(layout: str, top: str, **extra) -> dict:
    request = {
        "schema": "klt.drc.request/1",
        "file": layout,
        "engine": "klayout",
        "top": top,
        "timeout_s": TIMEOUT_S,
        "min_klayout_version": KLAYOUT_FLOOR,
        "portable_paths": True,
    }
    request.update(extra)
    return request


def request(kind: str, layout: str, top: str) -> dict:
    """The ``klt drc`` request document for one run of :data:`RUNS`'s fourth column."""
    if kind == "pdk_feol":
        return _native_request(layout, top, deck_file=DERIVED_NAME)
    if kind == "pdk_shipped":
        return _native_request(
            layout, top, deck_file=SOURCE_DECK, deck_vars={"feol": True, "beol": True, "offgrid": True}
        )
    if kind == "pdk_mr":
        return _native_request(layout, top, pdk=PDK_VARIANT, deck_vars={"feol": True})
    if kind == "curated":
        return {
            "schema": "klt.drc.request/1",
            "file": layout,
            "engine": "curated",
            "deck": DECK,
            "pdk": PDK_VARIANT,
            "top": top,
            "portable_paths": True,
        }
    raise ValueError(f"unknown run kind {kind!r}")


def switches_text(kind: str, report: dict, deck: dict) -> str:
    """How a run's switches were set, for the record: what the deck as run assigns,
    or which ``--deck-var`` globals were passed to a deck that may or may not read them."""
    if kind == "curated":
        return "n/a (curated deck)"
    if kind == "pdk_feol":
        return ", ".join(f"{k} = {v}" for k, v in deck["switches"].items()) + " (constants in the deck as run)"
    options = ((report.get("provenance") or {}).get("deck") or {}).get("options")
    recorded = f"; klt recorded options {json.dumps(options, sort_keys=True)}" if options else ""
    if kind == "pdk_shipped":
        return "--deck-var feol, beol, offgrid = true, which this deck does not read" + recorded
    return "--deck-var feol = true, which selects this deck; klt adds beol and offgrid = true" + recorded


# --- the gates -----------------------------------------------------------------


def deck_problems(
    report: object,
    code: int,
    *,
    commit: str,
    deck_name: str,
    deck_hash: str,
    layout_hash: str,
    engine: str,
    required: tuple[str, ...] = (),
) -> list[str]:
    """Why a ``klt drc`` report is not the pinned build running the named deck on the named layout.

    ``required`` rule ids must appear among the deck's declared categories.
    ``engine`` is the ``engine`` field the report must carry (``None`` for
    the curated engine, whose reports carry none). Exit ``0`` (clean), ``3``
    (violations) and ``4`` (nothing proven) are the deck's answers; anything
    else is the tool failing.
    """
    report = smoke._as_report(report)
    problems = []
    if code not in (0, 3, 4):
        problems.append(f"exit {code}")
    if report.get("engine") != engine:
        problems.append(f"engine {report.get('engine')!r}, expected {engine!r}")
    provenance = report.get("provenance") if isinstance(report.get("provenance"), dict) else {}
    if provenance.get("klt_git_commit") != commit:
        problems.append("not the pinned build's report")
    deck = provenance.get("deck") if isinstance(provenance.get("deck"), dict) else {}
    if deck.get("name") != deck_name or deck.get("content_hash") != f"sha256:{deck_hash}":
        problems.append(
            f"not {deck_name}'s report as this run hashed it (deck {deck.get('name')!r}, "
            f"content_hash {deck.get('content_hash')!r}, expected 'sha256:{deck_hash}')"
        )
    source = provenance.get("input") if isinstance(provenance.get("input"), dict) else {}
    if source.get("content_hash") != f"sha256:{layout_hash}":
        problems.append("the report does not hash this layout")
    coverage = report.get("coverage") if isinstance(report.get("coverage"), dict) else {}
    categories = coverage.get("rule_categories") or []
    for rule in required:
        if rule not in categories:
            problems.append(f"rule {rule} is not declared by the deck")
    return problems


def layout_problems(report: object, code: int, **common) -> list[str]:
    """Why the smoke layout's run on the PDK deck does not pass.

    Zero violations, and a status of ``coverage_unknown`` or ``clean``: the
    native engine cannot prove which rules executed, so a zero-finding run
    is ``coverage_unknown`` and is kept that way.
    """
    report = smoke._as_report(report)
    problems = deck_problems(report, code, **common)
    status = report.get("status")
    if status not in ("coverage_unknown", "clean"):
        problems.append(f"status {status!r} is neither coverage_unknown nor clean")
    if report.get("violation_count") != 0 or report.get("violations") != []:
        problems.append(f"violation_count {report.get('violation_count')!r}, expected no violations")
    coverage = report.get("coverage") if isinstance(report.get("coverage"), dict) else {}
    if coverage.get("nothing_checked") is not False:
        problems.append("the run checked nothing")
    return problems


def caught_problems(report: object, code: int, *, rule: str, **common) -> list[str]:
    """Why the planted violation was not caught: the deck must report ``rule`` at least once."""
    report = smoke._as_report(report)
    problems = deck_problems(report, code, **common)
    if report.get("status") != "violations":
        problems.append(
            f"status {report.get('status')!r}, expected 'violations': the planted {rule} was not caught"
        )
    if ((report.get("rule_counts") or {}).get(rule) or 0) < 1:
        problems.append(f"no {rule} finding (rule_counts {report.get('rule_counts')!r})")
    return problems


def thick_oxide(violations: object, rules) -> list[str]:
    """The rule ids of ``rules`` among a report's violations, sorted."""
    found = {v.get("rule") for v in violations or [] if isinstance(v, dict)}
    return sorted(found & set(rules))


# --- the record ----------------------------------------------------------------


def _smoke_layout(stage: smoke._Stage, smoke_dir: Path) -> tuple[bool, tuple[str, ...]]:
    """Copy the smoke layout (verified against its record), take the 30 rules from it, plant the violation."""
    smoke_record = json.loads((smoke_dir / "record.json").read_text(encoding="utf-8"))
    digest = (smoke_record.get("inputs") or {}).get(SMOKE_LAYOUT, {}).get("sha256")
    shutil.copyfile(smoke_dir / SMOKE_LAYOUT, stage.work / SMOKE_LAYOUT)
    found = smoke.sha256(stage.work / SMOKE_LAYOUT)
    rules = tuple(
        sorted({rule for entry in (smoke_record.get("drc") or {}).get("skipped") or [] for rule in smoke.not_transcribed(entry)})
    )
    info = json.loads((smoke_dir / "deck_info.json").read_text(encoding="utf-8"))
    unmodeled = set(info["decks"][0].get("unmodeled_rules") or [])
    problems = []
    if digest != found:
        problems.append(f"{SMOKE_LAYOUT} hashes {found[:12]}, its record says {str(digest)[:12]}")
    if (smoke_record.get("provenance", {}).get("klt", {}).get("git_commit")) != stage.commit:
        problems.append(f"record {smoke_record.get('record_id')} was taken on another klt build")
    if not rules or not set(rules) <= unmodeled:
        problems.append("the smoke record's untranscribed rules are not all ones its curated deck lists as unmodeled")
    stage.record["smoke_record"] = {"record_id": smoke_record.get("record_id"), "layout_sha256": found}
    stage.record["curated_deck"] = {
        "name": DECK,
        "content_hash": info["decks"][0]["content_hash"],
        "unmodeled_thick_oxide_rules": sorted(set(rules) & unmodeled),
    }
    stage.record["thick_oxide_rules"] = list(rules)
    (stage.work / PLANTED_LAYOUT).write_bytes(planted_bytes())
    stage.record["planted"] = {
        "file": PLANTED_LAYOUT,
        "cell": PLANTED_CELL,
        "rule": PLANTED_RULE,
        "what": PLANTED["what"],
        "boxes": [list(box) for box in PLANTED["boxes"]],
        "sha256": smoke.sha256(stage.work / PLANTED_LAYOUT),
    }
    ok, detail = smoke.outcome(
        f"{SMOKE_LAYOUT} is the stream of smoke record {smoke_record.get('record_id')} ({found[:12]}), "
        f"whose curated deck leaves {len(rules)} thick-oxide rules untranscribed; "
        f"{PLANTED_LAYOUT} is {PLANTED['what']}",
        problems,
        0,
        "",
    )
    return stage.add("smoke_layout", ok, detail), rules


def _resolve_decks(stage: smoke._Stage) -> dict:
    """Find the two PDK decks ``klt`` resolves, hash them, and note which globals each reads.

    ``klt pdk decks`` reports host paths and has no portable mode, so only
    each deck's identity is kept and the raw report is not written.
    """
    code, listing, err = smoke._klt(stage.klt, ["pdk", "decks", "--pdk", PDK_VARIANT], stage.work)
    listing = smoke._as_report(listing)
    root = listing.get("root") or ""
    decks: dict[str, dict] = {}
    for entry in listing.get("decks") or []:
        if isinstance(entry, dict) and entry.get("name") in (SOURCE_DECK, SIBLING_DECK):
            path = Path(entry["path"])
            decks[entry["name"]] = {
                "path": f"$PDK_ROOT/{path.relative_to(root)}" if root and path.is_relative_to(root) else path.name,
                "is_default": entry.get("is_default"),
                "globals": sorted(g["name"] for g in entry.get("globals") or [] if isinstance(g, dict)),
                "sha256": smoke.sha256(path),
                "text": path.read_bytes().decode("utf-8"),
            }
    stage.record["provenance"]["pdk_decks"] = {
        name: {k: v for k, v in deck.items() if k != "text"} for name, deck in sorted(decks.items())
    }
    problems = [] if code == 0 else [f"exit {code}"]
    problems += [f"{name} is not in the install klt resolves" for name in (SOURCE_DECK, SIBLING_DECK) if name not in decks]
    if not problems:
        if decks[SOURCE_DECK]["is_default"] is not True:
            problems.append(f"{SOURCE_DECK} is not the default deck")
        if decks[SOURCE_DECK]["globals"]:
            problems.append(f"{SOURCE_DECK} reads script globals {decks[SOURCE_DECK]['globals']}")
    ok, detail = smoke.outcome(
        f"klt pdk decks --pdk {PDK_VARIANT}: {SOURCE_DECK} (default, reads no global) and "
        f"{SIBLING_DECK} (reads {', '.join(decks[SIBLING_DECK]['globals'])}) resolved and hashed",
        problems,
        code,
        err,
    )
    stage.add("pdk_decks", ok, detail)
    return decks if ok else {}


def _derive(stage: smoke._Stage, decks: dict, rules: tuple[str, ...]) -> bool:
    """Write the enabled copy of the default deck and the unchanged original beside the requests."""
    text = decks[SOURCE_DECK]["text"]
    try:
        derived, change = derive_deck(text)
    except DeckError as exc:
        return stage.add("deck_switches", False, f"{SOURCE_DECK} could not be enabled: {exc}")
    (stage.work / DERIVED_NAME).write_bytes(derived.encode("utf-8"))
    (stage.work / SOURCE_DECK).write_bytes(text.encode("utf-8"))
    found = switches(derived)
    declared = declared_rules(without_comment_lines(derived))
    everywhere = declared_rules(text)
    wanted = set(rules)
    caveat_line = declared.get(FIDELITY_CAVEAT)
    stage.record["pdk_deck"] = {
        "source": {"name": SOURCE_DECK, "path": decks[SOURCE_DECK]["path"], "sha256": decks[SOURCE_DECK]["sha256"]},
        "derived": {
            "name": DERIVED_NAME,
            "sha256": smoke.sha256(stage.work / DERIVED_NAME),
            "change": change,
        },
        "switches": {name: found.get(name) for name in SWITCHES},
        "thick_oxide_rules_declared": {rule: declared[rule] for rule in sorted(wanted & set(declared))},
        "thick_oxide_rules_commented_out": {rule: everywhere[rule] for rule in sorted((wanted & set(everywhere)) - set(declared))},
        "declared_is_not_faithful": (
            {"rule": FIDELITY_CAVEAT, "line": caveat_line, "source": derived.splitlines()[caveat_line - 1].strip()}
            if caveat_line is not None
            else None
        ),
    }
    problems = [f"{name} = {found.get(name)!r} in the deck as run, expected 'true'" for name in SWITCHES if found.get(name) != "true"]
    if smoke.sha256(stage.work / SOURCE_DECK) != decks[SOURCE_DECK]["sha256"]:
        problems.append("the copy of the source deck is not byte-identical to the install's")
    if not wanted & set(declared):
        problems.append("the deck declares none of the thick-oxide rules")
    ok, detail = smoke.outcome(
        f"{DERIVED_NAME} is {SOURCE_DECK} with line {change['line']} set to true: "
        + ", ".join(f"{name} = {found.get(name)}" for name in SWITCHES)
        + f"; declares {len(wanted & set(declared))} of the {len(rules)} thick-oxide rules"
        + (f", has {len(wanted & set(everywhere) - set(declared))} commented out" if wanted & set(everywhere) - set(declared) else ""),
        problems,
        0,
        "",
    )
    return stage.add("deck_switches", ok, detail)


def _run(
    stage: smoke._Stage, name: str, layout: str, top: str, kind: str, gate: str, identity: dict, required: tuple[str, ...]
) -> bool:
    """Run one request, gate it by its kind, and keep the deck's answer.

    ``required`` is the thick-oxide rule ids the deck must declare, asked of
    the layout run only: the control runs are judged by what they flagged.
    """
    document = request(kind, layout, top)
    (stage.work / f"{name}.request.json").write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    code, report, err = stage.report(name, ["drc", f"{name}.request.json"])
    flat = smoke._as_report(report)
    common = dict(commit=stage.commit, layout_hash=smoke.sha256(stage.work / layout), **identity)
    if gate == "layout":
        problems = layout_problems(report, code, required=required, **common)
    elif gate == "caught":
        problems = caught_problems(report, code, rule=PLANTED_RULE, **common)
    else:
        problems = deck_problems(report, code, **common)
    provenance = flat.get("provenance") or {}
    categories = (flat.get("coverage") or {}).get("rule_categories") or []
    stage.record["runs"][name] = {
        "kind": kind,
        "layout": layout,
        "top": top,
        "deck": identity["deck_name"],
        "switches": switches_text(kind, flat, stage.record["pdk_deck"]),
        "status": flat.get("status"),
        "exit_code": code,
        "violation_count": flat.get("violation_count"),
        "rule_counts": flat.get("rule_counts") or {},
        "thick_oxide_declared": sorted(set(categories) & set(stage.record["thick_oxide_rules"])),
        "thick_oxide_caught": thick_oxide(flat.get("violations"), stage.record["thick_oxide_rules"]),
        "klayout_version": provenance.get("klayout_version"),
        "klayout_version_mismatch": provenance.get("klayout_version_mismatch"),
        "warnings": [
            {"category": w.get("category"), "text": w.get("text")}
            for w in flat.get("warnings") or []
            if isinstance(w, dict)
        ],
    }
    run = stage.record["runs"][name]
    answer = (
        f"status {run['status']!r}, {run['violation_count']} violation(s), "
        f"thick-oxide rules flagged {run['thick_oxide_caught'] or 'none'}"
    )
    return stage.add(
        name,
        *smoke.outcome(
            f"klt drc {name}.request.json ({DECK_LABEL[kind]} on {layout}): {answer}",
            problems,
            code,
            err,
            ok_codes=(0, 3, 4),
        ),
    )


def rule_table(record: dict) -> dict:
    """Per untranscribed rule: which deck's run declared it, and where it lives in the deck sources."""
    runs = record["runs"]
    pdk = record["pdk_deck"]
    declared = {kind: set(runs[name]["thick_oxide_declared"]) for kind, name in DECLARING_RUNS.items()}
    rows = []
    for rule in record["thick_oxide_rules"]:
        decks = [kind for kind in DECLARING_RUNS if rule in declared[kind]]
        line = pdk["thick_oxide_rules_declared"].get(rule)
        comment = pdk["thick_oxide_rules_commented_out"].get(rule)
        note = None
        if comment is not None:
            note = f"commented out in {SOURCE_DECK} at line {comment}"
        elif line is None and "pdk_mr" in decks:
            note = f"not in {SOURCE_DECK}; only {SIBLING_DECK} declares it"
        rows.append({"rule": rule, "declared_by": decks, f"{SOURCE_DECK}_line": line, "note": note})
    return {
        "rows": rows,
        "checked_by_neither": [row["rule"] for row in rows if not row["declared_by"]],
        "only_in_sibling": [row["rule"] for row in rows if row["declared_by"] == ["pdk_mr"]],
        "proven_to_execute": sorted({rule for run in runs.values() for rule in run["thick_oxide_caught"]}),
    }


def _finish(work: Path, record: dict) -> tuple[int, dict]:
    """Digest the inputs, render the findings, write the record; exit by verdicts."""
    record["inputs"] = {
        path.name: {"sha256": smoke.sha256(path), "bytes": path.stat().st_size}
        for path in sorted(work.iterdir())
        if path.is_file() and (path.suffix == ".gds" or path.name.endswith(".request.json"))
    }
    leaks = smoke.host_path_leaks(work)
    record["host_path_leaks"] = leaks
    record["verdicts"].append(
        smoke.verdict(
            "no_host_paths",
            not leaks,
            "no report carries an absolute host path" if not leaks else f"absolute host paths in {leaks}",
        )
    )
    record["record_dir"] = str(work.relative_to(smoke.ROOT)) if work.is_relative_to(smoke.ROOT) else None
    record["status"] = "pass" if all(v["status"] == "pass" for v in record["verdicts"] if v["gated"]) else "fail"
    (work / "record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    (work / "findings.md").write_text(render_findings(record), encoding="utf-8")
    (work / "INCOMPLETE").unlink()
    if work.parent == REPORTS_DIR:
        LATEST.write_text(record["record_id"] + "\n", encoding="utf-8")
    return (0 if record["status"] == "pass" else 1), record


def run(
    klt: tuple[str, ...] = KLT,
    out: Path | None = None,
    supersedes: dict | None = None,
    smoke_record: str | None = None,
) -> tuple[int, dict]:
    """Resolve, derive, run, gate and record. Returns ``(exit code, record)``.

    ``supersedes`` is ``{"record_id": ..., "reason": ...}`` for a run that
    replaces an earlier record as the current evidence; ``smoke_record`` names
    the device-recognition record whose layout is checked (default: the one
    ``layout/smoke/reports/LATEST`` names); ``out`` is a record directory that
    does not exist yet, the default being ``layout/smoke/reports/pdk-drc/<id>``.
    """
    pins, state = toolchain_pin.require_pinned(klt)
    smoke_dir = smoke.REPORTS_DIR / (smoke_record or smoke.LATEST.read_text(encoding="utf-8").strip())
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    record_id = f"{stamp}-{state.git_commit[:8]}"
    work = out if out is not None else REPORTS_DIR / record_id
    work.mkdir(parents=True, exist_ok=False)
    (work / "INCOMPLETE").write_text("record not written\n", encoding="utf-8")
    record: dict = {
        "schema_version": 1,
        "kind": "layout-pdk-drc-thick-oxide",
        "record_id": record_id,
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "top": TOP,
        "provenance": {"klt": state.as_dict(), "pins": dict(pins)},
        "verdicts": [],
        "reports": {},
        "runs": {},
    }
    if supersedes:
        record["supersedes"] = dict(supersedes)
    stage = smoke._Stage(klt, work, record)

    smoke._stamp_pdk(stage)
    ok, rules = _smoke_layout(stage, smoke_dir)
    decks = _resolve_decks(stage) if ok else {}
    if ok and decks and _derive(stage, decks, rules):
        deck = record["pdk_deck"]
        identities = {
            "pdk_feol": {"deck_name": DERIVED_NAME, "deck_hash": deck["derived"]["sha256"], "engine": "klayout"},
            "pdk_shipped": {"deck_name": SOURCE_DECK, "deck_hash": deck["source"]["sha256"], "engine": "klayout"},
            "pdk_mr": {"deck_name": SIBLING_DECK, "deck_hash": decks[SIBLING_DECK]["sha256"], "engine": "klayout"},
            "curated": {
                "deck_name": DECK,
                "deck_hash": record["curated_deck"]["content_hash"].removeprefix("sha256:"),
                "engine": None,
            },
        }
        declared = tuple(deck["thick_oxide_rules_declared"])
        for name, layout, top, kind, gate in RUNS:
            _run(stage, name, layout, top, kind, gate, identities[kind], declared)
        record["rule_coverage"] = rule_table(record)
        for name in (DERIVED_NAME, SOURCE_DECK):
            (work / name).unlink()
    return _finish(work, record)


# --- the findings --------------------------------------------------------------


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
    """The human-readable record: every verdict, then what each deck answered."""
    prov = record["provenance"]
    klt = prov["klt"]
    pdk = prov.get("pdk") or {}
    deck = record.get("pdk_deck") or {}
    source = deck.get("source") or {}
    derived = deck.get("derived") or {}
    change = derived.get("change") or {}
    smoke_rec = record.get("smoke_record") or {}
    runs = record.get("runs") or {}
    coverage = record.get("rule_coverage") or {}
    rules = record.get("thick_oxide_rules") or []
    native = next((r for r in runs.values() if r.get("klayout_version")), {})
    out = [
        f"# PDK-deck DRC on the smoke layout -- {record['record_id']}",
        "",
        f"Status: **{record['status'].upper()}**. Run {record['created_utc']} with klt {klt['version']} "
        f"at `{klt['git_commit']}` (klayout module {klt['klayout_version']}) on {pdk.get('variant')} "
        f"`{pdk.get('version')}` (resolved via {pdk.get('resolved_via')}). The native decks ran under the "
        f"standalone klayout {native.get('klayout_version') or '?'} application"
        + (
            f"; klt warns it was tested against klayout {klt['klayout_version']}, so rule counts may "
            "differ from a run on that engine"
            if any(r.get("klayout_version_mismatch") for r in runs.values())
            else ""
        )
        + ".",
        "",
        f"The layout under test is `{SMOKE_LAYOUT}` of smoke record `{smoke_rec.get('record_id')}` "
        f"(`{smoke_rec.get('layout_sha256')}`): the two 5 V devices the curated deck answered "
        "`clean_partial` for. Not the buck's layout; no T1 item is claimed.",
        "",
        *_supersedes_section(record.get("supersedes")),
        "## Verdicts",
        "",
        smoke._table(
            [[v["name"], v["status"], "yes" if v["gated"] else "no", v["detail"]] for v in record["verdicts"]],
            ["verdict", "result", "gated", "what was seen"],
        ),
        "",
    ]
    if deck:
        out += [
            "## The deck as run",
            "",
            smoke._table(
                [
                    ["source deck", f"`{source.get('name')}`", f"`{source.get('path')}`", f"`{source.get('sha256')}`"],
                    [
                        "deck as run",
                        f"`{derived.get('name')}`",
                        "a copy of the source with one line changed",
                        f"`{derived.get('sha256')}`",
                    ],
                ],
                ["role", "name", "where / what", "sha256"],
            ),
            "",
            f"The change, exactly (line {change.get('line')} of the source):",
            "",
            "```diff",
            (change.get("diff") or "").rstrip("\n"),
            "```",
            "",
            "The switches are Ruby constants the deck assigns; it reads no script global, so "
            "`--deck-var` cannot reach them. As the deck as run sets them: "
            + ", ".join(f"`{k} = {v}`" for k, v in (deck.get("switches") or {}).items())
            + ".",
            "",
        ]
    layout = runs.get("drc_pdk_feol") or {}
    if layout:
        out += [
            "## The smoke layout on that deck",
            "",
            f"`{derived.get('name')}` answered `{layout.get('status')}` with {layout.get('violation_count')} "
            "violation(s). `coverage_unknown` is the native engine's word for a zero-finding run whose rule "
            "execution it cannot measure: klt does not know which rules an external deck ran, so this is "
            "recorded as `coverage_unknown`, not as `clean`. The deck declared "
            f"{len(layout.get('thick_oxide_declared') or [])} of the {len(rules)} thick-oxide rule ids the "
            "curated deck leaves untranscribed.",
            "",
        ]
    planted = record.get("planted") or {}
    if planted and len(runs) > 1:
        caveat = deck.get("declared_is_not_faithful")
        if caveat:
            quoted = f"`{SOURCE_DECK}` line {caveat['line']} declares `{caveat['rule']}` as:\n\n    {caveat['source']}"
            if "space(0.35" in caveat["source"] and "0.5um" in caveat["source"]:
                quoted = quoted.replace(" as:", " with a 0.35 um space check while its message says a 0.5 um gate length:")
        out += [
            "## The planted thick-oxide violation",
            "",
            f"`{planted.get('file')}` is {planted.get('what')}. What each deck answered on it:",
            "",
            smoke._table(
                [
                    [
                        f"`{DECK_LABEL[run['kind']]}`",
                        run["switches"],
                        f"`{run.get('status')}`",
                        str(run.get("violation_count")),
                        ", ".join(f"`{r}`" for r in run.get("thick_oxide_caught") or []) or "none",
                        str(len(run.get("thick_oxide_declared") or [])),
                    ]
                    for name, run in runs.items()
                    if name != "drc_pdk_feol"
                ],
                ["deck", "switches", "status", "violations", "thick-oxide rules flagged", "of the thick-oxide rules declared"],
            ),
            "",
            "Proven to execute, by the planted violation: "
            + (", ".join(f"`{r}`" for r in coverage.get("proven_to_execute") or []) or "nothing")
            + ". A rule id a deck declares is not proof the rule is faithful to the DRM. "
            + (f"For example, {quoted}." if caveat else ""),
            "",
        ]
        warned = [run for run in runs.values() if run.get("warnings")]
        for run in warned:
            out += [
                f"klt warned on `{DECK_LABEL[run['kind']]}`: "
                + " ".join(f"({w['category']}) {w['text']}" for w in run["warnings"]),
                "",
            ]
    rows = coverage.get("rows") or []
    if rows:
        neither = ", ".join(f"`{r}`" for r in coverage.get("checked_by_neither") or []) or "none"
        only = ", ".join(f"`{r}`" for r in coverage.get("only_in_sibling") or []) or "none"
        out += [
            "## Which deck checks each untranscribed rule",
            "",
            smoke._table(
                [
                    [
                        f"`{row['rule']}`",
                        ", ".join(f"`{DECK_LABEL[k]}`" for k in row["declared_by"]) or "none",
                        str(row.get(f"{SOURCE_DECK}_line") or "--"),
                        row.get("note") or "--",
                    ]
                    for row in rows
                ],
                ["rule", "declared by", f"{SOURCE_DECK} line", "note"],
            ),
            "",
            f"Checked by no deck here: {neither}. Only in `{SIBLING_DECK}`: {only}. The curated `{DECK}` "
            f"deck lists all {len(rows)} as unmodeled, so it checks none of them.",
            "",
        ]
    out += [
        "## Reading the record",
        "",
        "Every file beside this one is the run's own: `*.json` are verbatim `klt --format json` reports, "
        "`*.request.json` the request documents, `smoke_devices.gds` the smoke layout copied from its own "
        "record, `planted_hvdifftap14.gds` the planted violation and `record.json` the digests and verdicts. "
        f"The deck copies the requests name (`{DERIVED_NAME}`, `{SOURCE_DECK}`) are the PDK's bytes and are "
        "not committed; their digests and the one-line diff above say exactly what ran. Re-running writes a "
        "new record beside this one and never changes this one.",
        "",
    ]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PDK-deck DRC on the smoke layout (thick-oxide rules).")
    parser.add_argument("--out", default=None, help="record directory to create (default: layout/smoke/reports/pdk-drc/<id>)")
    parser.add_argument("--klt", default=" ".join(KLT), help="command that runs klt (default: klt)")
    parser.add_argument("--supersedes", metavar="ID", help="record id this run replaces as current evidence")
    parser.add_argument("--because", metavar="TEXT", help="why it does (required with --supersedes)")
    parser.add_argument("--smoke-record", metavar="ID", help="device-recognition record whose layout is checked (default: LATEST)")
    args = parser.parse_args(argv)
    if bool(args.supersedes) != bool(args.because):
        parser.error("--supersedes and --because go together")
    if args.supersedes and not (REPORTS_DIR / args.supersedes / "record.json").is_file():
        parser.error(f"--supersedes: no record {args.supersedes!r} under {REPORTS_DIR}/")
    if args.smoke_record and not (smoke.REPORTS_DIR / args.smoke_record / "record.json").is_file():
        parser.error(f"--smoke-record: no record {args.smoke_record!r} under {smoke.REPORTS_DIR}/")
    supersedes = {"record_id": args.supersedes, "reason": args.because} if args.supersedes else None
    klt = tuple(shlex.split(args.klt)) or KLT
    try:
        code, result = run(klt, Path(args.out).resolve() if args.out else None, supersedes, args.smoke_record)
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
    print(f"{result['status'].upper()}: PDK-deck DRC on the smoke layout")
    for entry in result["verdicts"]:
        mark = "PASS" if entry["status"] == "pass" else "FAIL"
        print(f"  {mark} {entry['name']}: {entry['detail']}")
    if result.get("record_dir"):
        print(f"record: {result['record_dir']} ({result['status']})")
    return code


if __name__ == "__main__":
    sys.exit(main())
