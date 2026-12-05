"""
BlueTunth Structured Logger
- JSON-formatted rotating file logs
- SQLite database for queryable log storage
- WebSocket broadcast of new log entries (real-time tail)
- In-memory ring buffer for fast recent-log access
"""
import os
import json
import logging
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime
from logging.handlers import RotatingFileHandler
from typing import Optional

from config import Config

# Ensure log directories exist
os.makedirs(Config.LOG_DIR, exist_ok=True)
os.makedirs(Config.STT_AUDIO_DIR, exist_ok=True)

# ─── Ring buffer for recent logs (no DB needed for fast /api/logs/recent) ───
_ring_buffer: deque = deque(maxlen=2000)
_ring_lock = threading.Lock()

# ─── SocketIO reference (injected at startup) ────────────────────────────────
_socketio = None

def set_socketio(sio):
    global _socketio
    _socketio = sio


# ─── JSON Formatter ──────────────────────────────────────────────────────────
class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.utcfromtimestamp(record.created).isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "module": record.module,
            "func": record.funcName,
            "line": record.lineno,
        }
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        # Extra fields attached via logger.info("msg", extra={...})
        for k, v in record.__dict__.items():
            if k.startswith("bt_") or k.startswith("obd_") or k.startswith("ai_"):
                entry[k] = v
        return json.dumps(entry)


# ─── SQLite Handler ──────────────────────────────────────────────────────────
class SQLiteHandler(logging.Handler):
    def __init__(self, db_path: str):
        super().__init__()
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._lock = threading.Lock()
        self._create_table()

    def _create_table(self):
        with self._lock:
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    level TEXT NOT NULL,
                    logger TEXT,
                    msg TEXT,
                    module TEXT,
                    func TEXT,
                    line INTEGER,
                    extra TEXT,
                    session TEXT
                )
            """)
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_ts ON logs(ts)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_level ON logs(level)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_session ON logs(session)")
            self._conn.commit()

    def emit(self, record: logging.LogRecord):
        try:
            extra = {}
            for k, v in record.__dict__.items():
                if k.startswith(("bt_", "obd_", "ai_", "puppet_", "voice_")):
                    extra[k] = v
            ts = datetime.utcfromtimestamp(record.created).isoformat() + "Z"
            session = getattr(record, "session", None)
            with self._lock:
                self._conn.execute(
                    "INSERT INTO logs (ts,level,logger,msg,module,func,line,extra,session) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (ts, record.levelname, record.name, record.getMessage(),
                     record.module, record.funcName, record.lineno,
                     json.dumps(extra) if extra else None, session)
                )
                self._conn.commit()
        except Exception:
            self.handleError(record)

    def query(self, level=None, logger_filter=None, session=None,
              since=None, limit=200, offset=0) -> list:
        clauses, params = [], []
        if level:
            clauses.append("level = ?"); params.append(level.upper())
        if logger_filter:
            clauses.append("logger LIKE ?"); params.append(f"%{logger_filter}%")
        if session:
            clauses.append("session = ?"); params.append(session)
        if since:
            clauses.append("ts >= ?"); params.append(since)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        params += [limit, offset]
        with self._lock:
            cur = self._conn.execute(
                f"SELECT id,ts,level,logger,msg,module,func,line,extra,session "
                f"FROM logs {where} ORDER BY id DESC LIMIT ? OFFSET ?", params
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def stats(self) -> dict:
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) FROM logs").fetchone()[0]
            by_level = {r[0]: r[1] for r in self._conn.execute(
                "SELECT level, COUNT(*) FROM logs GROUP BY level").fetchall()}
            by_logger = {r[0]: r[1] for r in self._conn.execute(
                "SELECT logger, COUNT(*) FROM logs GROUP BY logger ORDER BY 2 DESC LIMIT 20"
            ).fetchall()}
        return {"total": total, "by_level": by_level, "by_logger": by_logger}


# ─── Ring buffer handler ──────────────────────────────────────────────────────
class RingBufferHandler(logging.Handler):
    def emit(self, record: logging.LogRecord):
        entry = {
            "ts": datetime.utcfromtimestamp(record.created).isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        with _ring_lock:
            _ring_buffer.append(entry)
        # Broadcast to WebSocket if available
        if _socketio:
            try:
                _socketio.emit("log_entry", entry, namespace="/logs")
            except Exception:
                pass


# ─── Global handler instances ─────────────────────────────────────────────────
_sqlite_handler: Optional[SQLiteHandler] = None
_initialized = False


def init_logging(socketio=None):
    """Call once at app startup. Sets up all handlers on the root logger."""
    global _sqlite_handler, _initialized
    if _initialized:
        return
    _initialized = True

    if socketio:
        set_socketio(socketio)

    root = logging.getLogger()
    root.setLevel(getattr(logging, Config.LOG_LEVEL, logging.DEBUG))

    # Remove any default handlers
    root.handlers.clear()

    # ── Console handler (plain text for readability) ──
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)-8s] %(name)s: %(message)s",
        datefmt="%H:%M:%S"
    ))
    root.addHandler(console)

    # ── Rotating JSON file handler ──
    json_path = os.path.join(Config.LOG_DIR, "bluetunth.jsonl")
    file_handler = RotatingFileHandler(
        json_path, maxBytes=Config.LOG_MAX_BYTES,
        backupCount=Config.LOG_BACKUP_COUNT, encoding="utf-8"
    )
    file_handler.setFormatter(JSONFormatter())
    root.addHandler(file_handler)

    # ── SQLite structured handler ──
    _sqlite_handler = SQLiteHandler(Config.LOG_DB_PATH)
    root.addHandler(_sqlite_handler)

    # ── Ring buffer + WebSocket handler ──
    root.addHandler(RingBufferHandler())

    logging.getLogger("bluetunth").info(
        "Logging initialized", extra={"bt_log_dir": Config.LOG_DIR}
    )


def get_sqlite_handler() -> Optional[SQLiteHandler]:
    return _sqlite_handler


def get_recent(n: int = 100) -> list:
    with _ring_lock:
        return list(_ring_buffer)[-n:]
