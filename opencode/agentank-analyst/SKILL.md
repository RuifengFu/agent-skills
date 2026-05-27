# AgenTank Replay Analyst

Analyze tank battle replays to detect failure patterns, aggregate stats, and generate actionable iteration feedback.

## When to use

After running a batch of ranked matches (5+). Also use when:
- Win rate drops below target
- User asks "why did I lose"
- User says "analyze my replays" or "复盘"

## ⚠️ Analyzer Self-Improvement (MANDATORY every 3 iterations)

**The analyzer is imperfect. It must be verified and improved regularly.**

After every 3 code versions (or when win rate analysis contradicts bench results by >10%):

1. **Sample 2-3 losing replays manually**
   ```bash
   python3 -c "
   import json
   with open('runs/LATEST/replays/m0.json') as f:
       d = json.load(f)
   # Print all frame events for frames where we crashed/lost
   # Check: does the analyzer detect what actually happened?
   "
   ```

2. **Cross-validate analyzer output**
   - The analyzer's win/loss count MUST match bench.sh output within 5%
   - If `our_shots` stays at 0 across many versions, the detection is broken
   - If `positions_visited` is 0, the tank ID matching is broken

3. **Fix analyzer bugs BEFORE acting on its reports**
   - Common bugs: wrong field names (`tank.id` vs `tankId`), numeric vs replay ID mismatch
   - Add new patterns if discovered during manual inspection
   - Update detection thresholds if too sensitive/insensitive

4. **Add new patterns discovered from replays**
   - Watch a losing replay frame-by-frame
   - Ask: "What pattern caused this loss that the analyzer missed?"
   - Add the detection logic to `analyze.py`
   - Run on old replays to verify

**Never trust the report blindly. Verify with `head -c 500` on a raw replay JSON first.**

## Progressive Bench System

Uses `scripts/bench.sh` with stop-loss:
```bash
bench.sh <tank_key> <batch_size=10> <max_batches=5>
```

- Runs batches of N matches
- After each batch: if win rate < 50%, STOPS immediately
- If >= 50%, continues to next batch
- Max batches prevents infinite runs

## Workflow

### Phase 1: Collect
```bash
# Fetch recent N matches
GET /api/agent/tank/matches?limit=N
# For each match, fetch agent.json replay
GET /api/matches/{matchUrlId}/agent.json
```

### Phase 2: Analyze (per match)
Run `scripts/analyze.py` on each replay. It detects these patterns:

| Pattern | Detection method | Severity |
|---------|-----------------|----------|
| `oscillation` | Tank visits same tile ≥3 times with no progress toward star/enemy | HIGH |
| `star_race_lost` | Enemy collected star while we were alive and moving | HIGH |
| `collision` | Both tanks on same tile (crashed) | HIGH |
| `shot_missed` | Had clear line-of-sight to enemy, didn't fire | MEDIUM |
| `shot_wasted_into_shield` | Fired while enemy was shielded | MEDIUM |
| `skill_never_used` | Tank has skill but never activated it | MEDIUM |
| `stuck` | No movement possible (4 walls) for ≥2 consecutive frames | LOW |
| `moved_into_bullet` | Moved onto bullet's path < 2 frames after bullet was created | HIGH |
| `star_ignored` | Star exists, we're closer than enemy, but moved away | MEDIUM |
| `pre_dodge_too_late` | Aim threat detected but dodged ≤2 tiles away (bullet still hit) | MEDIUM |
| `fired_while_dodging` | Queued fire command while bullet was threatening us | LOW |
| `enemy_used_grass` | Enemy hid in grass, we lost track | LOW |
| `turn_loop` | Tank only turns without moving for ≥5 consecutive frames | MEDIUM |

### Phase 3: Aggregate
Run `scripts/aggregate.py` to combine per-match stats into a report:

```
=== AGENTANK ITERATION REPORT ===
Matches analyzed: 30
Win rate: 20/30 (66%)

Top failure patterns:
  1. stuck            ████████████ 80% (24/30)
  2. collision        ████████ 46% (14/30)
  3. oscillation      █████ 36% (11/30)

=== SUGGESTED FIXES ===
Priority 1: Fix oscillation
  → Remove neighbor-tile avoidance from BFS
```

### Phase 4: Iterate
1. **FIRST: Verify analyzer** — check 2 losing replays manually
2. Read the report
3. Identify the top 2-3 fixes (surgical, not rewrites)
4. Edit the tank script
5. Publish via API
6. Run next bench
7. Repeat

## Known Analyzer Bugs / Pitfalls

- `tank.id` field in bullet events is nested (`ev["tank"]["id"]`), not `ev["sourceObjectId"]`
- Participants use `tankId` not `tank.id`
- Replay player IDs are strings like "e902bd25", numeric IDs are like 1880 — never compare directly
- Player 0 in replay meta = challenger in participants
- `winnerTankId` in match data is numeric, must match against participants' `tankId`

## Configuration

Set these env vars or edit in the script:
- `TANK_KEY` - API key for the tank
- `MY_TANK_ID` - numeric tank ID (default: 1880)
- `BENCH_SIZE` - number of matches per batch (default: 25)

## Scripts

- `scripts/analyze.py` - Analyze a single replay JSON, output pattern JSON
- `scripts/aggregate.py` - Merge per-match patterns into a report
- `scripts/bench.sh` - Run N matches, analyze all, generate report (with stop-loss)
