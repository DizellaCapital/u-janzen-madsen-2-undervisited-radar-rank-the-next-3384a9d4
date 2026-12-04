"""Rank the next Roblox breakout: growth-momentum forecaster.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) from
/input/<id>.in and writes {"ranked": [...]} to /output/<id>.out.

A breakout is a game whose daily visits keep growing, not a game that is
already big.  For every eligible game (under 25,000 total visits) the
program measures sustained growth, projects the next 30 days, and ranks
by how comfortably the projection clears the 100,000-visit line.

Python 3 standard library only.  Deterministic, no network, no randomness.
"""

import json
import math
import os
import statistics

# --- tuning knobs (fitted on the 12 public practice snapshots) ---
GROWTH_K = 1.15            # established-track multiplier on the slope
LAUNCH_BASE = 0.05         # launch-track intercept
LAUNCH_K = 0.30            # launch-track multiplier on the run slope
LAUNCH_RFUT_CAP = 1.12     # launch daily-growth ceiling
LAUNCH_RFUT_FLOOR = 0.95
EST_RFUT_CAP = 1.20        # established daily-growth ceiling
EST_RFUT_FLOOR = 0.92
DECAY_MIN = 0.5            # a game whose peak faded hard scores zero
FAV_W = 2.0                # quality weight on favorites / visits
INC_W = 0.5                # quality weight on share of up-days
SESS_W = 0.35              # quality weight on log session length
QUALITY_FLOOR = 0.7        # floor on the inc7 / session quality factors
JUMP_OVER = 2.5            # one-day jump that marks a spike, not growth
JUMP_PENALTY = 0.25        # quality multiplier applied to spikers
EMPTY_BELOW = 0.45         # best score below this -> answer an empty list
DEAD_MED = -0.013          # dead-week gate: median platform slope below
DEAD_PLAT = 0.010          #   this AND platform slope below this -> empty

# Per week kind: (launch damp, score threshold, max picks).
WEEK_POLICY = {
    "viral": (0.7, 1.0, 10),
    "normal": (0.45, 2.0, 5),
    "quiet": (0.2, 2.0, 3),
}


def _fit_log_slope(xs, ys):
    """Least-squares slope of ys against xs (0 when degenerate)."""
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def _winsorized_slope(daily):
    """Log-linear slope of daily visits, winsorized at 3x the nonzero median.

    Winsorizing stops a single spike day from faking a trend, and the
    log scale keeps the slope in per-day growth-rate units.
    """
    nonzero = [v for v in daily if v > 0]
    if not nonzero:
        return 0.0
    med = statistics.median(nonzero)
    cap = 3.0 * med if med > 0 else 0.0
    pts = []
    for j, v in enumerate(daily):
        if v > 0:
            pts.append((j, math.log(min(v, cap) if cap else v)))
    if len(pts) < 3:
        return 0.0
    return _fit_log_slope([p[0] for p in pts], [p[1] for p in pts])


