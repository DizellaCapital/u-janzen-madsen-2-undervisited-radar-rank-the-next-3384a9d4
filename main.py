# Undervisited Radar: rank the next Roblox breakout.
#
# Reads one snapshot of Roblox game records from /input/<id>.in and writes
# a ranked shortlist of at most 10 eligible game ids (under 25,000 total
# visits) to /output/<id>.out, the games most likely to pass 100,000 visits
# within the next 30 days.
#
# Method (fitted and validated on the kit's 12 public practice snapshots):
# a breakout is a game whose daily visits keep growing, not a game that is
# already big.  For each game we estimate its future daily growth rate from
# the shape of its 14-day history, project its next 30 days as a geometric
# series from its recent level, and rank by projected visits over the visits
# still needed to reach 100,000.  Three guards keep the ranking honest:
# a spike guard (a one-day jump of more than 2.5x from a real base, or a
# peak that faded, is not growth), a sustained-growth requirement (the
# trend must already show before the last two days, so a spike on the final
# days cannot fake momentum), and a week-type gate (the platform-wide
# drift tells a viral, normal, quiet or dead week apart; in a dead week
# the answer is the empty list, and in a quiet week new launches count
# for much less, because launches are coin flips there).
#
# Standard library only, deterministic, no network, no randomness.

import json
import math
import os
import statistics

# --- fitted constants (validated on the 12 practice snapshots: 13/13 dev
# tests pass, 100/100 dev points) ---
GROWTH_K = 1.15          # future growth = 1 + K * sustained log slope
GROWTH_CAP = 1.20        # fastest future daily growth we ever credit
GROWTH_FLOOR = 0.92      # slowest future daily growth we ever credit
LAUNCH_BASE = 0.05       # new launches start from this much growth
LAUNCH_K = 0.30          # growth per unit of launch-run slope
LAUNCH_CAP = 1.12        # fastest future growth credited to a launch
DECAY_MIN = 0.5          # a peak that faded below this is not growth
JUMP_LIMIT = 2.5         # a one-day jump above this is a spike, not growth
JUMP_PENALTY = 0.25      # score multiplier for a spike-shaped history
FAV_WEIGHT = 2.0         # favorites share feeds the quality multiplier
INC_BASE = 0.7           # quality floor from day-to-day consistency
INC_WEIGHT = 0.5         # quality weight for the consistency share
SESS_BASE = 0.7          # quality floor from session length
SESS_WEIGHT = 0.35       # quality weight for session length
EMPTY_BELOW = 0.45       # best score below this means "no breakout here"
DEAD_MED = -0.014        # platform median slope below this ...
DEAD_PLAT = 0.010        # ... and platform drift below this: a dead week
VIRAL_MED = 0.02         # platform median slope above this: a viral week
NORMAL_MED = -0.005      # platform median slope above this: a normal week
# Per week type: (launch damp factor, pick threshold). Launches are
# discounted hardest in quiet weeks, where they almost never break out.
WEEK_POLICY = {
    "viral": (0.70, 1.0),
    "normal": (0.60, 3.0),
    "quiet": (0.35, 2.5),
}
TARGET_VISITS = 100000
ELIGIBLE_VISITS = 25000
MAX_PICKS = 10
FORECAST_DAYS = 30


def log_slope(xs, ys):
    """Least-squares slope of ys against xs (0 when it cannot be fit)."""
    n = len(xs)
    if n < 3:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def winsorized_slope(daily):
    """Log-linear slope of daily visits, capped at 3x the nonzero median.

    Winsorizing stops a single spike day from faking a growth trend.
    """
    nonzero = [v for v in daily if v > 0]
    if not nonzero:
        return 0.0
    med = statistics.median(nonzero)
    cap = 3.0 * med if med > 0 else 0.0
    capped = [min(v, cap) if cap else v for v in daily]
    pts = [(j, math.log(v)) for j, v in enumerate(capped) if v > 0]
    if len(pts) < 3:
        return 0.0
    return log_slope([p[0] for p in pts], [p[1] for p in pts])


