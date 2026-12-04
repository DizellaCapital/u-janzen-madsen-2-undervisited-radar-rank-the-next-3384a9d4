"""Undervisited Radar: rank Roblox games under 25k visits most likely to
pass 100k visits in the next 30 days.

Growth-momentum forecaster, not a level ranker.  For each game it measures a
winsorized log-slope of daily visits (last two days dropped, so a spike that
has not stuck yet cannot carry the pick), a level from the last nonzero days,
and a run slope for fresh launches.  A projected 30-day future (geometric
growth at the fitted rate) is compared with the visits still needed to reach
100k; quality multipliers (favorites share, session length, share of rising
days) and a penalty for one-day spikes shape the final score.  The whole
platform's drift classifies the week (viral / normal / quiet / dead) and
sets the launch damp, the score threshold and the list length; dead weeks
answer with an empty list.

Stdlib only, deterministic, no network, no randomness.
"""
import json
import math
import os
import statistics

K = 1.15
EMPTY_BELOW = 0.45
DEAD_MED = -0.013
DEAD_PLAT = 0.010
# week type -> (launch damp, score threshold, max picks)
POLICY = {"viral": (0.7, 1.0, 10), "normal": (0.45, 2.0, 5), "quiet": (0.2, 2.0, 3)}


def linfit(xs, ys):
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if not den:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def winslope(days):
    """Log-linear slope of daily visits, winsorized at 3x the nonzero median."""
    nz = [v for v in days if v > 0]
    med = statistics.median(nz) if nz else 0.0
    cap = 3.0 * med if med > 0 else 0.0
    pts = [(j, math.log(min(v, cap) if cap else v))
           for j, v in enumerate(days) if v > 0]
    if len(pts) < 3:
        return 0.0
    return linfit([p[0] for p in pts], [p[1] for p in pts])


def features(g):
    d = g["daily_visits"]
    n = len(d)
    visits = g["visits"]
    nzvals = [v for v in d if v > 0]
    nz = len(nzvals)
    tail = sorted(v for v in d[-3:] if v > 0)
    if tail:
        level = tail[len(tail) // 2]
    elif nzvals:
        level = nzvals[-1]
    else:
        level = 0
    core = winslope(d[:-2]) if n >= 5 else winslope(d)
    if nz >= 2 and nzvals[0] > 0 and nzvals[-1] > 0:
        run = math.log(nzvals[-1] / nzvals[0]) / max(1, nz - 1)
    else:
        run = 0.0
    mx = max(d) if d else 0
    amax = d.index(mx) if d else 0
    if amax < n - 1:
        post = sum(d[amax + 1:]) / max(1, n - amax - 1)
    else:
        post = d[-1] if d else 0
    decay = post / mx if mx > 0 else 1.0
    steps = [d[j + 1] - d[j] for j in range(max(0, n - 7), n - 1)]
    inc7 = sum(1 for s in steps if s > 0) / len(steps) if steps else 0.0
    jump = 1.0
    for j in range(n - 1):
        if d[j] >= 20 and d[j + 1] > d[j]:
            jump = max(jump, d[j + 1] / d[j])
    fav = g["favorites"] / visits if visits > 0 else 0.0
    fav = min(1.0, max(0.0, fav))
    sess = g.get("avg_session_min", 10.0) or 10.0
    sess = max(0.0, sess)
    return {"level": level, "core": core, "run": run, "decay": decay,
            "inc7": inc7, "nz": nz, "visits": visits, "jump": jump,
            "fav": fav, "sess": sess}


def score_game(f, damp_launch):
    if f["level"] <= 0 or f["decay"] < 0.5:
        return 0.0
    if f["nz"] <= 4:
        # fresh launch: shrunk run slope, capped growth, heavy damp
        slope = f["run"] * f["nz"] / (f["nz"] + 2.0)
        rfut = min(1.12, max(0.95, 1.0 + 0.05 + 0.3 * slope))
        damp = damp_launch
    else:
        slope = f["core"]
        if f["core"] < 0:
            slope = min(slope, 0.5 * f["core"])
        rfut = min(1.20, max(0.92, 1.0 + K * slope))
        damp = 1.0
    fut = 0.0
    p = rfut
    for _ in range(30):
        fut += p
        p *= rfut
    fut *= f["level"]
    need = 100000 - f["visits"]
    margin = fut / need if need > 0 else 99.0
    q = ((1.0 + 2.0 * f["fav"]) * (0.7 + 0.5 * f["inc7"])
         * (0.7 + 0.35 * math.log(f["sess"] + 1) / 3.0))
    if f["jump"] > 2.5:
        q *= 0.25
    return margin * q * damp


def week_kind(games):
    """Classify the week from the platform-wide drift of all games."""
    slopes = [winslope(g["daily_visits"]) for g in games]
    med = statistics.median(slopes)
    nd = min(len(g["daily_visits"]) for g in games)
    tot = [sum(g["daily_visits"][j] for g in games) for j in range(nd)]
    plat = linfit(list(range(nd)), [math.log(max(1, v)) for v in tot])
    if med < DEAD_MED and plat < DEAD_PLAT:
        return "dead"
    if med > 0.02:
        return "viral"
    if med > -0.005:
        return "normal"
    return "quiet"


def rank_snapshot(snap):
    games = snap["games"]
    kind = week_kind(games)
    if kind == "dead":
        return []
    damp, thresh, maxp = POLICY[kind]
    scored = []
    for g in games:
        if g["visits"] >= 25000:
            continue
        s = score_game(features(g), damp)
        if s > 0:
            scored.append((s, g["id"]))
    scored.sort(reverse=True)
    if not scored or scored[0][0] < EMPTY_BELOW:
        return []
    return [gid for s, gid in scored if s >= thresh][:maxp]


def main():
    ind = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    outd = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(outd, exist_ok=True)
    for name in sorted(os.listdir(ind)):
        if not name.endswith(".in"):
            continue
        with open(os.path.join(ind, name), encoding="utf-8") as fh:
            snap = json.load(fh)
        picks = rank_snapshot(snap)
        out = os.path.join(outd, name[:-3] + ".out")
        with open(out, "w", encoding="utf-8") as fh:
            json.dump({"ranked": picks}, fh)


if __name__ == "__main__":
    main()
