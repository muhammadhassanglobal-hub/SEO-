"""Central configuration and runtime switchable LLM provider settings."""

from __future__ import annotations

import os
from pathlib import Path
from threading import RLock
from typing import Dict, Literal, Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProviderType = Literal["gemini", "openai", "groq", "ollama"]

ROOT_DIR = Path(__file__).resolve().parents[2]
ENV_FILE_PATH = ROOT_DIR / ".env"


class Settings(BaseSettings):
    """Typed environment settings with thread-safe runtime LLM switching."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH) if ENV_FILE_PATH.exists() else ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = Field(default="Autonomous SEO AI Agent")
    app_env: str = Field(default="production")
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)
    timezone: str = Field(default="Asia/Karachi")
    secret_key: str = Field(default="change-me-in-production-64-char-secret")

    database_url: str = Field(default="sqlite:///./seo_agent.db")

    # Switchable Multi-Provider LLM Settings
    llm_provider: LLMProviderType = Field(default="gemini")
    llm_fallback_provider: Optional[LLMProviderType] = Field(default="openai")
    llm_temperature: float = Field(default=0.3, ge=0.0, le=1.5)

    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")

    openai_api_key: str = Field(default="")
    openai_model: str = Field(default="gpt-4o-mini")

    groq_api_key: str = Field(default="")
    groq_model: str = Field(default="llama-3.3-70b-versatile")

    ollama_base_url: str = Field(default="http://localhost:11434/v1")
    ollama_model: str = Field(default="llama3.1:8b")

    # External SEO & Google APIs
    google_service_account_json: str = Field(default="")
    pagespeed_api_key: str = Field(default="")
    youtube_api_key: str = Field(default="")
    serpapi_api_key: str = Field(default="")

    # Notifications & Outreach
    vapid_public_key: str = Field(default="")
    vapid_private_key: str = Field(default="")
    vapid_claims_email: str = Field(default="mailto:admin@example.com")

    smtp_host: str = Field(default="smtp.gmail.com")
    smtp_port: int = Field(default=587)
    smtp_username: str = Field(default="")
    smtp_password: str = Field(default="")
    alert_webhook_url: str = Field(default="")

    # Crawler safety defaults
    crawler_user_agent: str = Field(
        default="AutonomousSEOAgent/1.0 (+https://seo-agent.local/bot)"
    )
    crawler_max_pages: int = Field(default=25, ge=1, le=500)
    http_timeout_seconds: float = Field(default=25.0, ge=5.0, le=120.0)


class RuntimeLLMConfigStore:
    """Allows instant runtime switching between Gemini, OpenAI, Groq, and Ollama."""

    def __init__(self, base_settings: Settings) -> None:
        self._lock = RLock()
        self._settings = base_settings

    def get_state(self) -> Dict[str, object]:
        with self._lock:
            return {
                "active_provider": self._settings.llm_provider,
                "fallback_provider": self._settings.llm_fallback_provider,
                "temperature": self._settings.llm_temperature,
                "models": {
                    "gemini": self._settings.gemini_model,
                    "openai": self._settings.openai_model,
                    "groq": self._settings.groq_model,
                    "ollama": self._settings.ollama_model,
                },
                "configured_keys": {
                    "gemini": bool(self._settings.gemini_api_key),
                    "openai": bool(self._settings.openai_api_key),
                    "groq": bool(self._settings.groq_api_key),
                    "ollama": bool(self._settings.ollama_base_url),
                },
            }

    def switch_provider(
        self,
        provider: LLMProviderType,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        fallback_provider: Optional[LLMProviderType] = None,
        persist_to_env: bool = False,
    ) -> Dict[str, object]:
        with self._lock:
            self._settings.llm_provider = provider
            if fallback_provider is not None:
                self._settings.llm_fallback_provider = fallback_provider

            if provider == "gemini":
                if model:
                    self._settings.gemini_model = model
                if api_key:
                    self._settings.gemini_api_key = api_key
            elif provider == "openai":
                if model:
                    self._settings.openai_model = model
                if api_key:
                    self._settings.openai_api_key = api_key
            elif provider == "groq":
                if model:
                    self._settings.groq_model = model
                if api_key:
                    self._settings.groq_api_key = api_key
            elif provider == "ollama":
                if model:
                    self._settings.ollama_model = model
                if api_key:
                    self._settings.ollama_base_url = api_key

            if persist_to_env:
                self._persist_env_var("LLM_PROVIDER", provider)

            return self.get_state()

    @staticmethod
    def _persist_env_var(key: str, value: str) -> None:
        target = ENV_FILE_PATH
        lines: list[str] = []
        found = False
        if target.exists():
            for line in target.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith(f"{key}="):
                    lines.append(f'{key}="{value}"')
                    found = True
                else:
                    lines.append(line)
        if not found:
            lines.append(f'{key}="{value}"')
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")


settings = Settings()
runtime_llm_store = RuntimeLLMConfigStore(settings)
