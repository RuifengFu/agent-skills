#!/bin/bash
# Stock Monitor 生产环境部署脚本
# Usage: ./deploy.sh [install|start|stop|restart|status]

set -e

# Configuration
PROJECT_DIR="/Users/mini/.openclaw/workspace/skills/stock-monitor"
SCRIPTS_DIR="$PROJECT_DIR/scripts"
VENV_DIR="$SCRIPTS_DIR/.venv"
SERVICE_NAME="stock-monitor"
USER="mini"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log() {
    echo -e "${GREEN}[DEPLOY]${NC} $1"
}

warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if running on macOS or Linux
check_os() {
    if [[ "$OSTYPE" == "darwin"* ]]; then
        OS="macos"
    elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
        OS="linux"
    else
        error "Unsupported OS: $OSTYPE"
        exit 1
    fi
    log "Detected OS: $OS"
}

# Create virtual environment and install dependencies
install() {
    log "Installing dependencies..."
    
    cd "$SCRIPTS_DIR"
    
    # Create virtual environment if not exists
    if [ ! -d "$VENV_DIR" ]; then
        log "Creating virtual environment..."
        python3 -m venv "$VENV_DIR"
    fi
    
    # Activate and install requirements
    source "$VENV_DIR/bin/activate"
    pip install --upgrade pip
    pip install -r requirements.txt
    
    log "Dependencies installed successfully!"
    
    # Create cache directory
    mkdir -p "$PROJECT_DIR/.cache"
    
    # Setup systemd on Linux
    if [ "$OS" == "linux" ]; then
        setup_systemd
    fi
}

# Setup systemd service (Linux only)
setup_systemd() {
    log "Setting up systemd service..."
    
    if [ "$EUID" -ne 0 ]; then
        warn "Root privileges required for systemd setup"
        warn "Run: sudo ./deploy.sh install"
        return
    fi
    
    cp "$PROJECT_DIR/deploy/stock-monitor.service" /etc/systemd/system/
    systemctl daemon-reload
    systemctl enable stock-monitor
    
    log "Systemd service installed. Use 'sudo systemctl start stock-monitor' to start"
}

# Start the service
start() {
    log "Starting Stock Monitor..."
    
    cd "$SCRIPTS_DIR"
    source "$VENV_DIR/bin/activate"
    
    if [ "$OS" == "linux" ] && [ "$EUID" -eq 0 ]; then
        systemctl start stock-monitor
        log "Service started via systemd"
    else
        # Start with Gunicorn directly
        if pgrep -f "gunicorn.*wsgi:app" > /dev/null; then
            warn "Stock Monitor is already running"
            return
        fi
        
        # Use dynamic port selection to avoid conflicts
        export STOCK_MONITOR_BIND="0.0.0.0:5001"
        
        nohup gunicorn -c gunicorn.conf.py wsgi:app > /tmp/stock-monitor.log 2>&1 &
        sleep 2
        
        if pgrep -f "gunicorn.*wsgi:app" > /dev/null; then
            log "Stock Monitor started successfully!"
            log "Access at: http://localhost:5001"
        else
            error "Failed to start Stock Monitor"
            exit 1
        fi
    fi
}

# Stop the service
stop() {
    log "Stopping Stock Monitor..."
    
    if [ "$OS" == "linux" ] && [ "$EUID" -eq 0 ]; then
        systemctl stop stock-monitor
    else
        pkill -f "gunicorn.*wsgi:app" || true
        rm -f /tmp/stock-monitor.pid
    fi
    
    log "Stock Monitor stopped"
}

# Restart the service
restart() {
    stop
    sleep 2
    start
}

# Check service status
status() {
    if pgrep -f "gunicorn.*wsgi:app" > /dev/null; then
        log "Stock Monitor is RUNNING"
        pgrep -f "gunicorn.*wsgi:app" | head -5
    else
        warn "Stock Monitor is NOT RUNNING"
    fi
    
    # Test API endpoint
    if curl -s http://localhost:5001/api/stocks > /dev/null 2>&1; then
        log "API endpoint is RESPONSIVE"
    else
        warn "API endpoint is NOT RESPONSIVE"
    fi
}

# Main command handler
case "${1:-help}" in
    install)
        check_os
        install
        ;;
    start)
        check_os
        start
        ;;
    stop)
        check_os
        stop
        ;;
    restart)
        check_os
        restart
        ;;
    status)
        check_os
        status
        ;;
    *)
        echo "Stock Monitor Deployment Script"
        echo ""
        echo "Usage: $0 {install|start|stop|restart|status}"
        echo ""
        echo "Commands:"
        echo "  install  - Install dependencies and setup service"
        echo "  start    - Start the Stock Monitor service"
        echo "  stop     - Stop the Stock Monitor service"
        echo "  restart  - Restart the Stock Monitor service"
        echo "  status   - Check service status"
        echo ""
        echo "Examples:"
        echo "  $0 install     # Install and setup"
        echo "  $0 start       # Start service"
        echo "  sudo $0 install  # Linux: Install with systemd"
        ;;
esac