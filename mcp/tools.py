"""
MCP Tool Definitions for BlueTunth
All tools are callable by Claude (or any MCP client) over stdio
"""
import json
import logging
# Shared instances — import from routes to use the same objects as the web server
from bluetooth.scanner import BluetoothScanner
from bluetooth.connector import BluetoothConnector
from bluetooth.profiles import BTProfile
from obd2.pids import PID_LIBRARY, PID_GROUPS
from obd2.commands import OBD2Commands
from config import Config

logger = logging.getLogger("bluetunth.mcp.tools")

_scanner = BluetoothScanner()
_connector = BluetoothConnector()

# Lazy import to avoid circular imports at module load time
def _get_obd2():
    from routes.obd2_routes import obd2_scanner
    return obd2_scanner


def register_all_tools(mcp):
    """Register all BlueTunth tools with the MCP server."""

    # ─── BLUETOOTH TOOLS ────────────────────────────────────────────────────

    @mcp.tool()
    def bluetooth_scan_ble(timeout: float = 10.0) -> str:
        """
        Scan for nearby BLE (Bluetooth Low Energy) devices.
        Returns a list of device names, addresses, RSSI, and service UUIDs.
        Flags devices likely to be OBD2 adapters.
        """
        devices = _scanner.scan_ble_sync(timeout=timeout)
        for d in devices:
            d["likely_obd2"] = BTProfile.is_obd2_device(d.get("name",""), d.get("service_uuids",[]))
            d["profile_names"] = [BTProfile.identify(u) for u in d.get("service_uuids", [])]
        return json.dumps({"count": len(devices), "devices": devices}, indent=2)

    @mcp.tool()
    def bluetooth_get_cached_devices() -> str:
        """Return previously scanned Bluetooth devices from cache."""
        devices = _scanner.get_cached_devices()
        return json.dumps({"count": len(devices), "devices": devices}, indent=2)

    @mcp.tool()
    def bluetooth_get_services(address: str) -> str:
        """
        Connect to a BLE device and enumerate all its GATT services and characteristics.
        Useful for reverse-engineering unknown BLE devices.
        """
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            services = loop.run_until_complete(_scanner.get_services(address))
        finally:
            loop.close()
        return json.dumps({"address": address, "services": services}, indent=2)

    @mcp.tool()
    def bluetooth_connect_spp(address: str, port: int = 1) -> str:
        """
        Connect to a Bluetooth Classic device using SPP (Serial Port Profile / RFCOMM).
        This is the standard connection type for ELM327 OBD2 adapters.
        Returns connection status.
        """
        conn = _connector.connect_spp(address, port)
        return json.dumps({"address": address, "connected": conn.connected, "mode": "SPP"})

    @mcp.tool()
    def bluetooth_connect_ble(address: str) -> str:
        """
        Connect to a BLE device using GATT.
        Use for BLE OBD2 adapters (Vgate iCar BLE, etc.)
        """
        conn = _connector.connect_ble(address)
        return json.dumps({"address": address, "connected": conn.connected, "mode": "BLE"})

    @mcp.tool()
    def bluetooth_disconnect(address: str) -> str:
        """Disconnect from a Bluetooth device by address."""
        _connector.disconnect(address)
        return json.dumps({"address": address, "disconnected": True})

    @mcp.tool()
    def bluetooth_list_connections() -> str:
        """List all currently active Bluetooth connections."""
        return json.dumps({"connections": _connector.list_connections()}, indent=2)

    @mcp.tool()
    def bluetooth_send_raw(address: str, command: str, timeout: float = 5.0) -> str:
        """
        Send a raw AT or OBD2 command to a connected SPP device and return the response.
        Useful for direct ELM327 communication and testing.
        Example commands: ATZ, ATRV, 010C, 03
        """
        conn = _connector.get_connection(address)
        if not conn:
            return json.dumps({"error": f"No connection found for {address}"})
        response = conn.send_command(command, timeout=timeout)
        return json.dumps({"command": command, "response": response})

    # ─── OBD2 TOOLS ─────────────────────────────────────────────────────────

    @mcp.tool()
    def obd2_create_session(address: str, session_id: str = "default",
                             mode: str = "spp", port: int = 1) -> str:
        """
        Connect to an ELM327 OBD2 Bluetooth adapter and initialize communication with the vehicle ECU.
        mode: 'spp' for Classic BT (most adapters), 'ble' for Bluetooth LE adapters
        Returns session ID, protocol detected, and number of supported PIDs.
        """
        try:
            if mode == "ble":
                conn = _connector.connect_ble(address)
            else:
                conn = _connector.connect_spp(address, port)
            if not conn.connected:
                return json.dumps({"ok": False, "error": "Could not connect to device"})
            session = _get_obd2().create_session(session_id, conn)
            ok = session.initialize()
            return json.dumps({
                "ok": ok, "session_id": session_id, "protocol": session.protocol,
                "supported_pids": session.supported_pids[:20],
                "supported_pids_count": len(session.supported_pids)
            }, indent=2)
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    @mcp.tool()
    def obd2_list_sessions() -> str:
        """List all active OBD2 sessions."""
        return json.dumps({"sessions": _get_obd2().list_sessions()}, indent=2)

    @mcp.tool()
    def obd2_query_pid(pid: str, session_id: str = "default") -> str:
        """
        Query a single OBD2 PID from the vehicle.
        Examples: '010C' (RPM), '010D' (Speed), '0105' (Coolant Temp), '0111' (Throttle)
        Returns decoded value with unit.
        """
        sess = _get_obd2().get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        result = sess.query_pid(pid.upper())
        return json.dumps(result, indent=2)

    @mcp.tool()
    def obd2_query_multiple_pids(pids: list, session_id: str = "default") -> str:
        """
        Query multiple OBD2 PIDs at once.
        Pass a list like ['010C', '010D', '0105', '0111']
        Returns all decoded values.
        """
        sess = _get_obd2().get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        results = sess.query_multiple([p.upper() for p in pids])
        return json.dumps({"results": results}, indent=2)

    @mcp.tool()
    def obd2_live_snapshot(session_id: str = "default") -> str:
        """
        Get a snapshot of all common live data PIDs at once.
        Includes: RPM, Speed, Coolant Temp, Throttle, Engine Load, MAF, Fuel Level, Battery V.
        """
        sess = _get_obd2().get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        data = sess.get_live_data_snapshot()
        return json.dumps({"snapshot": data}, indent=2)

    @mcp.tool()
    def obd2_get_dtcs(session_id: str = "default") -> str:
        """
        Read Diagnostic Trouble Codes (DTCs) from the vehicle.
        Returns all stored fault codes with category (Powertrain/Chassis/Body/Network).
        """
        sess = _get_obd2().get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        result = sess.get_dtcs()
        return json.dumps(result, indent=2)

    @mcp.tool()
    def obd2_clear_dtcs(session_id: str = "default") -> str:
        """
        Clear all Diagnostic Trouble Codes and reset the MIL (Check Engine Light).
        WARNING: This erases diagnostic data from the vehicle ECU.
        """
        sess = _get_obd2().get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        result = sess.clear_dtcs()
        return json.dumps(result, indent=2)

    @mcp.tool()
    def obd2_get_vin(session_id: str = "default") -> str:
        """Read the Vehicle Identification Number (VIN) from the ECU via Mode 09."""
        sess = _get_obd2().get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        vin = sess.get_vin()
        return json.dumps({"vin": vin})

    @mcp.tool()
    def obd2_battery_voltage(session_id: str = "default") -> str:
        """Read battery/alternator voltage via ELM327 ATRV command."""
        sess = _get_obd2().get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        return json.dumps(sess.read_battery_voltage())

    @mcp.tool()
    def obd2_pid_library(group: str = "") -> str:
        """
        Return the full OBD2 PID reference library.
        Optionally filter by group: Engine, Temperature, Fuel, Electrical, Diagnostics, Vehicle Info
        """
        if group and group in PID_GROUPS:
            keys = PID_GROUPS[group]
            pids = {k: PID_LIBRARY[k] for k in keys if k in PID_LIBRARY}
        else:
            pids = PID_LIBRARY
        return json.dumps({"groups": PID_GROUPS, "pids": pids}, indent=2)

    @mcp.tool()
    def obd2_end_session(session_id: str = "default") -> str:
        """Disconnect and end an OBD2 session."""
        _get_obd2().remove_session(session_id)
        return json.dumps({"ok": True, "session_id": session_id})

    logger.info("All BlueTunth MCP tools registered")
