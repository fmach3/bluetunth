"""
Bluetooth profiles and well-known UUIDs for GATT services / classic profiles
"""

class BTProfile:
    """Standard BT/BLE profile UUIDs and helpers."""

    # Classic Profiles
    SPP_UUID = "00001101-0000-1000-8000-00805f9b34fb"
    HFP_UUID = "0000111e-0000-1000-8000-00805f9b34fb"
    A2DP_UUID = "0000110d-0000-1000-8000-00805f9b34fb"
    HID_UUID  = "00001124-0000-1000-8000-00805f9b34fb"
    OBD2_ELM_SPP = "00001101-0000-1000-8000-00805f9b34fb"  # ELM327 uses SPP

    # BLE GATT Standard Services
    GENERIC_ACCESS      = "00001800-0000-1000-8000-00805f9b34fb"
    DEVICE_INFORMATION  = "0000180a-0000-1000-8000-00805f9b34fb"
    BATTERY_SERVICE     = "0000180f-0000-1000-8000-00805f9b34fb"
    HEART_RATE          = "0000180d-0000-1000-8000-00805f9b34fb"
    ENVIRONMENTAL       = "0000181a-0000-1000-8000-00805f9b34fb"
    NORDIC_UART         = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"  # Nordic UART / NUS
    NORDIC_UART_TX      = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
    NORDIC_UART_RX      = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"

    # OBD2 BLE (Vgate iCar Pro / some OBDII BLE adapters)
    OBD2_BLE_SERVICE    = "fff0"
    OBD2_BLE_WRITE_CHAR = "fff2"
    OBD2_BLE_NOTIFY_CHAR= "fff1"

    WELL_KNOWN = {
        SPP_UUID: "Serial Port Profile (SPP)",
        HFP_UUID: "Hands-Free Profile",
        A2DP_UUID: "Advanced Audio Distribution",
        HID_UUID: "Human Interface Device",
        GENERIC_ACCESS: "Generic Access",
        DEVICE_INFORMATION: "Device Information",
        BATTERY_SERVICE: "Battery Service",
        HEART_RATE: "Heart Rate",
        NORDIC_UART: "Nordic UART Service",
        OBD2_BLE_SERVICE: "OBD2 BLE Service",
    }

    @classmethod
    def identify(cls, uuid: str) -> str:
        return cls.WELL_KNOWN.get(uuid.lower(), "Unknown Profile")

    @classmethod
    def is_obd2_device(cls, name: str, uuids: list) -> bool:
        obd_keywords = ["obd", "elm", "obdii", "vgate", "veepeak", "carscanner", "torque"]
        name_lower = (name or "").lower()
        if any(k in name_lower for k in obd_keywords):
            return True
        obd_uuids = {cls.SPP_UUID, cls.OBD2_BLE_SERVICE, cls.NORDIC_UART}
        return bool(obd_uuids.intersection({u.lower() for u in uuids}))
