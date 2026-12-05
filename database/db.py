"""
BlueTunth Vehicle Database
SQLite — vehicles, scan sessions, PID recordings, service history, DTC history
"""
import sqlite3, json, os
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "bluetunth.db"
DB_PATH.parent.mkdir(exist_ok=True)

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS vehicles (
    vin         TEXT PRIMARY KEY,
    make        TEXT,
    model       TEXT,
    year        INTEGER,
    engine      TEXT,
    trim        TEXT,
    color       TEXT,
    notes       TEXT,
    created_at  TEXT DEFAULT (datetime('now')),
    updated_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS scan_sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    vin         TEXT REFERENCES vehicles(vin),
    mileage     INTEGER,
    protocol    TEXT,
    adapter     TEXT,
    started_at  TEXT DEFAULT (datetime('now')),
    ended_at    TEXT,
    notes       TEXT,
    sweep_score INTEGER,
    sweep_data  TEXT
);

CREATE TABLE IF NOT EXISTS recordings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  INTEGER REFERENCES scan_sessions(id),
    vin         TEXT,
    label       TEXT,
    tag         TEXT,
    pids        TEXT,
    started_at  TEXT DEFAULT (datetime('now')),
    ended_at    TEXT,
    frame_count INTEGER DEFAULT 0,
    notes       TEXT
);

CREATE TABLE IF NOT EXISTS frames (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    recording_id INTEGER REFERENCES recordings(id) ON DELETE CASCADE,
    ts           REAL,
    data         TEXT
);
CREATE INDEX IF NOT EXISTS idx_frames_rec ON frames(recording_id, ts);

CREATE TABLE IF NOT EXISTS service_records (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    vin         TEXT REFERENCES vehicles(vin),
    date        TEXT,
    mileage     INTEGER,
    type        TEXT,
    title       TEXT,
    description TEXT,
    shop        TEXT,
    tech        TEXT,
    cost        REAL,
    parts       TEXT,
    dtcs        TEXT,
    attachments TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS dtc_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    vin         TEXT REFERENCES vehicles(vin),
    session_id  INTEGER,
    code        TEXT,
    description TEXT,
    status      TEXT DEFAULT 'active',
    first_seen  TEXT DEFAULT (datetime('now')),
    last_seen   TEXT DEFAULT (datetime('now')),
    cleared_at  TEXT
);

