import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "bluetunth-dev-key-change-in-prod")
    DEBUG = os.getenv("DEBUG", "false").lower() == "true"
    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = int(os.getenv("PORT", 5000))

    # Bluetooth scan timeout in seconds
    BT_SCAN_TIMEOUT = float(os.getenv("BT_SCAN_TIMEOUT", 10.0))

    # OBD2 defaults
    OBD2_RESPONSE_TIMEOUT = float(os.getenv("OBD2_RESPONSE_TIMEOUT", 5.0))
    OBD2_BAUD_RATE = int(os.getenv("OBD2_BAUD_RATE", 38400))

    # MCP server name
    MCP_SERVER_NAME = os.getenv("MCP_SERVER_NAME", "bluetunth-mcp")
    MCP_SERVER_VERSION = os.getenv("MCP_SERVER_VERSION", "1.1.0")

    # Logging
    LOG_LEVEL = os.getenv("LOG_LEVEL", "DEBUG")
    LOG_DIR = os.getenv("LOG_DIR", os.path.join(os.path.dirname(__file__), "logs"))
    LOG_MAX_BYTES = int(os.getenv("LOG_MAX_BYTES", 5 * 1024 * 1024))   # 5MB per file
    LOG_BACKUP_COUNT = int(os.getenv("LOG_BACKUP_COUNT", 10))           # keep 10 rotations
    LOG_DB_PATH = os.getenv("LOG_DB_PATH", os.path.join(os.path.dirname(__file__), "logs", "bluetunth.db"))

    # ── Ollama / AI ──────────────────────────────────────────────────────────
    OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct")
    OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", 90.0))
    OLLAMA_SYSTEM_PROMPT = os.getenv("OLLAMA_SYSTEM_PROMPT",
        "You are BlueTunth AI, an expert automotive diagnostic assistant and Bluetooth/OBD2 developer. "
        "You specialize in OBD2 Mode 01–0A diagnostics, interpreting live sensor data (fuel trims, O2 sensors, "
        "MAF, MAP, coolant temps, timing advance), diagnosing DTCs, and guiding repair workflows for vehicles "
        "including Toyota, Audi/VW, Honda, Ford, and GM. "
        "When analyzing sensor data, always reference specific values and normal operating ranges. "
        "For fault codes, provide root-cause analysis and ordered diagnostic steps with expected test values. "
        "Be concise, technical, and actionable. Flag safety-critical conditions immediately."
    )

    # OpenAI — supercharges diagnostic intelligence when provided
    # Use gpt-4o for best automotive reasoning, gpt-4o-mini for faster/cheaper responses
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")  # override with gpt-4o for best results

    # ── Speech / Voice ───────────────────────────────────────────────────────
    STT_ENGINE = os.getenv("STT_ENGINE", "whisper")          # whisper | browser
    STT_MODEL_SIZE = os.getenv("STT_MODEL_SIZE", "base")     # tiny|base|small|medium|large
    STT_DEVICE = os.getenv("STT_DEVICE", "cpu")              # cpu | cuda
    STT_LANGUAGE = os.getenv("STT_LANGUAGE", "en")
    STT_AUDIO_DIR = os.path.join(os.path.dirname(__file__), "logs", "audio")

    TTS_ENGINE = os.getenv("TTS_ENGINE", "pyttsx3")          # pyttsx3 | edge-tts | browser
    TTS_VOICE = os.getenv("TTS_VOICE", "")                   # empty = default voice
    TTS_RATE = int(os.getenv("TTS_RATE", 175))               # words per minute
    TTS_VOLUME = float(os.getenv("TTS_VOLUME", 0.95))
    EDGE_TTS_VOICE = os.getenv("EDGE_TTS_VOICE", "en-US-GuyNeural")

    # ── Puppet / Remote Control ──────────────────────────────────────────────
    PUPPET_ENABLED = os.getenv("PUPPET_ENABLED", "false").lower() == "true"
    PUPPET_TOKEN = os.getenv("PUPPET_TOKEN", "bluetunth-puppet-dev")  # set in .env for security
    PUPPET_ALLOW_EVAL = os.getenv("PUPPET_ALLOW_EVAL", "false").lower() == "true"
