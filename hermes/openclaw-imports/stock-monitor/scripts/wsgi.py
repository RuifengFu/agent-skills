"""WSGI entry point for Gunicorn production server with WebSocket support.

Usage:
    # With eventlet (recommended for production with WebSocket):
    gunicorn -k eventlet -c gunicorn.conf.py wsgi:app

    # Standard WSGI (WebSocket will not work):
    gunicorn -c gunicorn.conf.py wsgi:app
"""

import os

from app import create_app

# Create Flask application instance (this initializes socketio internally)
application = create_app()

# Import socketio AFTER create_app() so we get the initialized instance
from app import socketio

# For Gunicorn
app = application

if __name__ == "__main__":
    # Development mode with SocketIO
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("DEBUG", "true").lower() == "true"

    if socketio:
        socketio.run(app, host=host, port=port, debug=debug)
    else:
        app.run(host=host, port=port, debug=debug)
