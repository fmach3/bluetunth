"""
Log Viewer REST API Routes
GET /api/logs/recent      - Last N log entries (ring buffer, fast)
GET /api/logs/query       - Query SQLite log DB with filters
GET /api/logs/stats       - Log statistics
GET /api/logs/files       - List log files
GET /api/logs/tail/<file> - Tail last N lines of a log file
"""
import logging
import os
from flask import Blueprint, jsonify, request, send_file
from logging_system.logger import get_recent, get_sqlite_handler
from config import Config

logger = logging.getLogger("bluetunth.routes.logs")
log_bp = Blueprint("logs", __name__)


@log_bp.route("/recent", methods=["GET"])
def recent_logs():
    n = int(request.args.get("n", 100))
    return jsonify({"ok": True, "logs": get_recent(n), "count": n})


@log_bp.route("/query", methods=["GET"])
def query_logs():
    handler = get_sqlite_handler()
    if not handler:
        return jsonify({"ok": False, "error": "SQLite handler not initialized"}), 503
    level = request.args.get("level")
    logger_filter = request.args.get("logger")
    session = request.args.get("session")
    since = request.args.get("since")
    limit = int(request.args.get("limit", 200))
    offset = int(request.args.get("offset", 0))
    logs = handler.query(level=level, logger_filter=logger_filter,
                         session=session, since=since, limit=limit, offset=offset)
    return jsonify({"ok": True, "logs": logs, "count": len(logs)})


@log_bp.route("/stats", methods=["GET"])
def log_stats():
    handler = get_sqlite_handler()
    if not handler:
        return jsonify({"ok": False, "error": "SQLite handler not initialized"}), 503
    return jsonify({"ok": True, "stats": handler.stats()})


@log_bp.route("/files", methods=["GET"])
def list_log_files():
    files = []
    for fname in os.listdir(Config.LOG_DIR):
        fpath = os.path.join(Config.LOG_DIR, fname)
        if os.path.isfile(fpath):
            stat = os.stat(fpath)
            files.append({
                "name": fname,
                "size": stat.st_size,
                "modified": stat.st_mtime,
                "path": fpath,
            })
    return jsonify({"ok": True, "files": sorted(files, key=lambda x: -x["modified"])})


@log_bp.route("/tail/<filename>", methods=["GET"])
def tail_log(filename):
    """Return last N lines of a log file."""
    n = int(request.args.get("n", 100))
    # Sanitize filename - no path traversal
    if ".." in filename or "/" in filename or "\\" in filename:
        return jsonify({"ok": False, "error": "invalid filename"}), 400
    fpath = os.path.join(Config.LOG_DIR, filename)
    if not os.path.isfile(fpath):
        return jsonify({"ok": False, "error": "file not found"}), 404
    try:
        with open(fpath, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        tail = lines[-n:] if len(lines) >= n else lines
        return jsonify({"ok": True, "file": filename, "lines": [l.rstrip() for l in tail]})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500
