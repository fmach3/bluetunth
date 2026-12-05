"""
Ollama Network Discovery
Scans LAN and Tailscale networks to find an Ollama instance with the required model.
Runs parallel socket probes — very fast (200ms timeout per host, all concurrent).
"""
import socket
import threading
import logging
import time
import requests
from typing import Optional, List, Tuple

logger = logging.getLogger("bluetunth.ai.discovery")

OLLAMA_PORT = 11434
PROBE_TIMEOUT = 0.4   # seconds per host TCP probe
API_TIMEOUT  = 2.0    # seconds for HTTP model check
MAX_THREADS  = 64


def _tcp_probe(host: str, port: int = OLLAMA_PORT) -> bool:
    """Return True if host:port accepts a TCP connection."""
    try:
        with socket.create_connection((host, port), timeout=PROBE_TIMEOUT):
            return True
    except Exception:
        return False


def _get_local_subnets() -> List[str]:
    """Return list of /24 subnet prefixes for all local non-loopback IPs."""
    subnets = set()
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None):
            ip = info[4][0]
            if ip.startswith("127.") or ":" in ip:
                continue
            parts = ip.split(".")
            if len(parts) == 4:
                subnets.add(".".join(parts[:3]))
    except Exception:
        pass
    # Always add common LAN ranges
    for prefix in ("192.168.1", "192.168.0", "10.0.0", "10.0.1"):
        subnets.add(prefix)
    return list(subnets)


def _get_tailscale_peers() -> List[str]:
    """Return Tailscale IP candidates (100.64.0.0/10 range)."""
    candidates = []
    # Try parsing tailscale status
    try:
        import subprocess
        result = subprocess.run(
            ["tailscale", "status", "--json"],
            capture_output=True, text=True, timeout=3
        )
        if result.returncode == 0:
            import json
            data = json.loads(result.stdout)
            peers = data.get("Peer", {})
            for peer in peers.values():
                for ip in peer.get("TailscaleIPs", []):
                    if ":" not in ip:  # IPv4 only
                        candidates.append(ip)
    except Exception:
        pass
    # Fallback: scan 100.x.x.x range for common Tailscale peers
    # (only scan if no tailscale command found)
    if not candidates:
        for b in range(64, 128):
            for c in range(0, 5):
                candidates.append(f"100.{b}.{c}.1")
                candidates.append(f"100.{b}.{c}.2")
    return candidates


def _check_model(host: str, model: str) -> bool:
    """Return True if Ollama at host has the required model available."""
    try:
        base = model.split(":")[0].lower()
        r = requests.get(f"http://{host}:{OLLAMA_PORT}/api/tags", timeout=API_TIMEOUT)
        if r.status_code != 200:
            return False
        models = [m["name"].lower() for m in r.json().get("models", [])]
        return any(base in m for m in models)
    except Exception:
        return False


def discover_ollama(required_model: str = None, quick: bool = False) -> Optional[str]:
    """
    Scan LAN + Tailscale for an Ollama instance.
    If required_model is set, only return hosts that have that model.
    Returns "http://host:port" or None.
    
    quick=True skips Tailscale scan (faster for inline use).
    """
    t0 = time.time()
    found: List[str] = []
    lock = threading.Lock()

    def probe_and_check(host: str):
        if not _tcp_probe(host):
            return
        if required_model and not _check_model(host, required_model):
            logger.debug(f"Ollama found at {host} but missing model {required_model}")
            return
        with lock:
            found.append(host)

    # Build candidate list
    candidates = set()
    for prefix in _get_local_subnets():
        for i in range(1, 255):
            candidates.add(f"{prefix}.{i}")
    if not quick:
        for ts_ip in _get_tailscale_peers():
            candidates.add(ts_ip)

    logger.info(f"Ollama discovery: scanning {len(candidates)} hosts for model={required_model}")

    threads = []
    sem = threading.Semaphore(MAX_THREADS)

    def worker(host):
        with sem:
            probe_and_check(host)

    for host in candidates:
        t = threading.Thread(target=worker, args=(host,), daemon=True)
        threads.append(t)
        t.start()

    for t in threads:
        t.join(timeout=PROBE_TIMEOUT + API_TIMEOUT + 0.5)

    elapsed = time.time() - t0
    if found:
        best = found[0]
        logger.info(f"Ollama discovery found {len(found)} host(s) in {elapsed:.1f}s: {found}")
        return f"http://{best}:{OLLAMA_PORT}"
    else:
        logger.warning(f"Ollama discovery: no hosts found in {elapsed:.1f}s")
        return None
