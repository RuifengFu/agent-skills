#!/usr/bin/env python3
"""Analyze a single AgenTank replay JSON for failure patterns."""

import json
import sys
from collections import defaultdict


def load(path):
    with open(path) as f:
        data = json.load(f)
    rd = data["replayData"]["replay"]
    meta = rd["meta"]
    records = rd["records"]
    match = data["match"]
    participants = data["participants"]

    # Map numeric tank IDs to replay player indices
    # participants: {"challenger": {"tank": {"id": 1880, ...}}, "defender": ...}
    # meta.players: [{"tank": {"id": "e902bd25", ...}}, ...]
    # Player 0 in meta = challenger, Player 1 = defender
    players = meta.get("players", [])
    our_id = None
    enemy_id = None

    if len(players) >= 2:
        # Player 0 in meta = challenger, Player 1 = defender
        our_id = str(players[0].get("tank", {}).get("id", ""))
        enemy_id = str(players[1].get("tank", {}).get("id", ""))

    map_grid = rd.get("map", {}).get("map", [])

    return meta, records, match, our_id, enemy_id, map_grid, participants


def directions():
    return {"up": [0, -1], "down": [0, 1], "left": [-1, 0], "right": [1, 0]}


def add_pos(a, b):
    return [a[0] + b[0], a[1] + b[1]]


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_open(p, m):
    if p[0] < 0 or p[1] < 0:
        return False
    try:
        return m[p[0]][p[1]] not in ("x", "m", None)
    except (IndexError, TypeError):
        return False


