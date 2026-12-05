"""
BlueTunth Voice Engine
──────────────────────
STT: faster-whisper (offline, local) + Web Speech API fallback (browser)
TTS: pyttsx3 (offline system voices) + edge-tts (high quality, async)

Audio recordings are saved to logs/audio/ for offline review/debugging.
"""
import io
import logging
import os
import tempfile
import threading
import time
import wave
from typing import Optional

logger = logging.getLogger("bluetunth.ai.voice")

from config import Config

# ─── STT ─────────────────────────────────────────────────────────────────────

class WhisperSTT:
    """Offline speech-to-text via faster-whisper."""

    def __init__(self):
        self._model = None
        self._model_lock = threading.Lock()
        self._loaded = False

    def _load(self):
        if self._loaded:
            return True
        with self._model_lock:
            if self._loaded:
                return True
            try:
                from faster_whisper import WhisperModel
                logger.info(f"Loading Whisper model '{Config.STT_MODEL_SIZE}' on {Config.STT_DEVICE}...")
                self._model = WhisperModel(
                    Config.STT_MODEL_SIZE,
                    device=Config.STT_DEVICE,
                    compute_type="int8" if Config.STT_DEVICE == "cpu" else "float16"
                )
                self._loaded = True
                logger.info("Whisper model loaded OK")
                return True
            except ImportError:
                logger.warning("faster-whisper not installed; STT unavailable")
                return False
            except Exception as e:
                logger.error(f"Whisper load error: {e}")
                return False

    def transcribe_file(self, audio_path: str) -> dict:
        """Transcribe an audio file. Returns {text, language, segments, duration}."""
        if not self._load():
            return {"text": "", "error": "Whisper not available"}
        t0 = time.time()
        try:
            segments, info = self._model.transcribe(
                audio_path,
                language=Config.STT_LANGUAGE if Config.STT_LANGUAGE != "auto" else None,
                beam_size=5
            )
            text = " ".join(s.text.strip() for s in segments)
            elapsed = time.time() - t0
            logger.info(f"STT transcribed: '{text[:80]}' ({elapsed:.1f}s)",
                        extra={"voice_stt": text[:80], "voice_duration": elapsed})
            return {
                "text": text.strip(),
                "language": info.language,
                "duration": info.duration,
                "elapsed": elapsed,
                "audio_path": audio_path,
            }
        except Exception as e:
            logger.error(f"Transcribe error: {e}")
            return {"text": "", "error": str(e)}

    def transcribe_bytes(self, audio_bytes: bytes, fmt: str = "wav") -> dict:
        """Transcribe raw audio bytes (saved to temp file first)."""
        os.makedirs(Config.STT_AUDIO_DIR, exist_ok=True)
        ts = int(time.time())
        path = os.path.join(Config.STT_AUDIO_DIR, f"stt_{ts}.{fmt}")
        with open(path, "wb") as f:
            f.write(audio_bytes)
        logger.debug(f"STT audio saved: {path}")
        return self.transcribe_file(path)

    def is_available(self) -> bool:
        try:
            import faster_whisper
            return True
        except ImportError:
            return False


# ─── TTS ─────────────────────────────────────────────────────────────────────

class Pyttsx3TTS:
    """Offline TTS via pyttsx3 (uses Windows SAPI / Linux espeak)."""

    def __init__(self):
        self._engine = None
        self._lock = threading.Lock()

    def _get_engine(self):
        if self._engine is None:
            import pyttsx3
            self._engine = pyttsx3.init()
            self._engine.setProperty("rate", Config.TTS_RATE)
            self._engine.setProperty("volume", Config.TTS_VOLUME)
            if Config.TTS_VOICE:
                self._engine.setProperty("voice", Config.TTS_VOICE)
        return self._engine

    def speak(self, text: str):
        """Speak text aloud (blocking)."""
        with self._lock:
            try:
                eng = self._get_engine()
                logger.info(f"TTS speak: '{text[:60]}'", extra={"voice_tts": text[:60]})
                eng.say(text)
                eng.runAndWait()
            except Exception as e:
                logger.error(f"pyttsx3 speak error: {e}")

    def speak_async(self, text: str):
        """Non-blocking speak in background thread."""
        t = threading.Thread(target=self.speak, args=(text,), daemon=True)
        t.start()

    def save_to_file(self, text: str, path: str) -> bool:
        """Save TTS audio to a WAV file."""
        with self._lock:
            try:
                eng = self._get_engine()
                eng.save_to_file(text, path)
                eng.runAndWait()
                return True
            except Exception as e:
                logger.error(f"TTS save error: {e}")
                return False

    def list_voices(self) -> list:
        try:
            eng = self._get_engine()
            return [{"id": v.id, "name": v.name} for v in eng.getProperty("voices")]
        except Exception:
            return []

    def is_available(self) -> bool:
        try:
            import pyttsx3
            return True
        except ImportError:
            return False


