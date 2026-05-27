#!/usr/bin/env python3
"""Aggregate per-match analysis JSONs into an iteration report."""

import json
import sys
import os
from collections import defaultdict


def bar(pct, width=20):
    filled = int(pct / 100 * width)
    return "█" * filled + "░" * (width - filled)


def aggregate(analyses):
    total = len(analyses)
    if total == 0:
        print("No analyses to aggregate.")
        return

    wins = sum(1 for a in analyses if a.get("winner") == "us")
    losses = total - wins

    # Aggregate patterns
    pattern_counts = defaultdict(int)
    pattern_details = defaultdict(list)
    result_reasons = defaultdict(int)
    win_reasons = defaultdict(int)
    loss_reasons = defaultdict(int)

    all_stats = defaultdict(list)

    for a in analyses:
        for pat, count in a.get("patterns", {}).items():
            if pat in ("match_won", "match_lost", "enemy_collision", "enemy_shielded"):
                continue
            if count > 0:
                pattern_counts[pat] += 1
                if pat in a.get("details", {}):
                    pattern_details[pat].extend(a["details"][pat])

        reason = a.get("result", "?")
        result_reasons[reason] += 1
        if a.get("winner") == "us":
            win_reasons[reason] += 1
        else:
            loss_reasons[reason] += 1

        for k, v in a.get("stats", {}).items():
            all_stats[k].append(v)

    # Sort by frequency
    sorted_patterns = sorted(pattern_counts.items(), key=lambda x: -x[1])

    # Print report
    print()
    print("=" * 60)
    print("   AGENTANK ITERATION REPORT")
    print("=" * 60)
    print(f"   Matches: {total}    Win rate: {wins}/{total} ({wins*100//total}%)")
    print()
    print("   Win reason breakdown:")
    for r, c in sorted(win_reasons.items(), key=lambda x: -x[1]):
        print(f"     {r}: {c}")
    print()
    print("   Loss reason breakdown:")
    for r, c in sorted(loss_reasons.items(), key=lambda x: -x[1]):
        print(f"     {r}: {c}")
    print()
    print("-" * 60)
    print("   FAILURE PATTERNS (sorted by frequency)")
    print("-" * 60)

    for pat, count in sorted_patterns:
        pct = count * 100 // total
        print(f"   {pat:<28} {bar(pct, 16)} {pct}% ({count}/{total})")
        # Show 1-2 example details
        if pat in pattern_details:
            for d in pattern_details[pat][:2]:
                print(f"     └ {d[:100]}")

    print()
    print("-" * 60)
    print("   AGGREGATE STATS")
    print("-" * 60)
    for k, vals in sorted(all_stats.items()):
        if vals:
            avg = sum(vals) / len(vals)
            print(f"   {k:<28} min={min(vals):<5} avg={avg:<6.1f} max={max(vals)}")

    print()
    print("=" * 60)
    print("   SUGGESTED FIXES (top 3)")
    print("=" * 60)

    fixes = {
        "oscillation": "Tank loops between same tiles → BFS danger zone too aggressive, greedy-first movement",
        "star_race_lost": "Enemy reached star before us → need faster pathfinding or use ambush when enemy is closer",
        "collision": "Crashed into enemy → check enemy position AND predicted next position before moving",
        "shot_missed": "Didn't fire when lined up → attack priority too low, or shield check blocking shots",
        "moved_into_bullet": "Moved into bullet path → dodge direction selection needs improvement",
        "star_ignored": "Moved away from reachable star → star priority too low or overridden by positioning",
        "skill_never_used": "Never used skill → skill activation logic not being triggered",
        "stuck": "Tank couldn't move → environment awareness, need better fallback when trapped",
    }

    priority = 1
    for pat, count in sorted_patterns[:3]:
        suggestion = fixes.get(pat, "Unknown - investigate manually")
        print(f"   {priority}. {pat} ({count}/{total} matches)")
        print(f"      → {suggestion}")
        print()
        priority += 1

    # Output as JSON for programmatic use
    return {
        "matches": total,
        "wins": wins,
        "losses": losses,
        "win_rate": wins * 100 // total if total else 0,
        "top_patterns": sorted_patterns[:5],
        "win_reasons": dict(win_reasons),
        "loss_reasons": dict(loss_reasons),
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        # Read from stdin (one JSON per line)
        analyses = []
        for line in sys.stdin:
            line = line.strip()
            if line:
                try:
                    analyses.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    else:
        # Read from directory of JSON files
        dir_path = sys.argv[1]
        analyses = []
        for fname in sorted(os.listdir(dir_path)):
            if fname.endswith(".json") and "_raw" not in fname:
                try:
                    with open(os.path.join(dir_path, fname)) as f:
                        d = json.load(f)
                        if d and isinstance(d, dict) and 'patterns' in d:
                            analyses.append(d)
                except (json.JSONDecodeError, ValueError):
                    pass

    aggregate(analyses)