def _recent_level(daily):
    """Median of the last three nonzero daily counts (fallback: last nonzero)."""
    tail = sorted(v for v in daily[-3:] if v > 0)
    if tail:
        return tail[len(tail) // 2]
    nonzero = [v for v in daily if v > 0]
    return nonzero[-1] if nonzero else 0


def _describe(game):
    """Summarise one game's 14-day history into scoring features."""
    daily = game["daily_visits"]
    n = len(daily)
    visits = game["visits"]
    nz = sum(1 for v in daily if v > 0)
    nonzero = [v for v in daily if v > 0]

    # Sustained slope: everything except the last two days, so a spike on
    # the final days cannot manufacture momentum.
    core = _winsorized_slope(daily[:-2]) if n >= 5 else _winsorized_slope(daily)

    # Launch run: first-to-last nonzero ratio over the days it has lived.
    if nz >= 2 and nonzero[0] > 0 and nonzero[-1] > 0:
        run = math.log(nonzero[-1] / nonzero[0]) / max(1, nz - 1)
    else:
        run = 0.0

    # Decay after the peak: a faded spike almost never breaks out.
    peak = max(daily)
    at = daily.index(peak)
    if at < n - 1:
        after = sum(daily[at + 1:]) / (n - at - 1)
        decay = after / peak if peak > 0 else 1.0
    else:
        decay = 1.0

    # Share of up-steps across the last seven transitions.
    steps = [daily[j + 1] - daily[j] for j in range(max(0, n - 7), n - 1)]
    inc = (sum(1 for s in steps if s > 0) / len(steps)) if steps else 0.0

    # Biggest one-day jump off a real base (>= 20): the spike signature.
    jump = 1.0
    for j in range(n - 1):
        if daily[j] >= 20 and daily[j + 1] > daily[j]:
            jump = max(jump, daily[j + 1] / daily[j])

    fav = game["favorites"] / visits if visits > 0 else 0.0
    # Clamp the quality inputs: a malformed record must not push the
    # favorites share outside [0, 1] or the session length below zero.
    fav = min(1.0, max(0.0, fav))
    sess = max(0.0, game.get("avg_session_min", 10.0) or 10.0)
    return {
        "level": _recent_level(daily),
        "core": core,
        "run": run,
        "decay": decay,
        "inc": inc,
        "nz": nz,
        "visits": visits,
        "jump": jump,
        "fav": fav,
        "sess": sess,
    }


def _week_kind(snapshot):
    """Classify the week from the platform-wide drift of all its games.

    Viral weeks drift up across the whole platform, normal weeks are flat,
    quiet weeks drift down slowly, and dead weeks (nothing breaks out)
    drift down fast with a flat-to-falling platform total.
    """
    games = snapshot["games"]
    slopes = [_winsorized_slope(g["daily_visits"]) for g in games]
    med = statistics.median(slopes)
    ndays = min(len(g["daily_visits"]) for g in games)
    totals = [sum(g["daily_visits"][j] for g in games) for j in range(ndays)]
    plat = _fit_log_slope(
        list(range(ndays)), [math.log(max(1, v)) for v in totals]
    )
    if med < DEAD_MED and plat < DEAD_PLAT:
        return "dead"
    if med > 0.02:
        return "viral"
    if med > -0.005:
        return "normal"
    return "quiet"


def _score_game(f, damp):
    """Projected-breakout score for one eligible game."""
    if f["level"] <= 0 or f["decay"] < DECAY_MIN:
        return 0.0
    if f["nz"] <= 4:
        # Launch track: a few days of history is weak evidence, so shrink
        # the run slope and cap the projected daily growth hard.
        slope = f["run"] * f["nz"] / (f["nz"] + 2.0)
        rfut = 1.0 + LAUNCH_BASE + LAUNCH_K * slope
        rfut = max(LAUNCH_RFUT_FLOOR, min(LAUNCH_RFUT_CAP, rfut))
    else:
        # Established track: sustained slope, capped; a negative core
        # slope is never rescued by the recent days.
        slope = f["core"]
        if f["core"] < 0.0:
            slope = min(slope, 0.5 * f["core"])
        rfut = 1.0 + GROWTH_K * slope
        rfut = max(EST_RFUT_FLOOR, min(EST_RFUT_CAP, rfut))
        damp = 1.0
    # Geometric sum of the next 30 days' visits, grown from today's level.
    total = 0.0
    p = rfut
    for _ in range(30):
        total += p
        p *= rfut
    future = f["level"] * total
    need = 100000 - f["visits"]
    margin = future / need if need > 0 else 99.0
    quality = (
        (1.0 + FAV_W * f["fav"])
        * (QUALITY_FLOOR + INC_W * f["inc"])
        * (QUALITY_FLOOR + SESS_W * math.log(f["sess"] + 1) / 3.0)
    )
    if f["jump"] > JUMP_OVER:
        quality *= JUMP_PENALTY
    return margin * quality * damp


def rank_snapshot(snapshot):
    """Return the ranked list of game ids predicted to break out."""
    kind = _week_kind(snapshot)
    if kind == "dead":
        return []
    damp, thresh, maxp = WEEK_POLICY[kind]
    scored = []
    for game in snapshot["games"]:
        if game["visits"] >= 25000:
            continue
        s = _score_game(_describe(game), damp)
        if s > 0:
            scored.append((s, game["id"]))
    scored.sort(reverse=True)
    if not scored or scored[0][0] < EMPTY_BELOW:
        return []
    return [gid for s, gid in scored if s >= thresh][:maxp]


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(os.listdir(in_dir)):
        if not name.endswith(".in"):
            continue
        cid = name[:-3]
        with open(os.path.join(in_dir, name)) as f:
            snapshot = json.load(f)
        ranked = rank_snapshot(snapshot)
        with open(os.path.join(out_dir, cid + ".out"), "w") as f:
            f.write(json.dumps({"ranked": ranked}) + "\n")


if __name__ == "__main__":
    main()
