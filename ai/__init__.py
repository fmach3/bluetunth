# ai/__init__.py
from .ollama_client import OllamaClient, ChatManager, ChatSession
from .voice import VoiceEngine, get_voice_engine

chat_manager = ChatManager()
__all__ = ["OllamaClient", "ChatManager", "ChatSession", "VoiceEngine", "get_voice_engine", "chat_manager"]
