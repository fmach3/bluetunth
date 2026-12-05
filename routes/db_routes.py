"""BlueTunth — Vehicle Database REST Routes"""
from flask import Blueprint, request, jsonify
from database.db import (
    upsert_vehicle, get_vehicle, list_vehicles,
    start_session, end_session, get_session_history,
    start_recording, stop_recording, add_frames_bulk, get_recording_frames, list_recordings,
    add_service_record, get_service_records,
    get_full_vehicle_profile, get_db_stats, record_dtc,
    save_diagnostic_report, update_report_notes, get_reports_for_vin, get_report,
    get_db
)
import json, time

db_bp = Blueprint('db', __name__)

# ── Vehicles ──────────────────────────────────────────────────────────────────
@db_bp.route('/vehicles', methods=['GET'])
def vehicles_list():
    return jsonify(ok=True, vehicles=list_vehicles())

@db_bp.route('/vehicles/<vin>', methods=['GET'])
def vehicle_get(vin):
    v = get_vehicle(vin)
    return jsonify(ok=bool(v), vehicle=v)

@db_bp.route('/vehicles/<vin>/profile', methods=['GET'])
def vehicle_profile(vin):
    return jsonify(ok=True, **get_full_vehicle_profile(vin))

@db_bp.route('/vehicles', methods=['POST'])
def vehicle_upsert():
    d = request.json or {}
    vin = d.pop('vin', None)
    if not vin:
        return jsonify(ok=False, error='vin required'), 400
    upsert_vehicle(vin, **d)
    return jsonify(ok=True, vehicle=get_vehicle(vin))

# ── Sessions ──────────────────────────────────────────────────────────────────
@db_bp.route('/sessions/start', methods=['POST'])
def session_start():
    d = request.json or {}
    sid = start_session(
        vin=d.get('vin'), mileage=d.get('mileage'),
        protocol=d.get('protocol'), adapter=d.get('adapter'), notes=d.get('notes'))
    return jsonify(ok=True, session_id=sid)

@db_bp.route('/sessions/<int:sid>/end', methods=['POST'])
def session_end(sid):
    d = request.json or {}
    end_session(sid, sweep_score=d.get('sweep_score'), sweep_data=d.get('sweep_data'))
    return jsonify(ok=True)

@db_bp.route('/sessions/by_obd2/<session_id>/sweep_score', methods=['POST'])
def session_sweep_score(session_id):
    """Save sweep score to the DB session associated with an active OBD2 session."""
    from routes.obd2_routes import obd2_scanner
    d = request.json or {}
    sess = obd2_scanner.get_session(session_id)
    if not sess:
        return jsonify(ok=False, error='OBD2 session not found'), 404
    db_sid = getattr(sess, '_db_session_id', None)
    if not db_sid:
        # Fallback: create a DB session now so the score isn't lost
        db_sid = start_session(
            vin=getattr(sess, 'vin', None),
            protocol=getattr(sess, 'protocol', None),
            adapter=getattr(sess, 'address', None),
            notes='Auto-created on sweep complete',
        )
        sess._db_session_id = db_sid
    end_session(db_sid, sweep_score=d.get('score'), sweep_data=d.get('data'))
    return jsonify(ok=True, db_session_id=db_sid)

@db_bp.route('/sessions/<vin>/history', methods=['GET'])
def session_history(vin):
    return jsonify(ok=True, sessions=get_session_history(vin))

# ── Recordings ─────────────────────────────────────────────────────────────────
@db_bp.route('/recordings/start', methods=['POST'])
def recording_start():
    d = request.json or {}
    rid = start_recording(
        session_id=d.get('session_id'), vin=d.get('vin'),
        label=d.get('label','Recording'), pids=d.get('pids',[]),
        tag=d.get('tag'), notes=d.get('notes'))
    return jsonify(ok=True, recording_id=rid)

