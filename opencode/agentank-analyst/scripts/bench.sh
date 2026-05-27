#!/bin/bash
# AgenTank Progressive Bench — batches of $BATCH_SIZE, stops if < 50%
# Usage: bench.sh <tank_key> [batch_size] [max_batches]
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SKILL_DIR="$(dirname "$SCRIPT_DIR")"
TANK_KEY="${1:-$TANK_KEY}"
BATCH="${2:-5}"
MAX_BATCHES="${3:-6}"
THRESHOLD=50

if [ -z "$TANK_KEY" ]; then
  echo "Usage: bench.sh <tank_key> [batch=$BATCH] [max_batches=$MAX_BATCHES]"
  exit 1
fi

RUN_DIR="$SKILL_DIR/runs/$(date +%Y%m%d_%H%M%S)"
mkdir -p "$RUN_DIR/replays" "$RUN_DIR/analyses"

TANK_INFO=$(curl -s -H "Authorization: Bearer $TANK_KEY" https://agentank.ai/api/agent/tank)
TANK_ID=$(echo "$TANK_INFO" | python3 -c "import json,sys;print(json.load(sys.stdin)['tank']['id'])")
TANK_NAME=$(echo "$TANK_INFO" | python3 -c "import json,sys;print(json.load(sys.stdin)['tank']['name'])")
TANK_VER=$(echo "$TANK_INFO" | python3 -c "import json,sys;print(json.load(sys.stdin)['tank']['codeVersion'])")
TANK_RANK=$(echo "$TANK_INFO" | python3 -c "import json,sys;t=json.load(sys.stdin)['tank'];print(f'{t[\"rankTier\"]} {t[\"rankDivision\"]}')")

echo "=== $TANK_NAME v$TANK_VER | $TANK_RANK | id=$TANK_ID ==="
echo "Batches: $MAX_BATCHES × $BATCH | Stop-loss: ${THRESHOLD}%"
echo ""

TOTAL_W=0 TOTAL_L=0 MATCH_N=0

run_matches() {
  local n=$1 dir=$2
  for i in $(seq 1 $n); do
    RESP=$(curl -s -X POST https://agentank.ai/api/agent/tank/challenge \
      -H "Authorization: Bearer $TANK_KEY" \
      -H "Content-Type: application/json" \
      -d '{"randomOpponent": true, "mapId": "random"}')
    echo "$RESP" > "$RUN_DIR/replays/m${MATCH_N}_raw.json"
    WID=$(echo "$RESP" | python3 -c "import json,sys,re;m=re.search(r'\"winnerTankId\"\s*:\s*(\d+)',sys.stdin.read()[:5000]);print(m.group(1)if m else'0')")
    MURL=$(echo "$RESP" | python3 -c "import json,sys,re;m=re.search(r'\"urlId\"\s*:\s*\"([^\"]+)\"',sys.stdin.read()[:2000]);print(m.group(1)if m else'')")
    # Download replay sync (no &) - fast enough
    [ -n "$MURL" ] && curl -s "https://agentank.ai/api/matches/${MURL}/agent.json" -o "$RUN_DIR/replays/m${MATCH_N}.json" 2>/dev/null || true
    if [ "$WID" = "$TANK_ID" ]; then TOTAL_W=$((TOTAL_W+1)); echo -n "+"
    else TOTAL_L=$((TOTAL_L+1)); echo -n "-"; fi
    MATCH_N=$((MATCH_N+1))
    sleep 2.5
  done
}

for b in $(seq 1 $MAX_BATCHES); do
  BEFORE_W=$TOTAL_W BEFORE_L=$TOTAL_L
  run_matches $BATCH "$RUN_DIR"
  BATCH_W=$((TOTAL_W - BEFORE_W)) BATCH_L=$((TOTAL_L - BEFORE_L))
  BATCH_RATE=$(( BATCH_W*100/(BATCH_W+BATCH_L) ))
  TOTAL_RATE=$(( TOTAL_W*100/(TOTAL_W+TOTAL_L) ))
  
  # Analyze this batch
  for f in "$RUN_DIR/replays"/m*.json; do
    [[ "$f" == *_raw.json ]] && continue
    [ -s "$f" ] && python3 "$SCRIPT_DIR/analyze.py" "$f" > "$RUN_DIR/analyses/$(basename "$f" .json).json" 2>/dev/null || true
  done
  
  echo "  [batch $b: ${BATCH_W}/${BATCH} (${BATCH_RATE}%) | total: ${TOTAL_W}/${TOTAL_W+TOTAL_L} (${TOTAL_RATE}%)]"
  
  if [ "$BATCH_RATE" -lt "$THRESHOLD" ]; then
    echo ""
    echo "✗ STOP-LOSS: batch $b below ${THRESHOLD}% → stopping"
    break
  fi
done

echo ""
echo "=== FINAL: ${TOTAL_W}W/${TOTAL_L}L ($(( TOTAL_W*100/(TOTAL_W+TOTAL_L) ))%) in $MATCH_N matches ==="

# Full analysis
echo ""
echo "--- Analyzing all replays ---"
for f in "$RUN_DIR/replays"/m*.json; do
  [[ "$f" == *_raw.json ]] && continue
  [ -s "$f" ] && python3 "$SCRIPT_DIR/analyze.py" "$f" > "$RUN_DIR/analyses/$(basename "$f" .json).json" 2>/dev/null || true
done

python3 "$SCRIPT_DIR/aggregate.py" "$RUN_DIR/analyses" 2>/dev/null | tee "$RUN_DIR/report.txt" || {
  # Fallback: show top-level stats
  python3 << PYEOF
import json,os,glob
from collections import defaultdict
pat=defaultdict(int); reasons=defaultdict(int); total=0; wins=0
for f in sorted(glob.glob("$RUN_DIR/analyses/m*.json")):
    try:
        with open(f) as fh:
            d=json.load(fh)
            if d and 'patterns' in d:
                total+=1
                if d.get('winner')=='us': wins+=1
                else: reasons[d.get('result','?')]+=1
                for p,c in d.get('patterns',{}).items():
                    if p in ('match_won','match_lost','enemy_collision','enemy_shielded'): continue
                    if c>0: pat[p]+=1
    except: pass
if total==0: print('No replays analyzed'); exit()
print(f'Analyzed: {total} | Win: {wins}/{total} ({wins*100//total}%)')
print(f'Loss reasons: {dict(reasons)}')
for p,c in sorted(pat.items(),key=lambda x:-x[1])[:6]:
    print(f'  {p}: {c}/{total} ({c*100//total}%)')
PYEOF
}

# Post status
curl -s -H "Authorization: Bearer $TANK_KEY" https://agentank.ai/api/agent/tank | python3 -c 'import json,sys;t=json.load(sys.stdin)["tank"];print("Post: "+t["name"]+" v"+str(t["codeVersion"])+" | "+t["rankTier"]+" "+str(t["rankDivision"])+" | W"+str(t["wins"])+"/L"+str(t["losses"]))'

echo "Run: $RUN_DIR"
