"""
Bluetooth REST API Routes
GET  /api/bluetooth/scan          - Scan for BLE devices
GET  /api/bluetooth/scan/classic  - Scan for Classic BT devices
GET  /api/bluetooth/devices       - Cached device list
GET  /api/bluetooth/services/<addr> - GATT services on device
GET  /api/bluetooth/connections   - Active connections
POST /api/bluetooth/connect       - Connect to device
POST /api/bluetooth/disconnect    - Disconnect
POST /api/bluetooth/write         - Write GATT characteristic
GET  /api/bluetooth/read          - Read GATT characteristic
GET  /api/bluetooth/streams       - List live streams
POST /api/bluetooth/stream/start  - Start BLE notify stream
POST /api/bluetooth/stream/stop   - Stop stream
"""
import asyncio
import logging
from flask import Blueprint, jsonify, request
from bluetooth.scanner import BluetoothScanner
from bluetooth.connector import BluetoothConnector
from bluetooth.profiles import BTProfile
from config import Config

logger = logging.getLogger("bluetunth.routes.bluetooth")
bt_bp = Blueprint("bluetooth", __name__)

scanner = BluetoothScanner()
connector = BluetoothConnector()


@bt_bp.route("/scan", methods=["GET"])
def scan_ble():
    timeout = float(request.args.get("timeout", Config.BT_SCAN_TIMEOUT))
    try:
        devices = scanner.scan_ble_sync(timeout=timeout)
        # Flag likely OBD2 devices
        for d in devices:
            d["likely_obd2"] = BTProfile.is_obd2_device(d.get("name", ""), d.get("service_uuids", []))
        return jsonify({"ok": True, "count": len(devices), "devices": devices})
    except Exception as e:
        logger.exception("BLE scan error")
        return jsonify({"ok": False, "error": str(e)}), 500


@bt_bp.route("/scan/classic", methods=["GET"])
def scan_classic():
    timeout = float(request.args.get("timeout", Config.BT_SCAN_TIMEOUT))
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        devices = loop.run_until_complete(scanner.scan_classic(timeout=timeout))
        for d in devices:
            d["likely_obd2"] = BTProfile.is_obd2_device(d.get("name", ""), [])
        return jsonify({"ok": True, "count": len(devices), "devices": devices})
    except Exception as e:
        logger.exception("Classic BT scan error")
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        loop.close()


@bt_bp.route("/devices", methods=["GET"])
def get_cached_devices():
    devices = scanner.get_cached_devices()
    return jsonify({"ok": True, "count": len(devices), "devices": devices})


@bt_bp.route("/services/<address>", methods=["GET"])
def get_services(address):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        services = loop.run_until_complete(scanner.get_services(address))
        return jsonify({"ok": True, "address": address, "services": services})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        loop.close()


@bt_bp.route("/connect", methods=["POST"])
def connect():
    data = request.json or {}
    address = data.get("address")
    mode = data.get("mode", "spp")  # spp or ble
    port = int(data.get("port", 1))
    if not address:
        return jsonify({"ok": False, "error": "address required"}), 400
    try:
        if mode == "ble":
            conn = connector.connect_ble(address)
        else:
            conn = connector.connect_spp(address, port)
        return jsonify({"ok": conn.connected, "address": address, "mode": mode,
                        "connected": conn.connected})
    except Exception as e:
        logger.exception(f"Connect error for {address}")
        return jsonify({"ok": False, "error": str(e)}), 500


@bt_bp.route("/disconnect", methods=["POST"])
def disconnect():
    data = request.json or {}
    address = data.get("address")
    if not address:
        return jsonify({"ok": False, "error": "address required"}), 400
    connector.disconnect(address)
    return jsonify({"ok": True, "address": address})


@bt_bp.route("/connections", methods=["GET"])
def list_connections():
    return jsonify({"ok": True, "connections": connector.list_connections()})


@bt_bp.route("/write", methods=["POST"])
def write_char():
    data = request.json or {}
    address = data.get("address")
    uuid = data.get("uuid")
    hex_data = data.get("data_hex", "")
    if not address or not uuid:
        return jsonify({"ok": False, "error": "address and uuid required"}), 400
    conn = connector.get_connection(address)
    if not conn:
        return jsonify({"ok": False, "error": "not connected"}), 400
    try:
        payload = bytes.fromhex(hex_data.replace(" ", ""))
        ok = conn.write_characteristic(uuid, payload)
        return jsonify({"ok": ok})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@bt_bp.route("/raw", methods=["POST"])
def send_raw():
    data = request.json or {}
    address = data.get("address")
    command = data.get("command", "")
    timeout = float(data.get("timeout", 5.0))
    if not address or not command:
        return jsonify({"ok": False, "error": "address and command required"}), 400
    conn = connector.get_connection(address)
    if not conn:
        return jsonify({"ok": False, "error": "not connected"}), 400
    try:
        resp = conn.send_command(command, timeout=timeout)
        return jsonify({"ok": True, "command": command, "response": resp})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@bt_bp.route("/read", methods=["GET"])
def read_char():
    address = request.args.get("address")
    uuid = request.args.get("uuid")
    if not address or not uuid:
        return jsonify({"ok": False, "error": "address and uuid required"}), 400
    conn = connector.get_connection(address)
    if not conn:
        return jsonify({"ok": False, "error": "not connected"}), 400
    try:
        data = conn.read_characteristic(uuid)
        return jsonify({"ok": True, "data_hex": data.hex() if data else None,
                        "data_bytes": list(data) if data else []})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500