class EdgeTTS:
    """High-quality neural TTS via Microsoft Edge TTS (requires internet)."""

    def __init__(self):
        self.voice = Config.EDGE_TTS_VOICE

    async def speak_async_coro(self, text: str) -> bytes:
        """Returns MP3 audio bytes."""
        import edge_tts
        communicate = edge_tts.Communicate(text, self.voice)
        buf = io.BytesIO()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                buf.write(chunk["data"])
        return buf.getvalue()

    def speak_to_bytes(self, text: str) -> Optional[bytes]:
        import asyncio
        try:
            loop = asyncio.new_event_loop()
            return loop.run_until_complete(self.speak_async_coro(text))
        except Exception as e:
            logger.error(f"EdgeTTS error: {e}")
            return None
        finally:
            loop.close()

    def is_available(self) -> bool:
        try:
            import edge_tts
            return True
        except ImportError:
            return False


# ─── Voice Engine (unified API) ──────────────────────────────────────────────

class VoiceEngine:
    """Unified voice engine: auto-selects best available STT/TTS."""

    def __init__(self):
        self.stt = WhisperSTT()
        self.tts_local = Pyttsx3TTS()
        self.tts_edge = EdgeTTS()

    def transcribe(self, audio_bytes: bytes, fmt: str = "wav") -> dict:
        """Transcribe audio bytes to text."""
        return self.stt.transcribe_bytes(audio_bytes, fmt)

    def transcribe_file(self, path: str) -> dict:
        return self.stt.transcribe_file(path)

    def speak(self, text: str, engine: str = None, async_mode: bool = False) -> Optional[bytes]:
        """
        Speak text using specified engine.
        engine: 'pyttsx3' | 'edge-tts' | None (auto)
        Returns MP3 bytes for edge-tts (browser plays them).
        For pyttsx3: plays locally and blocks until done (so 204 response means speech finished).
        async_mode is ignored for pyttsx3 — always blocking so the caller knows when done.
        """
        eng = engine or Config.TTS_ENGINE
        if eng == "edge-tts" and self.tts_edge.is_available():
            mp3 = self.tts_edge.speak_to_bytes(text)
            logger.info(f"TTS edge-tts: '{text[:60]}'")
            return mp3
        elif self.tts_local.is_available():
            # Always blocking — the HTTP response arrives only after speech finishes,
            # so the browser knows when to resume the VAD loop.
            self.tts_local.speak(text)
            return None
        else:
            logger.warning("No TTS engine available")
            return None

    def status(self) -> dict:
        return {
            "stt": {
                "whisper_available": self.stt.is_available(),
                "model_size": Config.STT_MODEL_SIZE,
                "device": Config.STT_DEVICE,
                "loaded": self.stt._loaded,
            },
            "tts": {
                "pyttsx3_available": self.tts_local.is_available(),
                "edge_tts_available": self.tts_edge.is_available(),
                "active_engine": Config.TTS_ENGINE,
                "rate": Config.TTS_RATE,
                "edge_voice": Config.EDGE_TTS_VOICE,
            }
        }


# ─── Singleton ───────────────────────────────────────────────────────────────
_voice_engine: Optional[VoiceEngine] = None

def get_voice_engine() -> VoiceEngine:
    global _voice_engine
    if _voice_engine is None:
        _voice_engine = VoiceEngine()
    return _voice_engine
