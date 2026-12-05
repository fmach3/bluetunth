# 🦷 BlueTunth - Bluetooth Development Kit + OBD2 Scanner

*(formerly "Blueteeth")* — free and open source. Fork it, improve it, send a pull request.

A Flask REST API + MCP Server for Python-based Bluetooth development.
Includes a full **OBD2 vehicle scanner** (Torque-inspired) with live gauges,
fault code reading/clearing, VIN lookup, and real-time WebSocket data streaming.

---

## Features

### Bluetooth Dev Kit
- **BLE scanning** (via `bleak`) — discovers GATT devices, service UUIDs, RSSI
- **Classic BT scanning** (via `pybluez`, Windows)
- **SPP/RFCOMM connections** — serial port profile for ELM327 and similar
- **BLE GATT connections** — read/write/notify characteristics
- **Raw AT command terminal** via REST or web UI
- **Live BLE notification streaming** over WebSocket (Socket.IO)
- **Device profile identification** — flags likely OBD2 adapters

### OBD2 Scanner (Torque-like)
- Connects to any **ELM327 Bluetooth adapter** (Classic SPP or BLE UART)
- Full **PID library** — 35+ Mode 01 live data PIDs decoded
- **Live data stream** — RPM, Speed, Coolant Temp, Throttle, Load, MAF, Fuel Level, Battery V, and more
- **Animated arc gauges** — canvas-rendered, color-coded by value range
- **DTC fault code reader** — Mode 03, decoded to P/C/B/U categories
- **DTC clear** — Mode 04 (resets Check Engine Light)
- **VIN reader** — Mode 09
- **Battery voltage** — via ELM327 ATRV
- **WebSocket live stream** — real-time data pushed to browser

### MCP Server
- All tools exposed as **MCP tools** for Claude Desktop integration
- Bluetooth scan, connect, send raw commands
- Full OBD2 session lifecycle via natural language AI prompts

---

## Quick Start

### 1. Install
```bash
git clone https://github.com/fmach3/bluetunth.git
cd bluetunth
```
**Windows:** run `start.bat` (first-time setup + launch), or `powershell -ExecutionPolicy Bypass -File setup.ps1`
**Linux / macOS:** `bash startlinux.sh`

Manual install:
```bash
python -m venv venv
venv\Scripts\activate          # Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env         # Linux/macOS: cp .env.example .env
```

### 2. Run Flask API + Web UI
```bash
python run.py
# Open http://localhost:5000
```

