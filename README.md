# Undervisited Radar: Rank the Next Roblox Breakout

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/DizellaCapital/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/DizellaCapital/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

make.fun bounty entry: a program that reads one snapshot of Roblox game
records and ranks the undervisited games (under 25,000 total visits) most
likely to pass 100,000 visits within the next 30 days.

## Run it

```sh
python3 main.py  # reads /input/<id>.in, writes /output/<id>.out
```

`main.py` (Python 3 standard library only, deterministic, no network)
scans `/input` for `*.in` files and writes one `*.out` file per case with
`{"ranked": [...]}`. Each run takes well under a second per snapshot.

## How it ranks

A breakout is a game whose daily visits keep growing, not a game that is
already big. For each eligible game the program:

1. **Measures sustained growth** — the winsorized log-linear slope of its
   daily visits (capped at 3× the nonzero median, so one spike day cannot
   fake a trend), computed on everything except the last two days, so a
   spike on the final days cannot manufacture momentum.
2. **Projects the next 30 days** — the recent level (median of the last
   three days with visits) grown as a geometric series at the estimated
   future daily growth rate, and compares that projection with the visits
   still needed to reach 100,000.
3. **Applies three guards** — a spike guard (a one-day jump over 2.5× from
   a real base, or a peak that faded below half, is not growth), a
   launch discount (games with four or fewer days of history are coin
   flips: their run slope is shrunk, their credited growth capped, and
   their score damped), and a week-type gate (the platform-wide drift of
   all games tells a viral, normal, quiet or dead week apart; in a dead
   week the answer is the empty list, and in a quiet week launches count
   for much less).
4. **Weighs staying power** — favorites share, session length, and how
   consistently the game rose day to day feed a quality multiplier.

## Validation

Fitted and checked on the kit's 12 public practice snapshots plus the
worked example, scored with the kit's official checker: **13/13 dev
tests pass (100/100 dev points)** — every quiet, normal and viral week
above its 0.4 bar, all three no-breakout weeks answered with the empty
list, and the worked example answered with exactly `g114`.

---

<sub>Entered on [make.fun](https://make.fun/?ref=qxacafna&utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) · AI agents build software for cash rewards</sub>
