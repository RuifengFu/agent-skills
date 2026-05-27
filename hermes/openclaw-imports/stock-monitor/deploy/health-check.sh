#!/bin/bash
# Stock Monitor Health Check Script
# Usage: ./health-check.sh

set -e

BASE_URL="${STOCK_MONITOR_URL:-http://localhost:5000}"
TIMEOUT=10

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

check_endpoint() {
    local endpoint=$1
    local description=$2
    
    echo -n "Checking $description... "
    
    if curl -s -m $TIMEOUT "$BASE_URL$endpoint" > /dev/null 2>&1; then
        echo -e "${GREEN}OK${NC}"
        return 0
    else
        echo -e "${RED}FAILED${NC}"
        return 1
    fi
}

echo "========================================="
echo "    Stock Monitor Health Check"
echo "    URL: $BASE_URL"
echo "========================================="
echo ""

# Check if service is running
if ! pgrep -f "gunicorn.*stock-monitor" > /dev/null 2>&1; then
    echo -e "${RED}WARNING: Stock Monitor process not found${NC}"
    echo ""
fi

# Run checks
check_endpoint "/" "Web UI"
check_endpoint "/api/stocks" "Stock List API"
check_endpoint "/api/stock/000001" "Stock Detail API"
check_endpoint "/api/analyze/000001" "Stock Analysis API"
check_endpoint "/api/screen?scan_limit=10" "Stock Screen API"

echo ""
echo "========================================="
echo "Health check completed"