CREATE TABLE IF NOT EXISTS diagnostic_reports (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  INTEGER REFERENCES scan_sessions(id),
    vin         TEXT REFERENCES vehicles(vin),
    type        TEXT NOT NULL,
    title       TEXT,
    score       INTEGER,
    data        TEXT,
    notes       TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_diag_reports_vin ON diagnostic_reports(vin, created_at DESC);
"""

def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db():
    with get_db() as conn:
        conn.executescript(SCHEMA)
    return True

# ── Vehicles ──────────────────────────────────────────────────────────────────
def upsert_vehicle(vin, **kwargs):
    fields = {k: v for k, v in kwargs.items()
              if k in ('make','model','year','engine','trim','color','notes')}
    with get_db() as conn:
        existing = conn.execute("SELECT vin FROM vehicles WHERE vin=?", (vin,)).fetchone()
        if existing:
            sets = ', '.join(f'{k}=?' for k in fields)
            vals = list(fields.values()) + [datetime.now().isoformat(), vin]
            if sets:
                conn.execute(f"UPDATE vehicles SET {sets}, updated_at=? WHERE vin=?", vals)
        else:
            fields['vin'] = vin
            cols = ', '.join(fields.keys())
            phs  = ', '.join('?' * len(fields))
            conn.execute(f"INSERT INTO vehicles ({cols}) VALUES ({phs})", list(fields.values()))
        return conn.execute("SELECT * FROM vehicles WHERE vin=?", (vin,)).fetchone()

def get_vehicle(vin):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM vehicles WHERE vin=?", (vin,)).fetchone()
        return dict(row) if row else None

def list_vehicles():
    with get_db() as conn:
        rows = conn.execute("""
            SELECT v.*,
                COUNT(DISTINCT ss.id) as scan_count,
                MAX(ss.started_at) as last_scan,
                COUNT(DISTINCT sr.id) as service_count,
                MAX(CASE WHEN ss_m.max_scan_mileage > sr_m.max_svc_mileage
                         THEN ss_m.max_scan_mileage ELSE sr_m.max_svc_mileage END) as last_mileage
            FROM vehicles v
            LEFT JOIN scan_sessions ss ON ss.vin=v.vin
            LEFT JOIN service_records sr ON sr.vin=v.vin
            LEFT JOIN (SELECT vin, MAX(mileage) as max_scan_mileage
                       FROM scan_sessions WHERE mileage IS NOT NULL GROUP BY vin) ss_m ON ss_m.vin=v.vin
            LEFT JOIN (SELECT vin, MAX(mileage) as max_svc_mileage
                       FROM service_records WHERE mileage IS NOT NULL GROUP BY vin) sr_m ON sr_m.vin=v.vin
            GROUP BY v.vin ORDER BY last_scan DESC
        """).fetchall()
        return [dict(r) for r in rows]

# ── Scan Sessions ─────────────────────────────────────────────────────────────
def start_session(vin, mileage=None, protocol=None, adapter=None, notes=None):
    with get_db() as conn:
        # Ensure vehicle exists
        if vin and not conn.execute("SELECT vin FROM vehicles WHERE vin=?", (vin,)).fetchone():
            conn.execute("INSERT INTO vehicles (vin) VALUES (?)", (vin,))
        cur = conn.execute(
            "INSERT INTO scan_sessions (vin,mileage,protocol,adapter,notes) VALUES (?,?,?,?,?)",
            (vin, mileage, protocol, adapter, notes))
        return cur.lastrowid

def end_session(session_id, sweep_score=None, sweep_data=None):
    with get_db() as conn:
        conn.execute("""UPDATE scan_sessions SET ended_at=datetime('now'),
            sweep_score=?, sweep_data=? WHERE id=?""",
            (sweep_score, json.dumps(sweep_data) if sweep_data else None, session_id))

def get_session_history(vin, limit=50):
    with get_db() as conn:
        rows = conn.execute("""
            SELECT ss.*, COUNT(r.id) as recording_count
            FROM scan_sessions ss
            LEFT JOIN recordings r ON r.session_id=ss.id
            WHERE ss.vin=? GROUP BY ss.id ORDER BY ss.started_at DESC LIMIT ?
        """, (vin, limit)).fetchall()
        return [dict(r) for r in rows]

# ── Recordings ────────────────────────────────────────────────────────────────
def start_recording(session_id, vin, label, pids, tag=None, notes=None):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO recordings (session_id,vin,label,tag,pids,notes) VALUES (?,?,?,?,?,?)",
            (session_id, vin, label, tag, json.dumps(pids), notes))
        return cur.lastrowid

def add_frame(recording_id, ts, data):
    with get_db() as conn:
        conn.execute("INSERT INTO frames (recording_id,ts,data) VALUES (?,?,?)",
                     (recording_id, ts, json.dumps(data)))
        conn.execute("UPDATE recordings SET frame_count=frame_count+1 WHERE id=?",
                     (recording_id,))

def add_frames_bulk(recording_id, frames):
    """frames = list of (ts, data_dict)"""
    with get_db() as conn:
        rows = [(recording_id, ts, json.dumps(d)) for ts, d in frames]
        conn.executemany("INSERT INTO frames (recording_id,ts,data) VALUES (?,?,?)", rows)
        conn.execute("UPDATE recordings SET frame_count=frame_count+? WHERE id=?",
                     (len(rows), recording_id))

def stop_recording(recording_id):
    with get_db() as conn:
        conn.execute("UPDATE recordings SET ended_at=datetime('now') WHERE id=?",
                     (recording_id,))
        row = conn.execute("SELECT * FROM recordings WHERE id=?", (recording_id,)).fetchone()
        return dict(row) if row else None

def get_recording_frames(recording_id):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT ts, data FROM frames WHERE recording_id=? ORDER BY ts",
            (recording_id,)).fetchall()
        return [{'ts': r['ts'], 'data': json.loads(r['data'])} for r in rows]

def list_recordings(vin=None, limit=100):
    with get_db() as conn:
        if vin:
            rows = conn.execute("""
                SELECT r.*, ss.mileage, ss.started_at as session_date
                FROM recordings r LEFT JOIN scan_sessions ss ON ss.id=r.session_id
                WHERE r.vin=? ORDER BY r.started_at DESC LIMIT ?
            """, (vin, limit)).fetchall()
        else:
            rows = conn.execute("""
                SELECT r.*, ss.mileage FROM recordings r
                LEFT JOIN scan_sessions ss ON ss.id=r.session_id
                ORDER BY r.started_at DESC LIMIT ?
            """, (limit,)).fetchall()
        return [dict(r) for r in rows]

# ── Service Records ────────────────────────────────────────────────────────────
def add_service_record(vin, **kwargs):
    allowed = ('date','mileage','type','title','description','shop','tech',
               'cost','parts','dtcs','attachments')
    fields = {k: v for k, v in kwargs.items() if k in allowed}
    fields['vin'] = vin
    with get_db() as conn:
        if vin and not conn.execute("SELECT vin FROM vehicles WHERE vin=?", (vin,)).fetchone():
            conn.execute("INSERT INTO vehicles (vin) VALUES (?)", (vin,))
        cols = ', '.join(fields.keys())
        phs  = ', '.join('?' * len(fields))
        cur  = conn.execute(f"INSERT INTO service_records ({cols}) VALUES ({phs})",
                            list(fields.values()))
        return cur.lastrowid

def get_service_records(vin, limit=100):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM service_records WHERE vin=? ORDER BY date DESC, mileage DESC LIMIT ?",
            (vin, limit)).fetchall()
        return [dict(r) for r in rows]

def get_full_vehicle_profile(vin):
    """Return everything about a vehicle for the history page."""
    vehicle   = get_vehicle(vin)
    sessions  = get_session_history(vin, 20)
    service   = get_service_records(vin, 50)
    recs      = list_recordings(vin, 50)
    reports   = get_reports_for_vin(vin, 100)
    with get_db() as conn:
        dtcs = conn.execute(
            "SELECT * FROM dtc_history WHERE vin=? ORDER BY last_seen DESC LIMIT 50",
            (vin,)).fetchall()
    return {
        'vehicle': vehicle,
        'sessions': sessions,
        'service_records': service,
        'recordings': recs,
        'dtc_history': [dict(d) for d in dtcs],
        'diagnostic_reports': reports,
    }

# ── DTC History ────────────────────────────────────────────────────────────────
def record_dtc(vin, session_id, code, description, status='active'):
    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM dtc_history WHERE vin=? AND code=? AND status='active'",
            (vin, code)).fetchone()
        if existing:
            conn.execute("UPDATE dtc_history SET last_seen=datetime('now') WHERE id=?",
                         (existing['id'],))
        else:
            conn.execute("""INSERT INTO dtc_history (vin,session_id,code,description,status)
                VALUES (?,?,?,?,?)""", (vin, session_id, code, description, status))

# ── Stats ──────────────────────────────────────────────────────────────────────
def get_db_stats():
    with get_db() as conn:
        return {
            'vehicles':  conn.execute("SELECT COUNT(*) FROM vehicles").fetchone()[0],
            'sessions':  conn.execute("SELECT COUNT(*) FROM scan_sessions").fetchone()[0],
            'recordings':conn.execute("SELECT COUNT(*) FROM recordings").fetchone()[0],
            'frames':    conn.execute("SELECT COUNT(*) FROM frames").fetchone()[0],
            'service':   conn.execute("SELECT COUNT(*) FROM service_records").fetchone()[0],
        }

# ── Diagnostic Reports ─────────────────────────────────────────────────────────
def save_diagnostic_report(session_id, vin, report_type, title, score=None, data=None):
    """
    Persist a diagnostic event.
    report_type: 'sweep' | 'dtc_scan' | 'dtc_clear' | 'full_diagnosis' | 'individual_test'
    Returns the new report id.
    """
    with get_db() as conn:
        # Ensure vehicle row exists
        if vin and not conn.execute("SELECT vin FROM vehicles WHERE vin=?", (vin,)).fetchone():
            conn.execute("INSERT INTO vehicles (vin) VALUES (?)", (vin,))
        cur = conn.execute(
            """INSERT INTO diagnostic_reports (session_id, vin, type, title, score, data)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (session_id, vin, report_type, title,
             score, json.dumps(data) if data is not None else None))
        return cur.lastrowid

def update_report_notes(report_id, notes):
    with get_db() as conn:
        conn.execute("UPDATE diagnostic_reports SET notes=? WHERE id=?", (notes, report_id))

def get_reports_for_vin(vin, limit=100):
    with get_db() as conn:
        rows = conn.execute(
            """SELECT * FROM diagnostic_reports WHERE vin=?
               ORDER BY created_at DESC LIMIT ?""",
            (vin, limit)).fetchall()
        return [dict(r) for r in rows]

def get_report(report_id):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM diagnostic_reports WHERE id=?", (report_id,)).fetchone()
        return dict(row) if row else None

# Init on import
init_db()