@db_bp.route('/recordings/<int:rid>/frames', methods=['POST'])
def recording_frames(rid):
    """Bulk ingest frames: [{ts, data}]"""
    frames = request.json or []
    add_frames_bulk(rid, [(f['ts'], f['data']) for f in frames if 'ts' in f and 'data' in f])
    return jsonify(ok=True, count=len(frames))

@db_bp.route('/recordings/<int:rid>/stop', methods=['POST'])
def recording_stop(rid):
    rec = stop_recording(rid)
    return jsonify(ok=True, recording=rec)

@db_bp.route('/recordings/<int:rid>/playback', methods=['GET'])
def recording_playback(rid):
    frames = get_recording_frames(rid)
    return jsonify(ok=True, frames=frames, count=len(frames))

@db_bp.route('/recordings', methods=['GET'])
def recordings_list():
    vin = request.args.get('vin')
    recs = list_recordings(vin)
    return jsonify(ok=True, recordings=recs)

@db_bp.route('/recordings/<int:rid>', methods=['DELETE'])
def recording_delete(rid):
    with get_db() as conn:
        conn.execute("DELETE FROM frames WHERE recording_id=?", (rid,))
        conn.execute("DELETE FROM recordings WHERE id=?", (rid,))
    return jsonify(ok=True)

# ── Service Records ────────────────────────────────────────────────────────────
@db_bp.route('/service', methods=['POST'])
def service_add():
    d = request.json or {}
    vin = d.pop('vin', None)
    if not vin:
        return jsonify(ok=False, error='vin required'), 400
    rid = add_service_record(vin, **d)
    return jsonify(ok=True, id=rid)

@db_bp.route('/service/<vin>', methods=['GET'])
def service_get(vin):
    return jsonify(ok=True, records=get_service_records(vin))

@db_bp.route('/service/<int:rid>', methods=['DELETE'])
def service_delete(rid):
    with get_db() as conn:
        conn.execute("DELETE FROM service_records WHERE id=?", (rid,))
    return jsonify(ok=True)

# ── DTC History ────────────────────────────────────────────────────────────────
@db_bp.route('/dtc', methods=['POST'])
def dtc_add():
    d = request.json or {}
    record_dtc(d.get('vin'), d.get('session_id'), d.get('code'), d.get('description'), d.get('status','active'))
    return jsonify(ok=True)

# ── Scan Comparison ────────────────────────────────────────────────────────────
@db_bp.route('/sessions/compare', methods=['POST'])
def sessions_compare():
    """Compare PID averages across two or more session IDs."""
    d = request.json or {}
    session_ids = d.get('session_ids', [])
    if len(session_ids) < 2:
        return jsonify(ok=False, error='Need at least 2 session_ids'), 400
    results = {}
    with get_db() as conn:
        for sid in session_ids:
            # Get session info
            sess = conn.execute(
                "SELECT * FROM scan_sessions WHERE id=?", (sid,)).fetchone()
            if not sess:
                continue
            sess_dict = dict(sess)
            # Get all frames for this session's recordings
            frames = conn.execute("""
                SELECT f.data FROM frames f
                JOIN recordings r ON r.id=f.recording_id
                WHERE r.session_id=?
            """, (sid,)).fetchall()
            # Aggregate PID averages
            pid_totals = {}
            pid_counts = {}
            for row in frames:
                try:
                    data = json.loads(row[0])
                    for pid, val in data.items():
                        if val is not None:
                            pid_totals[pid] = pid_totals.get(pid, 0) + float(val)
                            pid_counts[pid] = pid_counts.get(pid, 0) + 1
                except Exception:
                    pass
            pid_avgs = {pid: round(pid_totals[pid] / pid_counts[pid], 3)
                        for pid in pid_totals}
            results[str(sid)] = {
                'session': sess_dict,
                'frame_count': len(frames),
                'pid_averages': pid_avgs,
            }
    return jsonify(ok=True, comparison=results)

