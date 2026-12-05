"""
Ollama / Qwen AI Client
- Primary: local Ollama (offline capable, qwen2.5:7b-instruct)
- Fallback: OpenAI-compatible API (requires key)
- Chat session management with full history
- Streaming support for real-time response
- All interactions logged via structured logger
"""
import json
import logging
import time
import threading
from typing import Optional, Generator, List

import requests

from config import Config

logger = logging.getLogger("bluetunth.ai.ollama")

# Discovery cache — shared across all OllamaClient instances
_discovered_host: Optional[str] = None
_discovery_lock = threading.Lock()
_discovery_in_progress = False


def _run_discovery_bg(model: str):
    """Background thread: run LAN/Tailscale discovery and cache result."""
    global _discovered_host, _discovery_in_progress
    try:
        from ai.ollama_discovery import discover_ollama
        host = discover_ollama(required_model=model)
        if host:
            with _discovery_lock:
                _discovered_host = host
            logger.info(f"Ollama auto-discovered: {host}")
    except Exception as e:
        logger.warning(f"Ollama discovery error: {e}")
    finally:
        _discovery_in_progress = False


class OllamaClient:
    """Direct HTTP client for Ollama API (no ollama package required)."""

    def __init__(self, host: str = None, model: str = None):
        self.model = model or Config.OLLAMA_MODEL
        self._configured_host = (host or Config.OLLAMA_HOST).rstrip("/")
        self._available: Optional[bool] = None
        self._last_check = 0.0

    @property
    def host(self) -> str:
        """Return active host: discovered > configured."""
        global _discovered_host
        with _discovery_lock:
            return (_discovered_host or self._configured_host).rstrip("/")

    def is_available(self, cache_secs: float = 30.0) -> bool:
        now = time.time()
        if now - self._last_check < cache_secs and self._available is not None:
            return self._available
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=3.0)
            self._available = r.status_code == 200
        except Exception:
            self._available = False
        self._last_check = now
        logger.debug(f"Ollama availability: {self._available} ({self.host})")

        # If unavailable, kick off background discovery
        if not self._available:
            global _discovery_in_progress
            with _discovery_lock:
                if not _discovery_in_progress:
                    _discovery_in_progress = True
                    t = threading.Thread(target=_run_discovery_bg,
                                        args=(self.model,), daemon=True)
                    t.start()
                    logger.info("Ollama unavailable — background LAN/Tailscale discovery started")

        return self._available

    def list_models(self) -> List[str]:
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=5.0)
            data = r.json()
            return [m["name"] for m in data.get("models", [])]
        except Exception as e:
            logger.warning(f"list_models error: {e}")
            return []

    def pull_model(self, model: str = None) -> bool:
        """Pull/download a model if not present."""
        model = model or self.model
        logger.info(f"Pulling model {model}...")
        try:
            r = requests.post(f"{self.host}/api/pull",
                              json={"name": model, "stream": False}, timeout=300)
            return r.status_code == 200
        except Exception as e:
            logger.error(f"pull_model error: {e}")
            return False

    def chat(self, messages: list, stream: bool = False,
             model: str = None, system: str = None, **kwargs) -> dict:
        """Send a chat request. Returns {content, model, done, ...}"""
        model = model or self.model
        payload = {
            "model": model,
            "messages": messages,
            "stream": stream,
            "options": {
                "temperature": kwargs.get("temperature", 0.7),
                "top_p": kwargs.get("top_p", 0.9),
                "num_predict": kwargs.get("max_tokens", 1024),
            }
        }
        if system:
            payload["system"] = system

        t0 = time.time()
        try:
            r = requests.post(f"{self.host}/api/chat", json=payload,
                              timeout=Config.OLLAMA_TIMEOUT, stream=stream)
            if stream:
                return {"stream": r, "model": model}
            data = r.json()
            elapsed = time.time() - t0
            content = data.get("message", {}).get("content", "")
            logger.info(f"Ollama chat OK ({elapsed:.1f}s, {len(content)} chars)",
                        extra={"ai_model": model, "ai_elapsed": elapsed,
                               "ai_tokens": data.get("eval_count", 0)})
            return {"content": content, "model": model, "done": True,
                    "elapsed": elapsed, "raw": data}
        except Exception as e:
            logger.error(f"Ollama chat error: {e}", extra={"ai_model": model})
            return {"content": None, "error": str(e), "done": False}

    def chat_stream(self, messages: list, model: str = None,
                    system: str = None, **kwargs) -> Generator[str, None, None]:
        """Yield content chunks from a streaming chat response."""
        model = model or self.model
        result = self.chat(messages, stream=True, model=model, system=system, **kwargs)
        if "error" in result:
            yield f"[ERROR] {result['error']}"
            return
        r = result["stream"]
        try:
            for line in r.iter_lines():
                if line:
                    chunk = json.loads(line)
                    token = chunk.get("message", {}).get("content", "")
                    if token:
                        yield token
                    if chunk.get("done"):
                        break
        except Exception as e:
            logger.error(f"Stream read error: {e}")
            yield f"[STREAM ERROR] {e}"

    def generate(self, prompt: str, system: str = None, **kwargs) -> str:
        """Simple generate (non-chat) endpoint."""
        payload = {"model": self.model, "prompt": prompt,
                   "stream": False, "system": system or ""}
        try:
            r = requests.post(f"{self.host}/api/generate", json=payload,
                              timeout=Config.OLLAMA_TIMEOUT)
            return r.json().get("response", "")
        except Exception as e:
            logger.error(f"Ollama generate error: {e}")
            return ""


