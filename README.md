# Undervisited Radar: Rank the Next Roblox Breakout

A pure-Python-stdlib forecaster that reads a snapshot of Roblox games
and ranks the under-visited games (under 25,000 total visits) most
likely to pass 100,000 total visits within the next 30 days.

## How it works

1. **Sustained growth** — Theil-Sen slope of log daily visits over the
   14 days before the snapshot, capped by the last-7-day slope.
2. **Fading-spike check** — a game whose last-5-day peak is over twice
   its last day, and falling, is treated as flat at that last day.
3. **New launches** — games with at most 5 nonzero days sit in a second
   tier with their slope shrunk by `(n - 1) / (n + 6)`; at most 3 of the
   final 10 picks may be new launches.
4. **Staying power** — the favorites share (favorites / visits) nudges
   growth up or down relative to the median eligible game.
5. **Projection** — daily visits are projected 30 days ahead with the
   growth rate decaying 0.97 per day, from the median of the last 3
   days as the current level. Only games projected to reach at least
   90,000 total visits are listed.
6. **Week gate** — if platform-wide total daily visits drift under 7%
   over the window, the week is judged a no-breakout week and the
   answer is an empty list.

## Usage

```sh
python3 main.py <snapshot.in> <answer.out>
```

Batch mode (as the grader runs it):

```sh
python3 main.py   # $MAKEFUN_INPUT_DIR/*.in -> $MAKEFUN_OUTPUT_DIR/*.out
```

## Requirements

- Python 3.13 (standard library only: `json`, `math`, `os`,
  `statistics`, `sys`)
- Deterministic, under 2 seconds per snapshot.

## License

MIT — see `LICENSE`.
