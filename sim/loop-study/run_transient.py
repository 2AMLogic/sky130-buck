#!/usr/bin/env python3
"""Matched averaged and ideal-switch 237.5 <-> 250 mA load ramps (issue #40).

    python3 sim/loop-study/run_transient.py [--out DIR]

Python standard library only (``harness/looptran.py``). Two points, both
directions, both PWM trigger phases, each at T/200, T/400 and T/800: one
process, tens of minutes. Writes one append-only JSON record.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import sys
import time
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parent
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(HERE))

from harness import loopstudy as L  # noqa: E402
from harness import looptran as T  # noqa: E402
from harness import rational as R  # noqa: E402
import run_study as S  # noqa: E402

LEVELS = (200, 400, 800)          # steps per switching period
SETTLE, POST, WINDOW = 600, 600, 20
CONFIRM = 20
LOADS = (0.2375, 0.25)


def points() -> list:
    typical = next(f for f in L.fixtures() if f.kind == "typical")
    boundary = L.Fixture("boundary_Llo_typical", "boundary", **{**L.TYPICAL, "l_ind": 1.76e-6})
    return [("nominal", typical, 1.8, 3.3, 2.0e6), ("near_boundary", boundary, 2.5, 5.5, 1.7e6)]


def window_stats(cycles: list, v_cycle: list, first: int) -> dict:
    cs = cycles[first:first + WINDOW]
    out = {"first_cycle": first, "mean_vout_v": sum(v_cycle[first:first + WINDOW]) / WINDOW}
    if "il_max" in cs[0]:
        peaks = [c["il_max"] for c in cs]
        on = [(c["t_off"] - c["t_on"]) if c["t_off"] is not None else math.nan for c in cs]
        out.update(mean_il_peak_a=sum(peaks) / WINDOW, mean_on_s=sum(on) / WINDOW,
                   peak_spread=max(abs(p / (sum(peaks) / WINDOW) - 1) for p in peaks),
                   on_spread=max(abs(x / (sum(on) / WINDOW) - 1) for x in on))
    return out


def settled(a: dict, b: dict) -> bool:
    ok = abs(a["mean_vout_v"] / b["mean_vout_v"] - 1) < 1e-3
    if "mean_il_peak_a" in a:
        ok = ok and abs(a["mean_il_peak_a"] / b["mean_il_peak_a"] - 1) < 1e-2
        ok = ok and all(w[k] < 1e-2 for w in (a, b) for k in ("peak_spread", "on_spread"))
    return ok


def measure(plant, trace, cycles, q_slow: float) -> dict:
    """Settled means, settling bounds and the trailing-mean pieces of a run."""
    period = plant.period
    v_cycle = [c["q"] / period for c in cycles]
    pre = [window_stats(cycles, v_cycle, SETTLE - k * WINDOW) for k in (2, 1)]
    post = [window_stats(cycles, v_cycle, len(cycles) - k * WINDOW) for k in (2, 1)]
    bound = abs(post[1]["mean_vout_v"] - post[0]["mean_vout_v"]) * q_slow / (1 - q_slow)
    if "il_max" in cycles[0]:
        # switched: ringing is not resolved by the grid, so use the exact
        # integral; the between-knot error is estimated by second differences
        pieces = T.integral_mean_pieces(trace.t, trace.q, plant.steps)
        error = max(abs(p[2] - 0.5 * (o[2] + q[2])) for o, p, q in zip(pieces, pieces[1:], pieces[2:]))
    else:
        # averaged: a smooth trace, the piecewise-linear rule of spec 0.4,
        # checked at the knots against the exact integral
        pieces = T.trailing_mean_pieces(trace.t, trace.v, period)
        exact = T.integral_mean_pieces(trace.t, trace.q, plant.steps)
        by_time = {round(p[0] / plant.h): p[2] for p in exact}
        error = max(abs(p[2] - by_time[k]) for p in pieces
                    for k in [round(p[0] / plant.h)] if k in by_time and abs(p[0] / plant.h - k) < 1e-6)
    return {"switched": "il_max" in cycles[0], "pieces": pieces, "pre": pre, "post": post, "mean": post[1]["mean_vout_v"],
            "settling_bound_v": bound, "mean_error_v": error,
            "pre_settled": settled(*pre), "post_settled": settled(*post)}


def spread(values: list) -> float:
    return max(abs(values[2] - values[1]), abs(values[1] - values[0]))


def local_error(measured: dict, at: float | None, period: float) -> float:
    """Between-knot error of the trailing mean near a final entry: for the
    switched trace the largest second difference within two periods of ``at``
    (the global figure when there is no entry to localise)."""
    if at is None or not measured["switched"]:
        return measured["mean_error_v"]
    ps = [p for p in measured["pieces"] if abs(p[0] - at) <= 2 * period]
    return max(abs(p[2] - 0.5 * (o[2] + q[2])) for o, p, q in zip(ps, ps[1:], ps[2:]))


def compare(plant, onset: float, runs: dict) -> dict:
    """Peak and recovery of both models at every resolution, with intervals."""
    period, confirm = plant.period, CONFIRM * plant.period
    levels = {}
    for n in LEVELS:
        row = {}
        a, s = runs[n]["avg"], runs[n]["sw"]
        peak_a = T.peak_deviation(a["pieces"], a["mean"], onset)
        for tag, m in (("avg", a), ("sw", s)):
            row[tag] = {"peak_v": T.peak_deviation(m["pieces"], m["mean"], onset), "settled_mean_v": m["mean"],
                        "settling_bound_v": m["settling_bound_v"], "mean_error_v": m["mean_error_v"],
                        "recovery_s": None, "last_outside_s": None}
        center, half = a["mean"], 0.1 * peak_a
        row["band"] = {"center_v": center, "half_v": half}
        for tag, m in (("avg", a), ("sw", s)):
            rec, last = T.recovery(m["pieces"], center, half, onset, confirm)
            row[tag]["recovery_s"], row[tag]["last_outside_s"] = rec, last
            tail = [p for p in m["pieces"] if p[0] >= m["pieces"][-1][1] - WINDOW * period]
            row[tag]["steady_range_outside_band"] = any(
                abs(y - center) > half for p in tail for y in (p[2], T._end(p)))
        levels[n] = row

    finest = levels[LEVELS[-1]]
    out = {"levels": levels}
    # peak
    u = {t: spread([levels[n][t]["peak_v"] for n in LEVELS]) + finest[t]["mean_error_v"]
         + finest[t]["settling_bound_v"] for t in ("avg", "sw")}
    iv = {n: {t: (max(0.0, levels[n][t]["peak_v"] - u[t]), levels[n][t]["peak_v"] + u[t]) for t in u}
          for n in LEVELS}
    out["peak"] = {"uncertainty_v": u, "intervals_v": iv,
                   "margin": {n: [float(x) for x in T.margin(iv[n]["avg"], iv[n]["sw"])] for n in LEVELS},
                   "converged": all(spread([levels[n][t]["peak_v"] for n in LEVELS]) <= 1e-3 for t in u)}
    # recovery: move the band by every supported voltage error
    local = {t: local_error(runs[LEVELS[-1]][t], None if finest[t]["last_outside_s"] is None
                             else onset + finest[t]["last_outside_s"], period) for t in ("avg", "sw")}
    band_u = (spread([levels[n]["band"]["center_v"] for n in LEVELS]) + finest["avg"]["settling_bound_v"]
              + finest["avg"]["mean_error_v"] + 0.1 * u["avg"])
    rec_iv, converged, u_t = {}, True, {}
    band_sens = {}
    for t in ("avg", "sw"):
        times = [levels[n][t]["recovery_s"] for n in LEVELS]
        if any(x is None for x in times):
            rec_iv[t], converged = None, False
            continue
        m = runs[LEVELS[-1]][t]
        dv = band_u + local[t] + finest[t]["settling_bound_v"]
        lo, _ = T.recovery(m["pieces"], finest["band"]["center_v"], finest["band"]["half_v"] + dv, onset, confirm)
        hi, _ = T.recovery(m["pieces"], finest["band"]["center_v"], max(0.0, finest["band"]["half_v"] - dv),
                           onset, confirm)
        converged = converged and spread(times) <= period / 200
        band_sens[t] = {"band_uncertainty_v": dv, "earliest_s": lo, "latest_s": hi}
        if lo is None or hi is None:
            rec_iv[t] = None
            continue
        u_t[t] = max(times[-1] - lo, hi - times[-1], 0.0) + spread(times)
        rec_iv[t] = (max(0.0, times[-1] - u_t[t]), times[-1] + u_t[t])
    rec = {"band_sensitivity": band_sens, "local_error_v": local, "intervals_s": rec_iv, "converged": converged, "margin": None}
    if rec_iv["avg"] and rec_iv["sw"]:
        rec["margin"] = {}
        for n in LEVELS:
            pair = [(max(0.0, levels[n][t]["recovery_s"] - u_t[t]), levels[n][t]["recovery_s"] + u_t[t])
                    for t in ("avg", "sw")]
            rec["margin"][n] = [float(x) for x in T.margin(*pair)]
    # deadline failure: switched still outside at or after 1.3 A_hi
    rec["late_failure"] = bool(rec_iv["avg"]) and all(
        levels[n]["sw"]["last_outside_s"] is not None
        and levels[n]["sw"]["last_outside_s"] >= 1.3 * rec_iv["avg"][1] for n in LEVELS)
    rec["steady_range_failure"] = all(levels[n]["sw"]["steady_range_outside_band"] for n in LEVELS)
    out["recovery"] = rec
    return out


def grade(cmp: dict, mode_ok, settled_ok: bool) -> dict:
    out = {}
    for name in ("peak", "recovery"):
        block = cmp[name]
        margins = [None] if block["margin"] is None else [block["margin"][n] for n in LEVELS]
        g = T.grade_margin(margins, mode_ok)
        if mode_ok is True:
            if not settled_ok:
                g = {"grade": "ungraded", "why": "a settling screen failed"}
            elif name == "recovery" and (block["late_failure"] or block["steady_range_failure"]):
                g = {"grade": "fail", "why": "switched trace is outside the common band "
                     + ("after 1.3 x averaged recovery" if block["late_failure"] else "in steady state")}
            elif not block["converged"]:
                g = {"grade": "ungraded", "why": "refinement tolerance not met or recovery unconfirmed"}
        out[name] = g
    return out


def run_point(name, fixture, vout, vin, fsw) -> dict:
    amp, _ = S.fitted_amplifier()
    comp = replace(S.candidate_ff(), ff_hz=fsw / math.pi)
    period = 1.0 / fsw
    out = {"point": name, "vout": vout, "vin": vin, "fsw_hz": fsw, "fixture": fixture.name,
           "fixture_values": {**fixture.values(), "c_wind_f": fixture.c_wind, "c_pad_f": fixture.c_pad,
                              "c_in_f": fixture.c_in, "r_feed_ohm": fixture.r_feed, "esl_h": fixture.esl,
                              "esl_in_h": fixture.esl_in},
           "compensator": comp.describe(), "ac": [], "runs": []}
    poles = {}
    for iload in LOADS:
        bench = L.AveragedBuck(fixture, L.OperatingPoint(vout, vin, iload), comp, amp)
        model = bench.rational()
        an = bench.analyze(model)
        slow = max(r.real for r in R.poly_roots(model.closed))
        poles[iload] = slow
        out["ac"].append({"iload": iload, "stable": an.stable, "slowest_pole_per_s": slow,
                          "unity": [[c.hz, c.pm_deg] for c in an.unity],
                          "negative_real": [[c.hz, c.gm_db] for c in an.negative_real],
                          "grade": an.grade(fc_band=S.FC_BAND, pm_min=S.PM_MIN, gm_min=S.GM_MIN)})
    for i0, i1 in (LOADS, LOADS[::-1]):
        plant = {n: T.Plant(fixture, L.OperatingPoint(vout, vin, i0), comp, amp, fsw, n) for n in LEVELS}
        # settled trace without a step: the trigger times of cycle SETTLE
        _, cycles, _ = T.simulate_switched(plant[200], T.Load(i0, i0, 0.0), SETTLE + 1, record_from=SETTLE)
        cyc = cycles[SETTLE]
        triggers = [("hs_turn_on", cyc["t_on"]), ("hs_turn_off", cyc["t_off"])]
        modes = {}
        for trig, when in triggers:
            entry = {"i_from_a": i0, "i_to_a": i1, "trigger": trig, "onset_s": when}
            if when is None:
                out["runs"].append({**entry, "error": "no trigger edge in the settled cycle"})
                continue
            started = time.time()
            load = T.Load(i0, i1, when)
            q_slow = math.exp(max(poles[i0], poles[i1]) * WINDOW * period) if max(poles.values()) < 0 else None
            if q_slow is None:
                out["runs"].append({**entry, "error": "averaged loop is unstable at this point"})
                continue
            runs, checks = {}, {}
            for n in LEVELS:
                runs[n] = {}
                for tag, fn in (("avg", T.simulate_averaged), ("sw", T.simulate_switched)):
                    key = (tag, n)
                    trace, cycles, modes[key] = fn(plant[n], load, SETTLE + POST, record_from=SETTLE - 2 * WINDOW - 5,
                                                   modes=modes.get(key))
                    runs[n][tag] = measure(plant[n], trace, cycles, q_slow)
                    if tag == "sw":
                        checks[n] = T.mode_check(cycles, SETTLE - 2 * WINDOW)
                        entry.setdefault("il_before_ramp_a", cycles[SETTLE]["il_min"])
            verdicts = {c["ok"] for c in checks.values()}
            mode_ok = verdicts.pop() if len(verdicts) == 1 else None
            cmp = compare(plant[200], when, runs)
            screens = {f"{tag}_{n}": [runs[n][tag]["pre_settled"], runs[n][tag]["post_settled"]]
                       for n in LEVELS for tag in ("avg", "sw")}
            entry.update(mode=checks, mode_ok=mode_ok, settling_screens=screens,
                         windows={f"{tag}_{n}": {"pre": runs[n][tag]["pre"], "post": runs[n][tag]["post"]}
                                  for n in LEVELS for tag in ("avg", "sw")},
                         comparison=cmp, grade=grade(cmp, mode_ok, all(all(v) for v in screens.values())),
                         seconds=round(time.time() - started, 1))
            fine = cmp["levels"][LEVELS[-1]]
            print(name, f"{i0 * 1e3:g}->{i1 * 1e3:g}", trig, "mode", mode_ok,
                  {t: (round(fine[t]["peak_v"] * 1e3, 4), fine[t]["recovery_s"], fine[t]["last_outside_s"])
                   for t in ("avg", "sw")}, {k: v["grade"] for k, v in entry["grade"].items()},
                  f"{entry['seconds']} s", flush=True)
            out["runs"].append(entry)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(HERE / "records"))
    a = ap.parse_args(argv)
    _, fit = S.fitted_amplifier()
    results = [run_point(*p) for p in points()]
    record = {
        "schema": 1,
        "kind": "matched averaged vs ideal-switch load ramps (simulated, not measured)",
        "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        "python": sys.version.split()[0],
        "source_sha256": {p: hashlib.sha256((SIM / p).read_bytes()).hexdigest() for p in
                          ("harness/loopstudy.py", "harness/looptran.py", "harness/ampfit.py",
                           "loop-study/run_study.py", "loop-study/run_transient.py")},
        "amplifier_fit": fit,
        "method": {"solver": "piecewise matrix exponential (stdlib)", "steps_per_period": list(LEVELS),
                   "event_resolution": f"h / 2**{T.EVENT_BITS}", "r_on_ohm": T.R_ON,
                   "comparator_blanking_s": T.BLANK_S, "dead_time_s": 0.0, "settle_cycles": SETTLE,
                   "post_cycles": POST, "ramp_a_per_s": T.RAMP_A_PER_S,
                   "settling_bound": "D q/(1-q), D the change between the last two 20-cycle means, "
                                     "q from the slowest averaged-model pole (model based, not a proof)"},
        "points": results,
    }
    text = json.dumps(S.json_safe(record), indent=1, sort_keys=True, allow_nan=False)
    sha = hashlib.sha256(json.dumps(S.json_safe(results), sort_keys=True).encode()).hexdigest()[:12]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{record['generated_utc']}-tran-{sha}.json"
    path.write_text(text + "\n")
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