class OpenAIFallback:
    """OpenAI-compatible fallback (also works with LM Studio, etc.)"""

    def __init__(self):
        self.api_key = Config.OPENAI_API_KEY
        self.base_url = Config.OPENAI_BASE_URL.rstrip("/")
        self.model = Config.OPENAI_MODEL

    def is_available(self) -> bool:
        return bool(self.api_key)

    def chat(self, messages: list, **kwargs) -> dict:
        if not self.api_key:
            return {"content": None, "error": "No OpenAI API key configured"}
        headers = {"Authorization": f"Bearer {self.api_key}",
                   "Content-Type": "application/json"}
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", 1024),
            "temperature": kwargs.get("temperature", 0.7),
        }
        try:
            r = requests.post(f"{self.base_url}/chat/completions",
                              json=payload, headers=headers, timeout=30.0)
            data = r.json()
            content = data["choices"][0]["message"]["content"]
            logger.info(f"OpenAI fallback OK ({len(content)} chars)")
            return {"content": content, "model": self.model, "done": True}
        except Exception as e:
            logger.error(f"OpenAI fallback error: {e}")
            return {"content": None, "error": str(e)}


# ─── Chat Session Manager ────────────────────────────────────────────────────

class ChatSession:
    """A single multi-turn conversation with history, logging, and fallback."""

    def __init__(self, session_id: str, system_prompt: str = None):
        self.session_id = session_id
        self.system_prompt = system_prompt or Config.OLLAMA_SYSTEM_PROMPT
        self.history: List[dict] = []
        self.created_at = time.time()
        self.last_active = time.time()
        self._ollama = OllamaClient()
        self._openai = OpenAIFallback()

    def _build_messages(self, user_msg: str) -> list:
        msgs = [{"role": "system", "content": self.system_prompt}]
        msgs.extend(self.history[-20:])  # last 20 turns context window
        msgs.append({"role": "user", "content": user_msg})
        return msgs

    def chat(self, user_msg: str, stream: bool = False, **kwargs):
        self.last_active = time.time()
        self.history.append({"role": "user", "content": user_msg})
        logger.info(f"[{self.session_id}] User: {user_msg[:120]}",
                    extra={"ai_session": self.session_id, "session": self.session_id})
        messages = self._build_messages(user_msg)
        # Try Ollama first
        if self._ollama.is_available():
            if stream:
                return self._stream_response(messages, **kwargs)
            result = self._ollama.chat(messages, system=None, **kwargs)
        else:
            logger.warning(f"Ollama unavailable, trying OpenAI fallback",
                           extra={"session": self.session_id})
            result = self._openai.chat(messages, **kwargs)

        content = result.get("content") or "[No response]"
        self.history.append({"role": "assistant", "content": content})
        logger.info(f"[{self.session_id}] AI: {content[:120]}",
                    extra={"ai_session": self.session_id, "ai_model": result.get("model"),
                           "session": self.session_id})
        return result

    def _stream_response(self, messages: list, **kwargs):
        """Returns a generator that also appends the full response to history."""
        full = []
        def gen():
            for token in self._ollama.chat_stream(messages, **kwargs):
                full.append(token)
                yield token
            assembled = "".join(full)
            self.history.append({"role": "assistant", "content": assembled})
            logger.info(f"[{self.session_id}] AI (stream): {assembled[:120]}",
                        extra={"ai_session": self.session_id, "session": self.session_id})
        return gen()

    def clear(self):
        self.history.clear()

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "history_length": len(self.history),
            "created_at": self.created_at,
            "last_active": self.last_active,
            "history": self.history,
        }


class ChatManager:
    """Global manager for all chat sessions."""
    def __init__(self):
        self._sessions: dict = {}
        self._lock = threading.Lock()

    def get_or_create(self, session_id: str, system_prompt: str = None) -> ChatSession:
        with self._lock:
            if session_id not in self._sessions:
                self._sessions[session_id] = ChatSession(session_id, system_prompt)
            return self._sessions[session_id]

    def get(self, session_id: str) -> Optional[ChatSession]:
        return self._sessions.get(session_id)

    def delete(self, session_id: str):
        with self._lock:
            self._sessions.pop(session_id, None)

    def list_sessions(self) -> list:
        return [{"session_id": sid, "history_length": s.history_length() if hasattr(s, 'history_length') else len(s.history),
                 "last_active": s.last_active}
                for sid, s in self._sessions.items()]

    def check_ollama(self) -> dict:
        client = OllamaClient()
        avail = client.is_available()
        models = client.list_models() if avail else []
        target_present = any(Config.OLLAMA_MODEL.split(":")[0] in m for m in models)
        with _discovery_lock:
            disc = _discovered_host
        return {
            "available": avail,
            "host": client.host,
            "configured_host": Config.OLLAMA_HOST,
            "discovered_host": disc,
            "model": Config.OLLAMA_MODEL,
            "model_present": target_present,
            "models": models,
            "openai_fallback": bool(Config.OPENAI_API_KEY),
            "discovery_active": _discovery_in_progress,
        }
