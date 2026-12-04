# Undervisited Radar — Rank the Next Roblox Breakout

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/DizellaCapital/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/DizellaCapital/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry for the [Undervisited Radar bounty](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4): rank the Roblox games under 25,000 visits most likely to pass 100,000 visits within 30 days.

## How it works

`main.py` (Python 3.13, stdlib only, deterministic, no network) reads one
snapshot JSON from `/input/<id>.in` and writes `{"ranked": [...]}` to
`/output/<id>.out`.

- **Growth, not level.** Each game is scored by a winsorized log-slope of
  its daily visits (last two days dropped, so a spike that has not stuck
  cannot carry the pick) plus a level from its last nonzero days.
- **Two tracks.** Fresh launches (≤4 nonzero days) use a shrunk run slope
  with capped growth and a heavy damp; established games use the core slope
  with a 30-day geometric projection against the visits still needed to
  reach 100k.
- **Spike penalty.** A single-day jump over 2.5× from a real base, followed
  by decay, quarters the quality multiplier.
- **Quality.** Favorites share, session length and the share of rising days
  in the last week multiply the margin.
- **Week type.** The platform-wide drift of all games classifies the week
  as viral, normal, quiet or dead, and sets the launch damp, the score
  threshold and the list length. Dead weeks answer with an empty list.

## Dev score

13/13 public examples pass with the kit's official checker (100/100 points):
ex1 1.00, p01–p09 0.42–0.86, p10–p12 1.00 (empty lists on no-breakout weeks).
Runtime ~0.02 s per test (limit 2 s).

## Run locally

```sh
MAKEFUN_INPUT_DIR=examples/reference MAKEFUN_OUTPUT_DIR=/tmp/out python3 main.py
```
