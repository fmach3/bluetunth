"""
Run BlueTunth Flask app + optional MCP server in parallel threads
"""
import threading
import argparse
import logging
import signal
import sys
from app import app, socketio
from config import Config

logger = logging.getLogger("bluetunth.run")

def _shutdown(signum, frame):
    """Gracefully close all BT connections before exit so RFCOMM ports release cleanly."""
    logger.info("Shutting down — closing Bluetooth connections...")
    try:
        from routes.obd2_routes import connector, obd2_scanner
        for sess_info in obd2_scanner.list_sessions():
            obd2_scanner.remove_session(sess_info["session_id"])
        connector.disconnect_all()
    except Exception as e:
        logger.warning(f"Shutdown cleanup error: {e}")
    sys.exit(0)

signal.signal(signal.SIGINT,  _shutdown)
signal.signal(signal.SIGTERM, _shutdown)

def run_flask():
    logger.info(f"Starting Flask on {Config.HOST}:{Config.PORT}")
    socketio.run(app, host=Config.HOST, port=Config.PORT, debug=Config.DEBUG, use_reloader=False, allow_unsafe_werkzeug=True)

def run_mcp():
    from mcp.server import run_mcp_server
    logger.info("Starting MCP server (stdio mode)...")
    run_mcp_server()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BlueTunth Server")
    parser.add_argument("--mcp", action="store_true", help="Run MCP server only (stdio)")
    parser.add_argument("--flask", action="store_true", help="Run Flask API only")
    parser.add_argument("--both", action="store_true", help="Run both (default)")
    args = parser.parse_args()

    if args.mcp:
        run_mcp()
    elif args.flask:
        run_flask()
    else:
        # Default: Flask + MCP in background thread
        flask_thread = threading.Thread(target=run_flask, daemon=False)
        mcp_thread = threading.Thread(target=run_mcp, daemon=True)
        flask_thread.start()
        logger.info("Flask started. Run with --mcp flag for MCP stdio mode.")
        flask_thread.join()
