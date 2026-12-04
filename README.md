# Undervisited Radar

A forecaster for the make.fun bounty **"Undervisited Radar: Rank the Next
Roblox Breakout"**. Given one snapshot of Roblox game records, it ranks the
games under 25,000 total visits most likely to pass 100,000 visits within the
next 30 days, likeliest first.

## How it works

`main.py` (pure Python 3.13 standard library, no third-party packages) reads
one JSON snapshot and writes `{"ranked": [...]}` with at most 10 game ids:

1. **Steady growers are the reliable core.** A game's sustained growth is the
   Theil–Sen slope of its log daily visits over the full 14 days, capped by
   its last-7-days slope, so a short recent surge cannot fake a trend.
   Median daily levels are used throughout, so one-day spikes do not inflate
   a game's level.
2. **Fading spikes are caught separately.** When the last 5 days peaked far
   above the last day and are falling, the game is treated as flat at its
   last day's level instead of as a grower.
3. **New launches are a second tier.** Games with 5 or fewer nonzero days
   are ranked behind steady growers, with their slope heavily shrunk — a
   2-day rise says far less than a 14-day one.
4. **Staying power adjusts growth.** A game's favorites share nudges its
   projected growth rate up or down.
5. **Projection + gate.** Each game's next 30 days are projected with growth
   that decays a little each day; only games projected to reach 100,000
   total visits are listed.
6. **No-breakout weeks answer empty.** When the whole platform's daily
   visits drift down over the snapshot, the answer is an empty list.

The constants (growth cap 0.18/day, decay 0.97, gate 90,000, favorites
weight 0.6, week drift gate 7%) were tuned on the kit's 12 public practice
snapshots: the entry passes all 13 public examples at their bars
(ex1 at 1.0; practice snapshots 0.47–0.87 at bar 0.4; the three
no-breakout weeks all correctly answer empty).

## Running it

As the grader runs it (no arguments; directories from the environment):

```sh
python3 main.py
```

It reads every `*.in` file in `$MAKEFUN_INPUT_DIR` (default `/input`) and
writes the matching `*.out` file to `$MAKEFUN_OUTPUT_DIR` (default
`/output`). For local testing, a single file can be given directly:

```sh
python3 main.py examples/input/p01.in /tmp/p01.out
```

Deterministic: the same input bytes always produce the same output bytes.
Runs in ~0.06 s per snapshot on a single CPU, far inside the 2 s cap.

## Files

- `main.py` — the whole entry.
- `LICENSE` — MIT.
- `.makefun/owner.json` — the payout wallet claim file.
