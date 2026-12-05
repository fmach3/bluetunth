"""
Bluetooth Device Scanner using bleak (BLE) + pywin32 classic BT (Windows)
Supports both BLE (GATT) and Classic Bluetooth (SPP/RFCOMM)
"""
import asyncio
import logging
import platform
from typing import List, Dict, Optional
from bleak import BleakScanner, BleakClient
from bleak.backends.device import BLEDevice

logger = logging.getLogger("bluetunth.scanner")

class BluetoothScanner:
    def __init__(self):
        self._devices: Dict[str, dict] = {}

    async def scan_ble(self, timeout: float = 10.0) -> List[dict]:
        """Scan for BLE (Bluetooth Low Energy) devices."""
        logger.info(f"Starting BLE scan for {timeout}s...")
        found = []
        try:
            devices = await BleakScanner.discover(timeout=timeout, return_adv=True)
            for addr, (device, adv_data) in devices.items():
                entry = {
                    "address": device.address,
                    "name": device.name or "Unknown",
                    "rssi": adv_data.rssi,
                    "type": "BLE",
                    "manufacturer_data": {
                        str(k): list(v) for k, v in adv_data.manufacturer_data.items()
                    },
                    "service_uuids": list(adv_data.service_uuids),
                }
                self._devices[device.address] = entry
                found.append(entry)
        except Exception as e:
            logger.error(f"BLE scan error: {e}")
        logger.info(f"BLE scan found {len(found)} devices")
        return found

    async def scan_classic(self, timeout: float = 10.0) -> List[dict]:
        """Scan for Classic Bluetooth devices (Windows only via pybluez fallback)."""
        found = []
        if platform.system() != "Windows":
            logger.warning("Classic BT scan only supported on Windows in this build")
            return found
        try:
            import bluetooth as pybluez
            nearby = pybluez.discover_devices(duration=int(timeout), lookup_names=True, lookup_class=True)
            for addr, name, device_class in nearby:
                entry = {
                    "address": addr, "name": name or "Unknown",
                    "type": "Classic", "device_class": device_class, "rssi": None,
                    "service_uuids": []
                }
                self._devices[addr] = entry
                found.append(entry)
        except ImportError:
            logger.warning("pybluez not installed; classic BT scan unavailable")
        except Exception as e:
            logger.error(f"Classic BT scan error: {e}")
        return found

    def scan_ble_sync(self, timeout: float = 10.0) -> List[dict]:
        """Synchronous wrapper for BLE scan."""
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            return loop.run_until_complete(self.scan_ble(timeout))
        finally:
            loop.close()

    async def get_services(self, address: str) -> List[dict]:
        """Connect to a BLE device and enumerate its GATT services/characteristics."""
        services = []
        try:
            async with BleakClient(address, timeout=10.0) as client:
                for service in client.services:
                    svc = {"uuid": str(service.uuid), "description": service.description, "characteristics": []}
                    for char in service.characteristics:
                        svc["characteristics"].append({
                            "uuid": str(char.uuid), "description": char.description,
                            "properties": list(char.properties),
                            "handle": char.handle
                        })
                    services.append(svc)
        except Exception as e:
            logger.error(f"get_services error for {address}: {e}")
        return services

    def get_cached_devices(self) -> List[dict]:
        return list(self._devices.values())

    def clear_cache(self):
        self._devices.clear()
