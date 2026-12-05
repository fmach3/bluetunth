"""
Puppet REST API Routes — Remote diagnostics and control
ALL endpoints require: Authorization: Bearer <PUPPET_TOKEN>

POST /api/puppet/eval           - Eval Python expression in server context
POST /api/puppet/shell          - Run shell command
GET  /api/puppet/state          - Full state dump
GET  /api/puppet/context        - List puppet context objects
POST /api/puppet/bt/connect     - Force BT connection
POST /api/puppet/bt/disconnect_all - Clear all BT connections
POST /api/puppet/obd2/raw       - Send raw AT command to OBD2 session
POST /api/puppet/log/inject     - Inject a log message
POST /api/puppet/ai/reload      - Reload AI system (clear sessions)
GET  /api/puppet/ping           - Auth check / keepalive
POST /api/puppet/bt/scan        - Trigger BT scan and return results
GET  /api/puppet/logs           - Query logs from DB
"""
import logging
from flask import Blueprint, jsonify, request
from puppet.controller import (
    check_token, puppet_eval, puppet_shell, puppet_state_dump,
    puppet_bt_connect, puppet_obd2_raw, puppet_log_inject,
    puppet_clear_bt_connections, puppet_reload_ai_system,
    get_context_summary
)

logger = logging.getLogger("bluetunth.routes.puppet")
puppet_bp = Blueprint("puppet", __name__)


def _auth(req):
    if not check_token(req):
        return jsonify({"ok": False, "error": "Unauthorized. Check PUPPET_TOKEN."}), 401
    return None


@puppet_bp.route("/ping", methods=["GET"])
def ping():
    err = _auth(request)
    if err: return err
    logger.info("Puppet ping", extra={"puppet_action": "ping"})
    return jsonify({"ok": True, "pong": True, "puppet": "active"})


@puppet_bp.route("/context", methods=["GET"])
def context():
    err = _auth(request)
    if err: return err
    return jsonify({"ok": True, "context": get_context_summary()})


@puppet_bp.route("/eval", methods=["POST"])
def eval_expr():
    err = _auth(request)
    if err: return err
    data = request.json or {}
    expr = data.get("expression", "")
    if not expr:
        return jsonify({"ok": False, "error": "expression required"}), 400
    result = puppet_eval(expr)
    return jsonify(result)


@puppet_bp.route("/shell", methods=["POST"])
def shell():
    err = _auth(request)
    if err: return err
    data = request.json or {}
    command = data.get("command", "")
    timeout = float(data.get("timeout", 10.0))
    if not command:
        return jsonify({"ok": False, "error": "command required"}), 400
    result = puppet_shell(command, timeout=timeout)
    return jsonify(result)


@puppet_bp.route("/state", methods=["GET"])
def state_dump():
    err = _auth(request)
    if err: return err
    return jsonify(puppet_state_dump())


@puppet_bp.route("/bt/connect", methods=["POST"])
def bt_connect():
    err = _auth(request)
    if err: return err
    data = request.json or {}
    address = data.get("address")
    mode = data.get("mode", "spp")
    port = int(data.get("port", 1))
    if not address:
        return jsonify({"ok": False, "error": "address required"}), 400
    return jsonify(puppet_bt_connect(address, mode, port))


@puppet_bp.route("/bt/disconnect_all", methods=["POST"])
def bt_disconnect_all():
    err = _auth(request)
    if err: return err
    return jsonify(puppet_clear_bt_connections())


@puppet_bp.route("/bt/scan", methods=["POST"])
def bt_scan():
    err = _auth(request)
    if err: return err
    data = request.json or {}
    timeout = float(data.get("timeout", 8.0))
    from bluetooth.scanner import BluetoothScanner
    scanner = BluetoothScanner()
    devices = scanner.scan_ble_sync(timeout=timeout)
    logger.info(f"Puppet BT scan: {len(devices)} devices",
                extra={"puppet_action": "bt_scan"})
    return jsonify({"ok": True, "count": len(devices), "devices": devices})


@puppet_bp.route("/obd2/raw", methods=["POST"])
def obd2_raw():
    err = _auth(request)
    if err: return err
    data = request.json or {}
    session_id = data.get("session_id", "default")
    command = data.get("command", "")
    if not command:
        return jsonify({"ok": False, "error": "command required"}), 400
    return jsonify(puppet_obd2_raw(session_id, command))


@puppet_bp.route("/log/inject", methods=["POST"])
def log_inject():
    err = _auth(request)
    if err: return err
    data = request.json or {}
    level = data.get("level", "info")
    message = data.get("message", "puppet test message")
    extra = {k: v for k, v in data.items() if k not in ("level", "message")}
    return jsonify(puppet_log_inject(level, message, **extra))


@puppet_bp.route("/ai/reload", methods=["POST"])
def ai_reload():
    err = _auth(request)
    if err: return err
    data = request.json or {}
    system_prompt = data.get("system_prompt")
    return jsonify(puppet_reload_ai_system(system_prompt))


@puppet_bp.route("/logs", methods=["GET"])
def query_logs():
    err = _auth(request)
    if err: return err
    from logging_system.logger import get_sqlite_handler, get_recent
    handler = get_sqlite_handler()
    level = request.args.get("level")
    logger_filter = request.args.get("logger")
    session = request.args.get("session")
    since = request.args.get("since")
    limit = int(request.args.get("limit", 200))
    offset = int(request.args.get("offset", 0))
    recent_only = request.args.get("recent", "false").lower() == "true"

    if recent_only or not handler:
        n = int(request.args.get("n", 100))
        return jsonify({"ok": True, "logs": get_recent(n), "source": "ring_buffer"})

    logs = handler.query(level=level, logger_filter=logger_filter,
                         session=session, since=since, limit=limit, offset=offset)
    stats = handler.stats()
    return jsonify({"ok": True, "logs": logs, "stats": stats, "source": "sqlite"})