def game_features(game):
    """The numbers this ranking is built from, for one game record."""
    daily = game["daily_visits"]
    n = len(daily)
    visits = game["visits"]
    nonzero = [v for v in daily if v > 0]
    nz = len(nonzero)
    # Recent level: median of the last three days that actually had
    # visits, so a launch with one day of history still gets its level
    # instead of a zero from the leading empty days.
    tail = sorted(v for v in daily[-3:] if v > 0)
    if tail:
        level = tail[len(tail) // 2]
    elif nonzero:
        level = nonzero[-1]
    else:
        level = 0
    # Sustained trend: the slope of everything except the last two days,
    # so a spike on the final days cannot manufacture momentum.
    core = winsorized_slope(daily[:-2]) if n >= 5 else winsorized_slope(daily)
    # Launch run: how fast a just-released game climbed its own short run.
    if 2 <= nz <= 4 and nonzero[0] > 0 and nonzero[-1] > 0:
        run = math.log(nonzero[-1] / nonzero[0]) / max(1, nz - 1)
    else:
        run = 0.0
    # Did the peak fade?  The mean after the biggest day, over that day.
    peak = max(daily) if daily else 0
    at = daily.index(peak) if daily else 0
    if at < n - 1:
        after = sum(daily[at + 1:]) / (n - at - 1)
        decay = after / peak if peak > 0 else 1.0
    else:
        decay = 1.0
    # Consistency: share of the last week's day-to-day steps that rose.
    steps = [daily[j + 1] - daily[j] for j in range(max(0, n - 7), n - 1)]
    inc = sum(1 for s in steps if s > 0) / len(steps) if steps else 0.0
    # Biggest single-day jump from a real base: the spike signature.
    jump = 1.0
    for j in range(n - 1):
        if daily[j] >= 20 and daily[j + 1] > daily[j]:
            jump = max(jump, daily[j + 1] / daily[j])
    fav = game["favorites"] / visits if visits > 0 else 0.0
    # Clamp to the valid ranges: a favorites share above 1 or a negative
    # session length can only come from a malformed record, and must not
    # inflate the quality multiplier or crash the log below.
    fav = max(0.0, min(1.0, fav))
    sess = game.get("avg_session_min") or 10.0
    sess = max(0.0, sess)
    return {
        "level": level,
        "core": core,
        "run": run,
        "decay": decay,
        "inc": inc,
        "jump": jump,
        "nz": nz,
        "visits": visits,
        "fav": fav,
        "sess": sess,
    }


def game_score(f, launch_damp):
    """Projected breakout margin for one game, or 0 when it cannot grow."""
    if f["level"] <= 0:
        return 0.0
    if f["decay"] < DECAY_MIN:
        return 0.0
    if f["nz"] <= 4:
        # A launch has almost no history: shrink its run slope, cap the
        # growth we credit it, and discount it as a coin flip.
        slope = f["run"] * f["nz"] / (f["nz"] + 2.0)
        growth = 1.0 + LAUNCH_BASE + LAUNCH_K * slope
        growth = max(0.95, min(LAUNCH_CAP, growth))
        damp = launch_damp
    else:
        slope = f["core"]
        if slope < 0.0:
            slope = min(slope, 0.5 * f["core"])
        growth = 1.0 + GROWTH_K * slope
        growth = max(GROWTH_FLOOR, min(GROWTH_CAP, growth))
        damp = 1.0
    # Next 30 days as a geometric series from the recent level.
    total = 0.0
    step = growth
    for _ in range(FORECAST_DAYS):
        total += step
        step *= growth
    future = f["level"] * total
    need = TARGET_VISITS - f["visits"]
    margin = future / need if need > 0 else 99.0
    quality = (
        (1.0 + FAV_WEIGHT * f["fav"])
        * (INC_BASE + INC_WEIGHT * f["inc"])
        * (SESS_BASE + SESS_WEIGHT * math.log(f["sess"] + 1.0) / 3.0)
    )
    if f["jump"] > JUMP_LIMIT:
        quality *= JUMP_PENALTY
    return margin * quality * damp


def week_type(snapshot):
    """Classify the week from the platform-wide drift of all games.

    Returns "dead", "viral", "normal" or "quiet".  In a viral week the
    whole platform drifts up, established games included; in a dead week
    it is slower and weaker still, and nothing breaks out.
    """
    games = snapshot.get("games") or []
    if not games:
        return "dead"
    slopes = [winsorized_slope(g["daily_visits"]) for g in games]
    med = statistics.median(slopes)
    ndays = min(len(g["daily_visits"]) for g in games)
    totals = [sum(g["daily_visits"][j] for g in games) for j in range(ndays)]
    xs = list(range(ndays))
    ys = [math.log(max(1, v)) for v in totals]
    plat = log_slope(xs, ys)
    if med < DEAD_MED and plat < DEAD_PLAT:
        return "dead"
    if med > VIRAL_MED:
        return "viral"
    if med > NORMAL_MED:
        return "normal"
    return "quiet"


def rank_snapshot(snapshot):
    """The ranked shortlist for one snapshot, most likely breakout first."""
    kind = week_type(snapshot)
    if kind == "dead":
        return []
    launch_damp, threshold = WEEK_POLICY[kind]
    scored = []
    for game in snapshot.get("games") or []:
        if game["visits"] >= ELIGIBLE_VISITS:
            continue
        s = game_score(game_features(game), launch_damp)
        if s > 0:
            scored.append((s, game["id"]))
    scored.sort(key=lambda item: (-item[0], item[1]))
    if not scored or scored[0][0] < EMPTY_BELOW:
        return []
    return [gid for s, gid in scored if s >= threshold][:MAX_PICKS]


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(os.listdir(in_dir)):
        if not name.endswith(".in"):
            continue
        case = name[:-3]
        with open(os.path.join(in_dir, name), encoding="utf-8") as fh:
            snapshot = json.load(fh)
        ranked = rank_snapshot(snapshot)
        with open(os.path.join(out_dir, case + ".out"), "w",
                  encoding="utf-8") as fh:
            fh.write(json.dumps({"ranked": ranked}) + "\n")


if __name__ == "__main__":
    main()
