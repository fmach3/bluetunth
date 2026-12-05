"""
OBD2 Service Routines
Non-programming diagnostic service workflows accessible via standard OBD2.
All routines use Mode 01/03/04/09 commands only — no ECU unlock required.
"""
import logging
import time
from typing import Optional, Dict, Any

logger = logging.getLogger("bluetunth.obd2.service_routines")

ROUTINE_CATALOG = {
    "throttle_relearn": {
        "name": "Throttle Body Idle Relearn",
        "description": (
            "Resets idle adaptation after throttle body cleaning or replacement. "
            "Guided procedure — clears idle trim and allows ECU to relearn."
        ),
        "compatible": ["Toyota", "Honda", "Audi", "VW", "Generic"],
        "steps": [
            "Ensure engine is at operating temp (coolant > 80°C).",
            "Turn ignition OFF for 10 seconds.",
            "Turn ignition ON (do not start) for 3 seconds.",
            "Depress/release accelerator pedal 5 times within 5 seconds.",
            "Wait 7 seconds, then fully depress pedal and hold.",
            "Watch for MIL lamp to blink — confirms learning mode entry.",
            "Release pedal. Wait 20 seconds for idle to stabilize.",
            "Start engine and verify smooth idle (target: 600–900 RPM).",
        ],
        "monitor_pids": ["010C", "0111", "0104"],
        "success_criteria": {"010C": (600, 900), "0104": (10, 35)},
        "caution": None,
    },
    "dpf_regen_check": {
        "name": "DPF / Diesel Particulate Filter Status Check",
        "description": (
            "Reads DPF soot load indicators and catalyst temps. "
            "Passive regen monitoring — forced regen requires OEM software."
        ),
        "compatible": ["Audi (diesel)", "VW (diesel)", "BMW (diesel)", "Toyota (diesel)"],
        "steps": [
            "Read PID 014D (time with MIL on) — high values suggest regen issues.",
            "Read catalyst temps 013C/013D — low temps indicate passive regen not occurring.",
            "Check for DTCs P2002/P2003 (DPF efficiency) or P242F (soot accumulation).",
            "For passive regen: sustained highway drive at 2000–2500 RPM for 20–30 min.",
            "Verify exhaust temp rises above 550°C (via catalyst temp PID).",
            "Re-check DTCs and monitor status after regen attempt.",
        ],
        "monitor_pids": ["013C", "013D", "014D", "010C", "010D"],
        "success_criteria": {"013C": (500, 900)},
        "caution": "Forced regeneration requires OEM/dealer software if passive regen fails 3×.",
    },
    "epb_service_mode": {
        "name": "Electronic Parking Brake Service Mode",
        "description": "Guides EPB caliper retraction for rear pad replacement. Actual motor actuation requires bi-directional tool.",
        "compatible": ["Audi", "VW", "BMW", "Volvo"],
        "steps": [
            "WARNING: Use wheel chocks and safety stands before brake work.",
            "Connect scan tool with bi-directional capability.",
            "Navigate to EPB service menu and select 'Open / Service Position'.",
            "Wait for audible click confirming full piston retraction.",
            "Replace rear brake pads.",
            "Select 'Close / Reset' to extend pistons to pad thickness.",
            "Verify parking brake function and clear any EPB DTCs.",
        ],
        "monitor_pids": [],
        "caution": "Piston retraction REQUIRES a bi-directional scan tool.",
        "requires_bidirectional": True,
    },
    "idle_fuel_trim_diagnosis": {
        "name": "Fuel Trim Diagnostic Workflow",
        "description": "Live data capture to diagnose lean/rich conditions, vacuum leaks, and injector issues.",
        "compatible": ["Generic", "Toyota", "Audi", "Honda", "Ford"],
        "steps": [
            "Warm engine to operating temp (coolant > 85°C).",
            "Record STFT B1 (0106) and LTFT B1 (0107). Target: within ±5%.",
            "Both lean (positive >+10%): vacuum leak, low fuel pressure, or MAF under-read.",
            "Both rich (negative <-10%): injector leak, EVAP purge issue, or MAF over-read.",
            "Spray carb cleaner at intake manifold gaskets — RPM rise = vacuum leak.",
            "Check MAF at idle: target 2–8 g/s for 4-cylinder engines.",
            "Compare trims at idle vs 2000 RPM — improvement at speed = vacuum leak.",
        ],
        "monitor_pids": ["0106", "0107", "0108", "0109", "0110", "010C", "0105"],
        "success_criteria": {"0106": (-5, 5), "0107": (-5, 5)},
        "caution": None,
    },
    "o2_sensor_test": {
        "name": "O2 Sensor Response & Catalyst Test",
        "description": "Tests upstream O2 switching speed and downstream stability to identify lazy sensors and failed cats.",
        "compatible": ["Generic", "Toyota", "Honda", "Ford"],
        "steps": [
            "Warm engine fully (coolant > 85°C, runtime > 5 min).",
            "Monitor upstream O2 B1S1 (0114): should switch 0.1V–0.9V rapidly at idle.",
            "Healthy sensor switches >8× per 10 seconds.",
            "Monitor downstream O2 B1S2 (0115): should be stable ~0.6–0.8V.",
            "If downstream mirrors upstream: catalyst has failed efficiency.",
            "Check for P0133 (slow response) or P0420 (catalyst efficiency).",
            "Wideband lambda (0124): target 0.97–1.03 at warm idle.",
        ],
        "monitor_pids": ["0114", "0115", "0118", "0119", "0124", "010C", "0105"],
        "success_criteria": {"0124": (0.97, 1.03)},
        "caution": None,
    },
    "battery_alternator_test": {
        "name": "Battery & Charging System Test",
        "description": "Tests battery and alternator output using voltage monitoring.",
        "compatible": ["Generic"],
        "steps": [
            "Engine OFF: read battery voltage via ATRV or PID 0142. Target: 12.4–12.8V.",
            "Start engine: target 13.8–14.7V (charging system active).",
            "Turn on all loads (AC, lights, fan, defrost).",
            "Under full load: voltage must not drop below 13.4V.",
            "Rev to 2000 RPM — voltage should remain stable.",
            "Below 13.4V under load: alternator failing.",
            "Above 15V: voltage regulator failure — stop driving immediately.",
        ],
        "monitor_pids": ["0142", "010C"],
        "success_criteria": {"0142": (13.4, 14.8)},
        "caution": None,
    },
    "misfire_monitor": {
        "name": "Misfire Detection Monitoring Session",
        "description": "Extended monitoring to identify cylinder misfire patterns under various conditions.",
        "compatible": ["Generic"],
        "steps": [
            "Check stored misfires: DTCs P0300–P0306.",
            "Monitor idle RPM stability — fluctuations >±50 RPM indicate misfire.",
            "Check engine load (0104) — high-load misfires suggest ignition or compression issues.",
            "Monitor fuel trims simultaneously — lean condition can cause misfire.",
            "Note coolant temp: cold-start misfires suggest injector or cold-start issues.",
            "Record RPM/speed when misfire worsens to identify load-dependent patterns.",
            "On COP ignition: swap coils to see if misfire code follows the coil.",
        ],
        "monitor_pids": ["010C", "0104", "010B", "010E", "0106", "0107", "0105"],
        "caution": "Continued misfires can damage the catalytic converter — address promptly.",
    },
    "steering_angle_reset": {
        "name": "Steering Angle Sensor Calibration",
        "description": "Guides SAS re-calibration after alignment or steering component work.",
        "compatible": ["Toyota", "Audi", "VW", "Honda"],
        "steps": [
            "Position vehicle on level surface, wheels pointing straight ahead.",
            "Verify wheel alignment is within spec.",
            "Use scan tool to navigate to SAS calibration menu.",
            "Perform straight-ahead zero-point calibration per tool prompts.",
            "Cycle ignition OFF for 5 seconds, then ON.",
            "Verify VSC/ESP warning light extinguishes.",
            "Perform low-speed figure-8 test to confirm dynamic calibration.",
        ],
        "monitor_pids": ["010D"],
        "caution": "Perform proper wheel alignment BEFORE SAS calibration.",
        "requires_bidirectional": True,
    },
}


