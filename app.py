"""
BlueTunth - Flask REST API + MCP Server for Bluetooth Development
v1.2: + Hantek 1008 oscilloscope integration with AI waveform analysis
v1.1: + AI (Ollama/Qwen), STT/TTS, Structured Logging, Puppet Control
"""
import os
import threading
from flask import Flask, render_template
from flask_cors import CORS
from flask_socketio import SocketIO
from config import Config

# ── Initialize structured logging FIRST ───────────────────────────────────────
from logging_system import init_logging
import logging

# Initialize Flask
app = Flask(__name__)
app.config.from_object(Config)
CORS(app, resources={r"/api/*": {"origins": "*"}})
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

# Now init logging with socketio reference
init_logging(socketio=socketio)
logger = logging.getLogger("bluetunth")
logger.info(f"BlueTunth v{Config.MCP_SERVER_VERSION} starting up")

# ── Register Blueprints ────────────────────────────────────────────────────────
from routes.bluetooth_routes import bt_bp
from routes.obd2_routes import obd2_bp
from routes.dashboard_routes import dash_bp
from routes.ai_routes import ai_bp
from routes.puppet_routes import puppet_bp
from routes.log_routes import log_bp
from routes.diagnostic_routes import diag_bp
from routes.db_routes import db_bp
from routes.hantek_routes import hantek_bp
from routes.toyota_2azfe_routes import azfe_bp

app.register_blueprint(bt_bp, url_prefix="/api/bluetooth")
app.register_blueprint(obd2_bp, url_prefix="/api/obd2")
app.register_blueprint(ai_bp, url_prefix="/api/ai")
app.register_blueprint(puppet_bp, url_prefix="/api/puppet")
app.register_blueprint(log_bp, url_prefix="/api/logs")
app.register_blueprint(diag_bp, url_prefix="/api/diagnostic")
app.register_blueprint(db_bp, url_prefix="/api/db")
app.register_blueprint(hantek_bp, url_prefix="/api/hantek")
app.register_blueprint(azfe_bp, url_prefix="/api/diagnostic/toyota-2azfe")
app.register_blueprint(dash_bp)

# ── Attach live monitor ───────────────────────────────────────────────────────
from bluetooth.live_monitor import LiveMonitor
app.live_monitor = LiveMonitor(socketio)

# ── WebSocket namespace for log streaming ─────────────────────────────────────
@socketio.on("connect", namespace="/logs")
def logs_connect():
    logger.debug("Log viewer WebSocket connected")

@socketio.on("subscribe", namespace="/logs")
def logs_subscribe(data):
    from logging_system import get_recent
    socketio.emit("log_history", {"logs": get_recent(200)}, namespace="/logs")

# ── Page routes ───────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/obd2")
def obd2_dashboard():
    return render_template("obd2.html")

@app.route("/gauges")
def gauge_dashboard():
    return render_template("dashboard.html")

@app.route("/diagnose")
def diagnose():
    return render_template("diagnose.html")

@app.route("/sweep")
def full_sweep():
    return render_template("sweep.html")

@app.route("/graph")
def graph():
    return render_template("graph.html")

@app.route("/vehicles")
def vehicles():
    return render_template("vehicles.html")

@app.route("/diagnostics")
def diagnostics_hub():
    return render_template("diagnostics.html")

@app.route("/diagnose/catalyst")
def diagnose_catalyst():
    return render_template("diagnose_catalyst.html")

@app.route("/diagnose/o2sensor")
def diagnose_o2():
    return render_template("diagnose_o2.html")

@app.route("/diagnose/vacuum")
def diagnose_vacuum():
    return render_template("diagnose_vacuum.html")

@app.route("/diagnose/maf")
def diagnose_maf():
    return render_template("diagnose_maf.html")

@app.route("/diagnose/thermostat")
def diagnose_thermostat():
    return render_template("diagnose_thermostat.html")

@app.route("/diagnose/ignition")
def diagnose_ignition():
    return render_template("diagnose_ignition.html")

@app.route("/diagnose/charging")
def diagnose_charging():
    return render_template("diagnose_charging.html")

@app.route("/diagnose/economy")
def diagnose_economy():
    return render_template("diagnose_economy.html")

@app.route("/diagnose/performance")
def diagnose_performance():
    return render_template("diagnose_performance.html")

@app.route("/diagnose/toyota-2azfe-rich")
def diagnose_toyota_2azfe_rich():
    return render_template("diagnose_toyota_2azfe_rich.html")

@app.route("/chat")
def chat_page():
    return render_template("ai_chat.html")

@app.route("/logs-viewer")
def logs_viewer():
    return render_template("logs.html")

@app.route("/puppet-panel")
def puppet_panel():
    return render_template("puppet.html")

@app.route("/oscilloscope")
def oscilloscope():
    return render_template("oscilloscope.html")

@app.route("/api/health")
def health():
    from ai.ollama_client import OllamaClient
    from routes.hantek_routes import _direct_scope, _use_bridge
    ollama_ok = OllamaClient().is_available()
    return {
        "status": "ok",
        "service": "bluetunth",
        "version": Config.MCP_SERVER_VERSION,
        "ollama": ollama_ok,
        "puppet_enabled": Config.PUPPET_ENABLED,
        "hantek_connected": _use_bridge() or _direct_scope.connected,
    }

# ── Register puppet context for eval/inspect ─────────────────────────────────
from puppet import register_context
from routes.bluetooth_routes import connector as bt_connector
from routes.obd2_routes import obd2_scanner
from ai import chat_manager

register_context(
    app=app, socketio=socketio, config=Config,
    bt_connector=bt_connector, obd2_scanner=obd2_scanner,
    chat_manager=chat_manager, live_monitor=app.live_monitor
)

logger.info("BlueTunth v1.2 app initialization complete — Hantek 1008 support active")
