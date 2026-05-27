#!/bin/bash
cd /Users/mini/.openclaw/workspace/skills/stock-monitor/scripts
PYTHON=/Users/mini/.openclaw/workspace/skills/stock-monitor/.venv/bin/python

# Step 1: 同步所有股票历史数据（90天）
echo "=== 步骤 1/3: 同步历史数据 ==="
$PYTHON sync_data.py history --top 6000 --days 90 2>&1 | tee /tmp/sync_history_full.log

# Step 2: 预计算所有指标
echo ""
echo "=== 步骤 2/3: 预计算技术指标 ==="
$PYTHON -c "
from indicator_cache import batch_update_all_indicators
count = batch_update_all_indicators(max_stocks=6000)
print(f'预计算完成: {count} 只股票')
" 2>&1 | tee /tmp/sync_indicators_full.log

# Step 3: 统计
echo ""
echo "=== 步骤 3/3: 统计 ==="
$PYTHON -c "
import sqlite3
conn = sqlite3.connect('../.data/stock_monitor.db')
cursor = conn.cursor()

cursor.execute('SELECT COUNT(DISTINCT code) FROM stock_history')
history_count = cursor.fetchone()[0]

cursor.execute('SELECT COUNT(*) FROM stock_indicators')
indicator_count = cursor.fetchone()[0]

cursor.execute('SELECT MAX(updated_at) FROM stock_indicators')
last_update = cursor.fetchone()[0]

print(f'历史数据: {history_count} 只股票')
print(f'指标数据: {indicator_count} 只股票')
print(f'最后更新: {last_update}')
conn.close()
"

echo ""
echo "=== 全量同步完成 ==="
