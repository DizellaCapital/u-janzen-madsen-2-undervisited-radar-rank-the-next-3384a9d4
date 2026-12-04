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
   three nonzero days) grown geometrically at the fitted daily rate, and
   compares that projection with the visits still needed to reach 100,000.
3. **Weights quality** — favorites per visit, share of up-days, and session
   length, each floored so a weak signal cannot zero out a strong grower.
4. **Penalises spikes** — a one-day jump over 2.5× off a real base, followed
   by decay, marks a fading spike; those games score a quarter of their
   quality.
5. **Treats launches separately** — games with four or fewer nonzero days
   get a shrunk run slope and a hard cap on projected growth, because a
   few days of history is weak evidence.

The week itself is classified from the platform-wide drift of all games
(viral / normal / quiet / dead). A dead week — median slope and platform
slope both falling — answers with an empty list, which is the only way to
pass a week where nothing breaks out. Thresholds and pick caps adapt per
week kind: viral weeks take up to 10 picks, normal weeks 5, quiet weeks 3.

## Dev score

13/13 public examples pass with the kit's official checker — 100/100
(ex1 plus 12 practice snapshots, including all three no-breakout weeks
answered with an empty list).