# ── Mileage Timeline ────────────────────────────────────────────────────────────
@db_bp.route('/vehicles/<vin>/mileage', methods=['GET'])
def vehicle_mileage(vin):
    """Return mileage datapoints from both scan sessions and service records."""
    with get_db() as conn:
        points = []
        rows = conn.execute("""
            SELECT started_at as date, mileage, 'scan' as source, protocol as note
            FROM scan_sessions WHERE vin=? AND mileage IS NOT NULL
            UNION ALL
            SELECT date, mileage, 'service' as source, title as note
            FROM service_records WHERE vin=? AND mileage IS NOT NULL
            ORDER BY date ASC
        """, (vin, vin)).fetchall()
        points = [dict(r) for r in rows]
    return jsonify(ok=True, points=points)

# ── Vehicle notes update ───────────────────────────────────────────────────────
@db_bp.route('/vehicles/<vin>', methods=['PATCH'])
def vehicle_patch(vin):
    d = request.json or {}
    upsert_vehicle(vin, **{k: v for k, v in d.items()
                          if k in ('make','model','year','engine','trim','color','notes')})
    return jsonify(ok=True, vehicle=get_vehicle(vin))

# ── Update scan session mileage ─────────────────────────────────────────────
@db_bp.route('/sessions/<int:sid>/mileage', methods=['POST'])
def session_set_mileage(sid):
    d = request.json or {}
    with get_db() as conn:
        conn.execute("UPDATE scan_sessions SET mileage=? WHERE id=?",
                     (d.get('mileage'), sid))
    return jsonify(ok=True)
    return jsonify(ok=True, **get_db_stats())

# ── Diagnostic Reports ─────────────────────────────────────────────────────────
@db_bp.route('/reports', methods=['POST'])
def report_create():
    """Create a diagnostic report (called by sweep page and diagnostic routes)."""
    d = request.json or {}
    obd2_sid = d.get('session_id', 'default')
    db_sid = None
    vin = d.get('vin')
    try:
        from routes.obd2_routes import obd2_scanner, _ensure_vin
        sess = obd2_scanner.get_session(obd2_sid)
        if sess:
            db_sid = getattr(sess, '_db_session_id', None)
            # Always try to resolve VIN — sweep often fires before VIN is cached
            resolved = _ensure_vin(sess)
            vin = vin or resolved or getattr(sess, 'vin', None)
    except Exception:
        pass
    rid = save_diagnostic_report(
        session_id=db_sid,
        vin=vin,
        report_type=d.get('type', 'sweep'),
        title=d.get('title', 'Diagnostic Report'),
        score=d.get('score'),
        data=d.get('data'),
    )
    return jsonify(ok=True, report_id=rid)

@db_bp.route('/reports/<vin>/list', methods=['GET'])
def reports_list(vin):
    """List all diagnostic reports for a VIN, newest first."""
    limit = int(request.args.get('limit', 100))
    reports = get_reports_for_vin(vin, limit)
    return jsonify(ok=True, reports=reports, count=len(reports))

@db_bp.route('/reports/<int:rid>', methods=['GET'])
def report_get(rid):
    """Get a single diagnostic report by id."""
    r = get_report(rid)
    if not r:
        return jsonify(ok=False, error='Report not found'), 404
    return jsonify(ok=True, report=r)

@db_bp.route('/reports/<int:rid>/notes', methods=['PATCH'])
def report_notes(rid):
    """Add or update service notes on a diagnostic report."""
    d = request.json or {}
    notes = d.get('notes', '')
    update_report_notes(rid, notes)
    return jsonify(ok=True, report_id=rid, notes=notes)

@db_bp.route('/reports/<int:rid>', methods=['DELETE'])
def report_delete(rid):
    with get_db() as conn:
        conn.execute("DELETE FROM diagnostic_reports WHERE id=?", (rid,))
    return jsonify(ok=True)
