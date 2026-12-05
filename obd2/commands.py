"""
OBD2 Commands - ELM327 AT command set and OBD2 mode commands
"""

class OBD2Commands:
    # ELM327 AT Commands (initialization)
    ATZ    = "ATZ"      # Reset
    ATE0   = "ATE0"     # Echo off
    ATL0   = "ATL0"     # Linefeeds off
    ATS0   = "ATS0"     # Spaces off
    ATH0   = "ATH0"     # Headers off
    ATH1   = "ATH1"     # Headers on
    ATSP0  = "ATSP0"    # Auto protocol
    ATSP6  = "ATSP6"    # ISO 15765-4 CAN (11-bit, 500 kbaud)
    ATDP   = "ATDP"     # Describe protocol
    ATDPN  = "ATDPN"    # Describe protocol by number
    ATIV   = "ATIV"     # Version info
    ATRV   = "ATRV"     # Read voltage
    ATMA   = "ATMA"     # Monitor all
    ATST   = "ATST{}"   # Set timeout (hex)
    ATAT1  = "ATAT1"    # Adaptive timing
    ATCAF0 = "ATCAF0"   # CAN auto formatting off
    ATCAF1 = "ATCAF1"   # CAN auto formatting on

    INIT_SEQUENCE = [
        "ATZ", "ATE0", "ATL0", "ATS0", "ATH0", "ATAT1", "ATSP0"
    ]

    # OBD2 Modes
    MODE_CURRENT_DATA      = "01"
    MODE_FREEZE_FRAME      = "02"
    MODE_SHOW_DTC          = "03"
    MODE_CLEAR_DTC         = "04"
    MODE_TEST_RESULTS_O2   = "05"
    MODE_ONBOARD_MONITORING= "06"
    MODE_PENDING_DTC       = "07"
    MODE_CONTROL           = "08"
    MODE_VEHICLE_INFO      = "09"
    MODE_PERM_DTC          = "0A"

    @staticmethod
    def pid(mode: str, pid: str) -> str:
        """Format OBD2 command: e.g. pid('01', '0C') -> '010C'"""
        return f"{mode}{pid.upper()}"

    @staticmethod
    def query(pid_key: str) -> str:
        """Return ELM327 query string for a given PID key (e.g. '010C' -> '010C')."""
        return pid_key.upper()

    COMMON_LIVE_PIDS = [
        "010C",  # RPM
        "010D",  # Speed
        "0105",  # Coolant Temp
        "010F",  # Intake Air Temp
        "0111",  # Throttle Position
        "0104",  # Engine Load
        "010B",  # Manifold Pressure (MAP) — not supported on all vehicles (returns NO DATA)
        "010E",  # Timing Advance
        "0110",  # MAF Air Flow
        "0142",  # Battery / Module Voltage
        "012F",  # Fuel Tank Level
        "015E",  # Fuel Rate
        "0133",  # Barometric Pressure
        "015C",  # Engine Oil Temp
        # ── Fuel trim & O2 (always attempt — ECU returns NO DATA if unsupported) ──
        "0106",  # STFT Bank 1
        "0107",  # LTFT Bank 1
        "0114",  # O2 Sensor B1S1 (narrowband — may be NO DATA if vehicle uses wideband)
        "0115",  # O2 Sensor B1S2
        "0124",  # Wideband O2 B1S1 lambda ratio (fallback when 0114 unsupported)
        "0134",  # Wideband O2 B1S1 current mA
    ]

    FUEL_TRIM_PIDS = [
        "0106",  # STFT Bank 1
        "0107",  # LTFT Bank 1
        "0108",  # STFT Bank 2
        "0109",  # LTFT Bank 2
        "0144",  # Commanded Equiv Ratio (lambda)
    ]

    O2_SENSOR_PIDS = [
        "0114",  # O2 B1S1
        "0115",  # O2 B1S2
        "0118",  # O2 B2S1
        "0119",  # O2 B2S2
        "0124",  # Wideband B1S1
        "0125",  # Wideband B1S2
        "0128",  # Wideband B2S1
    ]

    TURBO_PIDS = [
        "010B",  # MAP (boost pressure)
        "010F",  # Intake Air Temp
        "0133",  # Barometric Pressure
        "013C",  # Catalyst Temp B1S1
        "015D",  # Fuel Injection Timing
    ]

    DIAGNOSTIC_PIDS = [
        "0121",  # Distance with MIL
        "0131",  # Distance since codes cleared
        "014D",  # Time with MIL on
        "014E",  # Time since codes cleared
        "0130",  # Warm-ups since codes cleared
    ]
