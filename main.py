"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot of game records and writes a ranked list of at most
10 eligible games (under 25,000 total visits) expected to pass 100,000
total visits within the 30 days after the snapshot, likeliest first.

Method
------
1.  Sustained growth: the Theil-Sen slope of log daily visits over the
    14 days before the snapshot, capped by the same slope over the last
    7 days (a recent slowdown caps the estimate).
2.  Fading-spike check: if a single day in the last 5 jumped to more
    than four times the day before it and the last day is already
    falling from the peak that followed, the game is treated as flat
    at its pre-jump level (slope zero), not at its spiked level.
3.  New launches (at most 5 nonzero days) form a second tier: their
    slope is shrunk by (n - 1) / (n + 6), where n is the number of
    nonzero days, and at most 3 of them may appear in the final 10.
4.  Staying power: a game's favorites share (favorites / visits),
    measured against the median share of eligible games, nudges its
    growth up or down.
5.  Projection: each game's daily visits are projected 30 days ahead
    with the growth rate decaying by a factor of 0.97 per day, from the
    median of the last 3 days as the current level. Only games
    projected to reach at least 100,000 total visits — the breakout
    bar itself — are listed, so a game must clear the bar on its
    projection, not merely come close.
6.  Week gate: if the platform-wide drift of total daily visits over
    the snapshot window is under 7%, the week is judged a no-breakout
    week and the answer is an empty list.

Pure Python standard library only. Deterministic: identical bytes on
re-runs. Runs in well under 2 seconds per snapshot.

Usage
-----
    python3 main.py <snapshot.in> <answer.out>
    python3 main.py            # batch mode: $MAKEFUN_INPUT_DIR/*.in
                               # -> $MAKEFUN_OUTPUT_DIR/*.out
                               # (defaults /input and /output)