def analyze(meta, records, our_id, enemy_id, map_grid, participants):
    patterns = defaultdict(int)
    details = defaultdict(list)

    our_pos = None
    enemy_pos = None
    our_dir = None
    enemy_dir = None
    star_pos = None
    star_collected_by = None
    star_collected_frame = None

    our_positions_history = []  # list of (frame, pos)
    enemy_positions_history = []
    our_shots = 0
    enemy_shots = 0
    our_skill_used = False
    enemy_skill_used = False
    our_stars = 0
    enemy_stars = 0
    stuck_frames = 0
    consecutive_stuck = 0
    bullet_threats = []  # (frame, bullet_pos, bullet_dir)

    # Track state
    for fi, frame in enumerate(records):
        events = frame if isinstance(frame, list) else []
        frame_positions = {}

        for ev in events:
            oid = str(ev.get("objectId", ""))
            action = ev.get("action", "")
            etype = ev.get("type", "")
            pos = ev.get("position", None)
            direction = ev.get("direction", "")

            # Track tank positions
            if etype == "tank" and action == "go":
                if oid == our_id:
                    our_pos = pos
                    our_positions_history.append((fi, pos[:]))
                elif oid == enemy_id:
                    enemy_pos = pos
                    enemy_positions_history.append((fi, pos[:]))
            elif etype == "tank" and action == "turn":
                if oid == our_id:
                    our_dir = direction
                elif oid == enemy_id:
                    enemy_dir = direction

            # Track star
            if etype == "star" and action == "created":
                star_pos = pos
            elif action == "collected":
                star_collected_by = ev.get("by", -1)
                star_collected_frame = fi

            # Track bullets (use tank.id, not sourceObjectId)
            if etype == "bullet" and action == "created":
                src = str(ev.get("tank", {}).get("id", ""))
                if src == our_id:
                    our_shots += 1
                elif src == enemy_id:
                    enemy_shots += 1
                    bullet_threats.append((fi, pos, direction))

            # Track skills (use tank.id)
            if etype == "skill" and action == "cast":
                src = str(ev.get("tank", {}).get("id", ev.get("sourceObjectId", "")))
                if src == our_id:
                    our_skill_used = True
                elif src == enemy_id:
                    enemy_skill_used = True

            # Track crash
            if etype == "tank" and action == "crashed":
                by = ev.get("by", -1)
                if oid == our_id:
                    patterns["collision"] += 1
                    details["collision"].append(f"F{fi}: we crashed into enemy (by={by})")
                elif oid == enemy_id:
                    patterns["enemy_collision"] += 1

            # Track shield
            if action == "applied" and ev.get("skillType") == "shield":
                src = str(ev.get("sourceObjectId", ""))
                if src == enemy_id:
                    patterns["enemy_shielded"] += 1

        # Check stuck: no position change for 3+ frames
        if our_pos and our_positions_history:
            if fi > 0 and len(our_positions_history) >= 2:
                last_move_frame = our_positions_history[-2][0]
                if fi - last_move_frame >= 3:
                    consecutive_stuck += 1
                    if consecutive_stuck >= 2:
                        stuck_frames += 1
                else:
                    consecutive_stuck = 0

    # --- POST-ANALYSIS ---

    # 1. Oscillation detection — tank moves between same 2-3 tiles repeatedly
    pos_counts = defaultdict(int)
    pos_sequence = []
    for _, pos in our_positions_history:
        pos_counts[tuple(pos)] += 1
        pos_sequence.append(tuple(pos))
    repeated_positions = sum(1 for c in pos_counts.values() if c >= 3)
    
    # Also detect back-and-forth: A→B→A→B pattern
    back_forth = 0
    if len(pos_sequence) >= 4:
        for i in range(len(pos_sequence) - 3):
            a, b, c, d = pos_sequence[i:i+4]
            if a == c and b == d and a != b:
                back_forth += 1
    
    if repeated_positions >= 2 or back_forth >= 2:
        patterns["oscillation"] += 1
        details["oscillation"].append(
            f"{repeated_positions} tiles visited >=3 times, {back_forth} back-forth cycles"
        )
    if back_forth >= 20:
        patterns["extreme_oscillation"] += 1
        details["extreme_oscillation"].append(
            f"CRITICAL: {back_forth} back-forth cycles on only {len(set(pos_sequence))} tiles — tank is stuck looping"
        )

    # 2. Star race analysis
    if star_collected_by is not None:
        if star_collected_by == 0:  # Player 0
            if our_id == str(meta.get("players", [{}])[0].get("tank", {}).get("id", "")):
                pass  # We collected it
            else:
                patterns["star_race_lost"] += 1
                our_distances = []
                for f, pos in our_positions_history:
                    if f <= star_collected_frame:
                        our_distances.append((f, manhattan(pos, star_pos) if star_pos else 99))
                if our_distances:
                    min_dist = min(d[1] for d in our_distances)
                    details["star_race_lost"].append(
                        f"Star collected F{star_collected_frame}, "
                        f"closest we got: {min_dist} tiles"
                    )

    # 3. Star ignored (star existed, we moved away while closer)
    if star_pos and our_positions_history:
        our_init_pos = our_positions_history[0][1] if our_positions_history else None
        if our_init_pos:
            init_dist = manhattan(our_init_pos, star_pos)
            final_dist = manhattan(our_positions_history[-1][1], star_pos)
            if final_dist > init_dist + 3:
                patterns["star_ignored"] += 1
                details["star_ignored"].append(
                    f"Moved away from star: {init_dist}→{final_dist} tiles"
                )

    # 4. Shot missed opportunity
    if our_shots == 0 and enemy_shots > 0:
        patterns["shot_missed"] += 1
        details["shot_missed"].append(f"We fired 0 times, enemy fired {enemy_shots} times")

    # 5. Skill unused
    if not our_skill_used:
        patterns["skill_never_used"] += 1
        details["skill_never_used"].append("Skill was never activated")

    # 6. Stuck detection
    if stuck_frames >= 3:
        patterns["stuck"] += 1
        details["stuck"].append(f"Stuck for {stuck_frames} frames")

    # 6b. Turn-only detection (turning without moving)
    turn_only_streak = 0
    max_turn_only = 0
    for fi in range(len(records)):
        frame = records[fi] if isinstance(records, list) else []
        has_move = False
        has_turn = False
        for ev in frame:
            oid = str(ev.get("objectId", ""))
            if oid == our_id:
                if ev.get("action") == "go":
                    has_move = True
                elif ev.get("action") == "turn":
                    has_turn = True
        if has_turn and not has_move:
            turn_only_streak += 1
            max_turn_only = max(max_turn_only, turn_only_streak)
        else:
            turn_only_streak = 0
    if max_turn_only >= 5:
        patterns["turn_only"] += 1
        details["turn_only"].append(f"Turn-only streak of {max_turn_only} frames — stuck facing around")

    # 7. Moved into bullet path
    if bullet_threats and our_positions_history:
        dirs = directions()
        for bfi, bpos, bdir in bullet_threats:
            if not bdir or not bpos:
                continue
            delta = dirs.get(bdir)
            if not delta:
                continue
            # Check if we moved into bullet's path within 3 frames
            for mfi, mpos in our_positions_history:
                if mfi > bfi and mfi <= bfi + 4:
                    if abs(mpos[0] - bpos[0]) <= 1 and abs(mpos[1] - bpos[1]) <= 1:
                        patterns["moved_into_bullet"] += 1
                        details["moved_into_bullet"].append(
                            f"F{bfi}: bullet created. F{mfi}: we moved near bullet path"
                        )
                        break

    # 8. Match result — compare numeric IDs with participants
    winner_id = str(match.get("winnerTankId", ""))
    result_reason = match.get("resultReason", "?")
    
    # Determine if WE won by comparing to challenger/defender numeric IDs
    chal_id = str(participants.get("challenger", {}).get("tankId", ""))
    def_id = str(participants.get("defender", {}).get("tankId", ""))
    
    # We are player 0 = challenger
    meta_players = meta.get("players", [])
    we_won = False
    if len(meta_players) >= 2:
        we_are_challenger = our_id == str(meta_players[0].get("tank", {}).get("id", ""))
        if we_are_challenger:
            we_won = winner_id == chal_id
        else:
            we_won = winner_id == def_id

    if we_won:
        patterns["match_won"] += 1
    else:
        patterns["match_lost"] += 1

    return {
        "match_id": match.get("urlId", "?"),
        "result": result_reason,
        "winner": "us" if winner_id == our_id else "enemy",
        "frames": len(records),
        "patterns": dict(patterns),
        "details": dict(details),
        "stats": {
            "our_shots": our_shots,
            "enemy_shots": enemy_shots,
            "our_skill_used": our_skill_used,
            "enemy_skill_used": enemy_skill_used,
            "stuck_frames": stuck_frames,
            "positions_visited": len(set(tuple(p) for _, p in our_positions_history)),
        },
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: analyze.py <replay.json>")
        sys.exit(1)

    path = sys.argv[1]
    meta, records, match, our_id, enemy_id, map_grid, participants = load(path)
    result = analyze(meta, records, our_id, enemy_id, map_grid, participants)
    print(json.dumps(result, indent=2))
