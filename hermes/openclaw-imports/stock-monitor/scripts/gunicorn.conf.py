"""Gunicorn configuration for stock-monitor production deployment.

WebSocket Support:
    For WebSocket support, use eventlet worker class:
    
    gunicorn -k eventlet -c gunicorn.conf.py wsgi:app
    
    Or set environment variable:
    export USE_EVENTLET=1
    gunicorn -c gunicorn.conf.py wsgi:app
"""

import multiprocessing
import os

# macOS fork safety fix
os.environ["OBJC_DISABLE_INITIALIZE_FORK_SAFETY"] = "YES"

# Preload fix for macOS
preload_app = False

# Server socket
bind = os.getenv("STOCK_MONITOR_BIND", "0.0.0.0:5001")
backlog = 2048

# Worker processes - macOS uses fewer workers to avoid fork issues
if os.uname().sysname == "Darwin":
    workers = int(os.getenv("STOCK_MONITOR_WORKERS", 2))
else:
    workers = int(os.getenv("STOCK_MONITOR_WORKERS", multiprocessing.cpu_count() * 2 + 1))

# WebSocket support via eventlet
if os.getenv("USE_EVENTLET") or os.getenv("WEBSOCKET_ENABLED"):
    worker_class = "eventlet"
    # Eventlet works best with fewer workers due to its async nature
    workers = max(1, workers // 2)
else:
    worker_class = "sync"

worker_connections = 1000
timeout = 120
keepalive = 2

# Logging
accesslog = os.getenv("STOCK_MONITOR_ACCESS_LOG", "-")  # "-" means stdout
errorlog = os.getenv("STOCK_MONITOR_ERROR_LOG", "-")
loglevel = os.getenv("STOCK_MONITOR_LOG_LEVEL", "info")
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)s'

# Process naming
proc_name = "stock-monitor"

# Server mechanics
daemon = False
pidfile = os.getenv("STOCK_MONITOR_PIDFILE", "/tmp/stock-monitor.pid")

# SSL (optional - configure via environment or use Nginx reverse proxy)
# keyfile = "/path/to/key.pem"
# certfile = "/path/to/cert.pem"

# Preload disabled on macOS to avoid fork issues
# preload_app = True


def on_starting(server):
    """Called just before the master process is initialized."""
    pass


def on_reload(server):
    """Called when receiving SIGHUP signal."""
    pass


def when_ready(server):
    """Called just after the server is started."""
    ws_status = "WebSocket enabled" if worker_class == "eventlet" else "WebSocket disabled (HTTP only)"
    print(f"🚀 Stock Monitor server ready at {bind} with {workers} {worker_class} workers ({ws_status})")


def worker_int(worker):
    """Called when a worker receives SIGINT or SIGQUIT."""
    pass


def on_exit(server):
    """Called just before exiting Gunicorn."""
    print("👋 Stock Monitor server shutting down")