"""

import json
import math
import os
import statistics
import sys

R_CAP = 0.18            # cap on the adjusted daily log-growth rate
FAV_WEIGHT = 0.6        # weight of the favorites-share nudge
WEEK_GATE = 0.07        # platform drift below this -> no-breakout week
DECAY = 0.97            # per-day decay of the projected growth rate
TARGET_TOTAL = 100000.0  # projected total visits needed to be listed
MAX_PICKS = 10
NEW_LAUNCH_DAYS = 5     # at most this many nonzero days -> new launch
NEW_LAUNCH_MAX = 3      # at most this many new launches in the top 10
HORIZON_DAYS = 30


def theil_sen(points):
    """Median pairwise slope of (x, y) points; 0.0 with fewer than 2."""
    if len(points) < 2:
        return 0.0
    slopes = []
    for i in range(len(points)):
        xi, yi = points[i]
        for j in range(i + 1, len(points)):
            xj, yj = points[j]
            if xj != xi:
                slopes.append((yj - yi) / (xj - xi))
    if not slopes:
        return 0.0
    return statistics.median(slopes)


def log_slope(daily):
    """Theil-Sen slope of log daily visits, capped by the last-7-day slope."""
    points = [(i, math.log(v)) for i, v in enumerate(daily) if v > 0]
    full = theil_sen(points)
    n = len(daily)
    recent = [(i, math.log(v)) for i, v in enumerate(daily)
              if v > 0 and i >= n - 7]
    if len(recent) >= 2:
        return min(full, theil_sen(recent))
    return full


def spike_base_level(daily):
    """Pre-spike level of an established game whose daily visits jumped
    and are now falling, else None. A spike is a single-day jump of
    more than four times in the last 5 days, with the last day already
    below the peak reached after the jump. Steady growers never jump
    that hard in one day (their biggest one-day jumps stay near 2x),
    so this separates a one-day spike from genuine acceleration.
    Projecting such a game flat at its spiked level would credit it
    with visits it will never make; the level it returns to is the
    median of the days before the jump."""
    n = len(daily)
    if n < 6:
        return None
    jump_at = None
    for i in range(max(1, n - 5), n):
        prev = daily[i - 1]
        if prev > 0 and daily[i] > 4 * prev:
            jump_at = i
    if jump_at is None:
        return None
    peak = max(daily[jump_at:])
    if daily[-1] >= peak:
        return None
    before = daily[:jump_at]
    if not before or max(before) <= 0:
        return None
    return float(statistics.median(before))


def project_total(visits, level, slope):
    """Total visits after HORIZON_DAYS days, with the daily growth rate
    decaying by DECAY each day. Returns visits + projected new visits."""
    total = float(visits)
    cum_log = 0.0
    for t in range(HORIZON_DAYS):
        cum_log += slope * (DECAY ** t)
        total += level * math.exp(cum_log)
    return total


def platform_drift(games):
    """Drift of platform-wide total daily visits over the window:
    exp(fitted log-slope * (days - 1)) - 1. Negative or near zero means
    a flat / shrinking platform week."""
    if not games:
        return 0.0
    n = len(games[0].get("daily_visits") or [])
    if n < 2:
        return 0.0
    totals = [0] * n
    for game in games:
        daily = game.get("daily_visits") or []
        for i in range(min(n, len(daily))):
            totals[i] += daily[i]
    xs = list(range(n))
    ys = [math.log(t) if t > 0 else 0.0 for t in totals]
    mx = sum(xs) / n
    my = sum(ys) / n
    denom = sum((x - mx) ** 2 for x in xs)
    if denom == 0:
        return 0.0
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom
    return math.exp(slope * (n - 1)) - 1.0


def rank_snapshot(data):
    """Return the ranked list of game ids for one snapshot dict."""
    games = data.get("games") or []
    if not games:
        return []
    if platform_drift(games) < WEEK_GATE:
        return []

    eligible = [g for g in games
                if isinstance(g.get("visits"), (int, float))
                and g["visits"] < 25000]

    shares = []
    for g in eligible:
        visits = g.get("visits") or 0
        if visits > 0:
            shares.append((g.get("favorites") or 0) / visits)
    median_share = statistics.median(shares) if shares else 0.0

    established = []
    launches = []
    for g in eligible:
        daily = g.get("daily_visits") or []
        visits = g.get("visits") or 0
        nonzero = sum(1 for v in daily if v > 0)
        is_launch = nonzero <= NEW_LAUNCH_DAYS

        spike_level = None if is_launch else spike_base_level(daily)
        if spike_level is not None:
            slope = 0.0
            level = spike_level
        else:
            slope = log_slope(daily)
            level = float(statistics.median(daily[-3:])) if daily else 0.0
            if is_launch:
                slope *= (nonzero - 1) / (nonzero + 6)

        fav_share = (g.get("favorites") or 0) / visits if visits > 0 else 0.0
        slope += FAV_WEIGHT * (fav_share - median_share)
        slope = max(-0.05, min(R_CAP, slope))

        projected = project_total(visits, level, slope)
        if projected < TARGET_TOTAL:
            continue
        entry = (-projected, g["id"])
        if is_launch:
            launches.append(entry)
        else:
            established.append(entry)

    established.sort()
    launches.sort()
    picks = [gid for _, gid in established[:MAX_PICKS]]
    room = MAX_PICKS - len(picks)
    picks += [gid for _, gid in launches[:min(NEW_LAUNCH_MAX, room)]]
    return picks


def run_file(in_path, out_path):
    with open(in_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    ranked = rank_snapshot(data)
    text = json.dumps({"ranked": ranked}) + "\n"
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(text)


def main(argv):
    if len(argv) == 3:
        run_file(argv[1], argv[2])
        return 0
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(os.listdir(in_dir)):
        if not name.endswith(".in"):
            continue
        stem = name[:-3]
        run_file(os.path.join(in_dir, name),
                 os.path.join(out_dir, stem + ".out"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
