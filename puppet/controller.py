"""
BlueTunth Puppet Controller
────────────────────────────
Provides a secure remote control layer for diagnostics and development.
- Inject Python expressions or statements into the live server context
- Execute controlled shell commands
- Inspect/manipulate active BT and OBD2 sessions
- Read logs, dump state, restart subsystems
- All actions logged with puppet_ prefix for audit trail

Security: All endpoints require Bearer token (PUPPET_TOKEN from config/env).
Set PUPPET_ENABLED=false to fully disable in production.
"""
import json
import logging
import os
import subprocess
import sys
import time
import traceback
from typing import Any

from config import Config

logger = logging.getLogger("bluetunth.puppet")


def check_token(request) -> bool:
    """Validate puppet bearer token from Authorization header."""
    if not Config.PUPPET_ENABLED:
        return False
    auth = request.headers.get("Authorization", "")
    token = auth.replace("Bearer ", "").strip()
    return token == Config.PUPPET_TOKEN


# ─── Puppet execution context ─────────────────────────────────────────────────
# These are the objects the puppet can inspect/call
_puppet_context: dict = {}

def register_context(**kwargs):
    """Register objects into the puppet evaluation context."""
    _puppet_context.update(kwargs)
    logger.debug(f"Puppet context updated: {list(kwargs.keys())}",
                 extra={"puppet_context_keys": list(kwargs.keys())})


def get_context_summary() -> dict:
    return {k: type(v).__name__ for k, v in _puppet_context.items()}


# ─── Core puppet actions ──────────────────────────────────────────────────────

def puppet_eval(expression: str) -> dict:
    """
    Evaluate a Python expression/statement in the puppet context.
    Supports both eval() and exec() — detects automatically.
    """
    if not Config.PUPPET_ALLOW_EVAL:
        return {"ok": False, "error": "eval disabled (PUPPET_ALLOW_EVAL=false)"}

    logger.warning(f"PUPPET EVAL: {expression[:200]}",
                   extra={"puppet_action": "eval", "puppet_expr": expression[:200]})
    t0 = time.time()
    ctx = dict(_puppet_context)
    ctx["__builtins__"] = __builtins__
    out = None
    err = None
    try:
        try:
            out = eval(expression, ctx)  # try expression first
        except SyntaxError:
            exec(expression, ctx)        # fall back to statement
            out = ctx.get("_result", None)
    except Exception:
        err = traceback.format_exc()
        logger.error(f"Puppet eval error: {err[:300]}")

    return {
        "ok": err is None,
        "expression": expression,
        "result": str(out) if out is not None else None,
        "error": err,
        "elapsed": round(time.time() - t0, 4),
    }


def puppet_shell(command: str, timeout: float = 10.0) -> dict:
    """
    Run a shell command (PowerShell on Windows).
    Blocked commands from config still apply.
    """
    blocked = Config.__dict__.get("blockedCommands", [])
    if any(b in command.lower() for b in blocked):
        return {"ok": False, "error": f"Command blocked by config"}

    logger.warning(f"PUPPET SHELL: {command[:200]}",
                   extra={"puppet_action": "shell", "puppet_cmd": command[:200]})
    try:
        result = subprocess.run(
            ["powershell.exe", "-Command", command],
            capture_output=True, text=True, timeout=timeout
        )
        return {
            "ok": True,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
            "returncode": result.returncode,
            "command": command,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Command timed out after {timeout}s"}
    except Exception as e:
        logger.error(f"Puppet shell error: {e}")
        return {"ok": False, "error": str(e)}


def puppet_state_dump() -> dict:
    """Dump full application state for diagnostics."""
    from logging_system.logger import get_recent, get_sqlite_handler
    import platform

    state = {
        "timestamp": time.time(),
        "server": {
            "python": sys.version,
            "platform": platform.platform(),
            "pid": os.getpid(),
            "cwd": os.getcwd(),
        },
        "config": {
            "ollama_host": Config.OLLAMA_HOST,
            "ollama_model": Config.OLLAMA_MODEL,
            "tts_engine": Config.TTS_ENGINE,
            "stt_engine": Config.STT_ENGINE,
            "log_dir": Config.LOG_DIR,
            "puppet_enabled": Config.PUPPET_ENABLED,
        },
        "context_objects": get_context_summary(),
        "recent_logs": get_recent(20),
    }

    # BT connections
    try:
        from routes.bluetooth_routes import connector
        state["bt_connections"] = connector.list_connections()
    except Exception as e:
        state["bt_connections"] = str(e)

    # OBD2 sessions
    try:
        from routes.obd2_routes import obd2_scanner
        state["obd2_sessions"] = obd2_scanner.list_sessions()
    except Exception as e:
        state["obd2_sessions"] = str(e)

    # Ollama status
    try:
        from ai.ollama_client import OllamaClient
        state["ollama"] = OllamaClient().is_available()
    except Exception as e:
        state["ollama"] = str(e)

    # AI chat sessions
    try:
        from ai import chat_manager
        state["ai_sessions"] = chat_manager.list_sessions()
    except Exception as e:
        state["ai_sessions"] = str(e)

    # Log stats
    try:
        handler = get_sqlite_handler()
        if handler:
            state["log_stats"] = handler.stats()
    except Exception as e:
        state["log_stats"] = str(e)

    logger.info("Puppet state dump requested",
                extra={"puppet_action": "state_dump"})
    return state


def puppet_bt_connect(address: str, mode: str = "spp", port: int = 1) -> dict:
    """Puppet: connect to a BT device directly."""
    from routes.bluetooth_routes import connector
    logger.warning(f"Puppet BT connect: {address} ({mode})",
                   extra={"puppet_action": "bt_connect", "bt_address": address})
    try:
        if mode == "ble":
            conn = connector.connect_ble(address)
        else:
            conn = connector.connect_spp(address, port)
        return {"ok": conn.connected, "address": address, "mode": mode}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def puppet_obd2_raw(session_id: str, command: str) -> dict:
    """Puppet: send raw AT command to an OBD2 session."""
    from routes.obd2_routes import obd2_scanner
    sess = obd2_scanner.get_session(session_id)
    if not sess:
        return {"ok": False, "error": f"Session '{session_id}' not found"}
    logger.warning(f"Puppet OBD2 raw [{session_id}]: {command}",
                   extra={"puppet_action": "obd2_raw", "session": session_id})
    resp = sess._send(command)
    return {"ok": True, "session_id": session_id, "command": command, "response": resp}


def puppet_log_inject(level: str, message: str, **extra) -> dict:
    """Puppet: inject a log message (useful for testing log viewer)."""
    lvl = getattr(logging, level.upper(), logging.INFO)
    logging.getLogger("bluetunth.puppet.inject").log(lvl, message, extra=extra or {})
    return {"ok": True, "level": level, "message": message}


def puppet_clear_bt_connections() -> dict:
    """Puppet: disconnect all BT connections."""
    from routes.bluetooth_routes import connector
    connector.disconnect_all()
    logger.warning("Puppet cleared all BT connections",
                   extra={"puppet_action": "clear_bt"})
    return {"ok": True}


def puppet_reload_ai_system(system_prompt: str = None) -> dict:
    """Puppet: clear AI chat sessions and optionally reset system prompt."""
    from ai import chat_manager
    sessions = [s["session_id"] for s in chat_manager.list_sessions()]
    for sid in sessions:
        chat_manager.delete(sid)
    logger.warning("Puppet reloaded AI system",
                   extra={"puppet_action": "reload_ai"})
    return {"ok": True, "cleared_sessions": sessions}
