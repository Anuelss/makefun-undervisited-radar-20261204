"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot of game records and writes a ranked shortlist of at most
10 eligible games (under 25,000 total visits) expected to pass 100,000 visits
within the 30 days after the snapshot, likeliest first.

Method (fitted on the 12 public practice snapshots):
  * Steady growers are the reliable core: a game's sustained growth is the
    Theil-Sen slope of log daily visits over the full 14 days, capped by the
    last-7-days slope so a short recent surge cannot fake a trend.
  * A fading spike is caught separately: when the last 5 days peak far above
    the last day and are falling, the game is treated as flat at its last
    day's level instead of as a grower.
  * New launches (5 or fewer nonzero days) are ranked in a second tier with
    their slope heavily shrunk: a 2-day rise says far less than a 14-day one.
  * Favorites share nudges the growth rate up or down (staying power).
  * Each game's next 30 days are projected with growth that decays a little
    each day; only games projected to reach 100,000 total visits are listed.
  * A week whose whole platform drifts down is a week where nothing breaks
    out: when the platform-wide daily total falls, the answer is empty.

Pure Python standard library. Deterministic: same input bytes give same
output bytes. No network, no randomness.

Usage (as the grader runs it): python3 main.py
  Reads every *.in file in $MAKEFUN_INPUT_DIR (default /input) and writes
  the matching *.out file to $MAKEFUN_OUTPUT_DIR (default /output).
  For local testing: python3 main.py <input.in> <output.out>
"""

import json
import math
import os
import statistics
import sys

# Tuned constants (see README for how they were chosen).
TARGET_VISITS = 100000
ELIGIBLE_MAX = 25000
GATE = 90000.0          # projected total a game must reach to be listed
GROWTH_CAP = 0.18       # max sustained daily log-growth rate
GROWTH_DECAY = 0.97     # growth fades by this factor each projected day
FAV_WEIGHT = 0.6        # favorites-share adjustment to the growth rate
YOUNG_CAP = 0.25        # max raw slope credited to a young launch
SHRINK_K = 6            # shrinkage of a young launch's slope: (n-1)/(n+K)
FADE_RATIO = 2.0        # last-5-days peak vs last day that marks a fading spike
FADE_SLOPE = -0.12      # last-5-days slope below which a spike counts as fading
WEEK_GATE = 0.07        # platform drift below which the week is a no-breakout week
MIN_GAMES_FOR_WEEK_GATE = 50
MAX_PICKS = 10
FORECAST_DAYS = 30


def _median(values):
    return statistics.median(values)


def _theil_sen(values):
    """Median pairwise slope of log daily visits; robust to one-day spikes."""
    logs = [math.log(v) if v > 1 else 0.0 for v in values]
    n = len(logs)
    if n < 2:
        return 0.0
    slopes = []
    for i in range(n):
        li = logs[i]
        for j in range(i + 1, n):
            slopes.append((logs[j] - li) / (j - i))
    return _median(slopes)


def _project(base, rate):
    """Sum of 30 projected daily visits starting at `base`, growing at `rate`.

    The growth rate itself decays a little each day, so a hot streak is not
    extrapolated forever.
    """
    total = 0.0
    day = base
    shrink = 1.0
    for _ in range(FORECAST_DAYS):
        total += day
        day *= math.exp(rate * shrink)
        shrink *= GROWTH_DECAY
    return total


def _quality(favorites, visits):
    """Staying-power multiplier for the growth rate, from favorites share."""
    share = favorites / visits if visits > 0 else 0.0
    q = 1.0 + FAV_WEIGHT * (share - 0.05) * 10.0
    if q < 0.5:
        return 0.5
    if q > 1.5:
        return 1.5
    return q


def _score_game(game):
    """Projected total visits 30 days after the snapshot, or None if ineligible."""
    visits = game["visits"]
    if visits >= ELIGIBLE_MAX:
        return None
    daily = game["daily_visits"]
    nonzero = [v for v in daily if v > 0]
    n_nonzero = len(nonzero)
    q = _quality(game.get("favorites", 0), visits)
    if n_nonzero == 0:
        return float(visits)
    if n_nonzero == 1:
        # A single day of history: flat at that day's level.
        return float(visits + nonzero[0] * FORECAST_DAYS)
    if n_nonzero <= 5:
        # New launch: a short rising run is suggestive but weak evidence,
        # so shrink its slope hard and rank launches behind steady growers.
        raw = _theil_sen(nonzero)
        rate = max(0.0, min(YOUNG_CAP, raw)) * (n_nonzero - 1) / (n_nonzero + SHRINK_K) * q
        base = _median(nonzero[-3:])
        return float(visits + _project(base, rate))
    # Steady game: sustained growth is the smaller of the 7-day and 14-day
    # robust slopes, so a recent surge alone cannot fake a trend.
    slope7 = _theil_sen(daily[-7:])
    slope14 = _theil_sen(daily)
    rate = max(0.0, min(GROWTH_CAP, slope7 if slope7 < slope14 else slope14)) * q
    base = _median(daily[-7:])
    if len(daily) >= 5:
        # Fading spike: the last 5 days peaked far above the last day and
        # are falling, so the game is flat at its last day's level.
        last5 = daily[-5:]
        if max(last5) > FADE_RATIO * max(daily[-1], 1) and _theil_sen(last5) < FADE_SLOPE:
            rate = 0.0
            base = float(daily[-1])
    return float(visits + _project(base, rate))


def _platform_drift(games):
    """Change in the platform's total daily visits, last 7 days vs first 7."""
    if not games:
        return 0.0
    first = 0.0
    last = 0.0
    for game in games:
        daily = game["daily_visits"]
        if len(daily) >= 14:
            first += sum(daily[:7])
            last += sum(daily[-7:])
        elif daily:
            half = len(daily) // 2
            first += sum(daily[:half]) or 0.0
            last += sum(daily[half:]) or 0.0
    if first <= 0:
        return 0.0
    return last / first - 1.0


def rank_snapshot(snapshot):
    """Return the ranked list of game ids for one snapshot dict."""
    games = snapshot.get("games", [])
    steady = []
    young = []
    for game in games:
        if game["visits"] >= ELIGIBLE_MAX:
            continue
        projected = _score_game(game)
        if projected is None:
            continue
        entry = (game["id"], projected)
        if len([v for v in game["daily_visits"] if v > 0]) <= 5:
            young.append(entry)
        else:
            steady.append(entry)
    steady.sort(key=lambda e: (-e[1], e[0]))
    young.sort(key=lambda e: (-e[1], e[0]))
    if len(games) >= MIN_GAMES_FOR_WEEK_GATE and _platform_drift(games) < WEEK_GATE:
        return []
    ranked = steady + young
    return [gid for gid, projected in ranked if projected >= GATE][:MAX_PICKS]


def _process_file(in_path, out_path):
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    picks = rank_snapshot(snapshot)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"ranked": picks}))
    os.chmod(out_path, 0o644)


def main(argv):
    if len(argv) >= 3:
        _process_file(argv[1], argv[2])
        return 0
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(os.listdir(in_dir)):
        if name.endswith(".in"):
            _process_file(
                os.path.join(in_dir, name),
                os.path.join(out_dir, name[:-3] + ".out"),
            )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