### 3. Run as MCP Server (for Claude Desktop)
```bash
python run.py --mcp
```
Add to Claude Desktop config (`%APPDATA%\Claude\claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "bluetunth": {
      "command": "python",
      "args": ["C:\\path\\to\\bluetunth\\run.py", "--mcp"],
      "env": { "PYTHONPATH": "C:\\path\\to\\bluetunth" }
    }
  }
}
```

---

## OBD2 Usage (Torque-like)

1. **Pair your ELM327 adapter** in Windows Bluetooth settings
2. Open `http://localhost:5000/obd2`
3. Use the **Bluetooth Scanner** (`/`) to find the device address
4. Enter the address in the OBD2 connect panel
5. Click **Connect & Initialize**
6. Hit **▶ Start Stream** for live gauges and tile data

### Supported ELM327 Adapters
- Any **Classic Bluetooth ELM327** dongle (most common ~$10 eBay/Amazon)
- **Vgate iCar Pro** (BLE mode supported)
- **Veepeak OBDCheck BLE**
- Any adapter presenting as Serial Port Profile (SPP)

---

## REST API Reference

### Bluetooth
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/bluetooth/scan?timeout=10` | BLE device scan |
| GET | `/api/bluetooth/scan/classic` | Classic BT scan |
| GET | `/api/bluetooth/devices` | Cached devices |
| GET | `/api/bluetooth/services/<addr>` | GATT service enumeration |
| POST | `/api/bluetooth/connect` | Connect (body: address, mode, port) |
| POST | `/api/bluetooth/disconnect` | Disconnect |
| GET | `/api/bluetooth/connections` | Active connections |
| POST | `/api/bluetooth/raw` | Send raw AT command |
| GET | `/api/bluetooth/read?address=&uuid=` | Read GATT characteristic |
| POST | `/api/bluetooth/write` | Write GATT characteristic |

### OBD2
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/obd2/session/create` | Connect + init ELM327 |
| GET | `/api/obd2/sessions` | List sessions |
| DELETE | `/api/obd2/session/<id>` | End session |
| GET | `/api/obd2/query?pids=010C,010D` | Query PIDs |
| GET | `/api/obd2/snapshot` | All common PIDs at once |
| GET | `/api/obd2/dtcs` | Read fault codes |
| POST | `/api/obd2/dtcs/clear` | Clear fault codes |
| GET | `/api/obd2/vin` | Vehicle VIN |
| GET | `/api/obd2/voltage` | Battery voltage |
| POST | `/api/obd2/stream/start` | Start WebSocket stream |
| POST | `/api/obd2/stream/stop` | Stop stream |
| GET | `/api/obd2/pids?group=Engine` | PID reference library |

---

## MCP Tools Available to Claude

- `bluetooth_scan_ble(timeout)` — find nearby BLE devices
- `bluetooth_get_services(address)` — enumerate GATT services
- `bluetooth_connect_spp(address, port)` — SPP connection
- `bluetooth_connect_ble(address)` — BLE GATT connection
- `bluetooth_disconnect(address)`
- `bluetooth_send_raw(address, command)` — raw ELM327/AT command
- `obd2_create_session(address, mode)` — full ELM327 init
- `obd2_query_pid(pid)` — single PID query
- `obd2_query_multiple_pids(pids)` — batch PID query
- `obd2_live_snapshot()` — all common live data
- `obd2_get_dtcs()` — read fault codes
- `obd2_clear_dtcs()` — clear check engine light
- `obd2_get_vin()` — vehicle VIN
- `obd2_battery_voltage()`
- `obd2_pid_library(group)` — PID reference

---

## Security notes

BlueTunth ships with safe defaults: it listens on `127.0.0.1` only, and the
**Puppet** remote-control API is **off**.

- Puppet (`PUPPET_ENABLED=true`) lets anyone holding `PUPPET_TOKEN` drive the app,
  and with `PUPPET_ALLOW_EVAL=true` run Python code on your machine. Only enable it
  on a trusted machine, with a long random token (the setup scripts generate one).
- Setting `HOST=0.0.0.0` exposes the web UI and API to your whole network.
- Never commit your `.env` — it holds your tokens and any API keys.

## Contributing

1. Fork the repo on GitHub
2. Create a branch: `git checkout -b my-fix`
3. Commit and push to your fork
4. Open a pull request

Bug reports and vehicle-specific findings (make/model/year, adapter, what worked)
are welcome as GitHub issues.

---

## Project Structure
```
bluetunth/
├── app.py                  Flask app + blueprints
├── run.py                  Entry point (Flask or MCP)
├── config.py               Config / env vars
├── requirements.txt
├── mcp_config.json         Claude Desktop MCP config
├── bluetooth/
│   ├── scanner.py          BLE + Classic scanning
│   ├── connector.py        SPP + BLE connections
│   ├── profiles.py         BT profile UUIDs
│   └── live_monitor.py     WebSocket streaming engine
├── obd2/
│   ├── scanner.py          OBD2 session manager
│   ├── commands.py         ELM327 AT commands
│   ├── decoder.py          PID response decoder
│   └── pids.py             Full PID library
├── mcp/
│   ├── server.py           MCP server (FastMCP)
│   └── tools.py            All MCP tool definitions
├── routes/
│   ├── bluetooth_routes.py BT REST API
│   ├── obd2_routes.py      OBD2 REST API
│   └── dashboard_routes.py HTML pages
├── templates/
│   ├── index.html          BT device manager
│   └── obd2.html           OBD2 Torque dashboard
└── static/
    ├── css/style.css       Dark theme
    ├── css/obd2.css        OBD2 gauge styles
    ├── js/app.js           Main page JS
    ├── js/gauges.js        Canvas arc gauges
    └── js/obd2.js          OBD2 dashboard logic
```

---

## Next Steps / Roadmap
- [ ] Trip recording + history log (SQLite)
- [ ] Fuel economy calculator (MPG/L per 100km)
- [ ] Custom PID formula editor
- [ ] CSV/JSON data export
- [ ] Freeze frame data (Mode 02)
- [ ] O2 sensor monitoring
- [ ] Torque calculation from RPM + MAF
- [ ] Mobile-responsive gauge layout
- [ ] DTC code description database lookup
- [ ] Android companion app (React Native + this API)

---

## License

MIT — see [LICENSE](LICENSE). Use it, fork it, ship it.