class ServiceRoutineRunner:
    """Executes and monitors OBD2 service routines via a live session."""

    def __init__(self, obd2_session):
        self.session = obd2_session

    def describe_routine(self, routine_id: str) -> Optional[dict]:
        return ROUTINE_CATALOG.get(routine_id)

    def list_routines(self) -> list:
        return [
            {
                "id": rid,
                "name": r["name"],
                "compatible": r["compatible"],
                "requires_bidirectional": r.get("requires_bidirectional", False),
                "caution": r.get("caution"),
            }
            for rid, r in ROUTINE_CATALOG.items()
        ]

    def capture_baseline(self, routine_id: str) -> Dict[str, Any]:
        """Capture live sensor readings for pids required by this routine."""
        routine = ROUTINE_CATALOG.get(routine_id)
        if not routine:
            return {"error": f"Unknown routine: {routine_id}"}
        pids = routine.get("monitor_pids", [])
        if not pids:
            return {"pids": {}, "routine_id": routine_id}
        results = self.session.query_multiple(pids)
        return {
            "routine_id": routine_id,
            "routine_name": routine["name"],
            "timestamp": time.time(),
            "pids": results,
        }

    def evaluate_success(self, routine_id: str, live_values: dict) -> dict:
        """Compare live PID values against routine success criteria."""
        routine = ROUTINE_CATALOG.get(routine_id)
        if not routine:
            return {"error": f"Unknown routine: {routine_id}"}
        criteria = routine.get("success_criteria", {})
        evaluation = {}
        overall_pass = True
        for pid, (lo, hi) in criteria.items():
            val_data = live_values.get(pid, {})
            val = val_data.get("value") if isinstance(val_data, dict) else None
            name = val_data.get("name", pid) if isinstance(val_data, dict) else pid
            if val is None:
                evaluation[pid] = {"status": "no_data", "expected": f"{lo}–{hi}", "name": name}
                overall_pass = False
            elif lo <= val <= hi:
                evaluation[pid] = {"status": "pass", "value": val, "expected": f"{lo}–{hi}", "name": name}
            else:
                evaluation[pid] = {"status": "fail", "value": val, "expected": f"{lo}–{hi}", "name": name}
                overall_pass = False
        return {"routine_id": routine_id, "overall_pass": overall_pass, "criteria": evaluation}
