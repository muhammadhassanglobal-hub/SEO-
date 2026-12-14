"""Hot-Switchable Multi-Provider LLM Router (Gemini, OpenAI, Groq, Local Ollama)."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import LLMProviderType, runtime_llm_store, settings

logger = logging.getLogger("seo_agent.llm")


class MultiProviderLLMRouter:
    """Routes prompts dynamically across Gemini, OpenAI, Groq, and Ollama with auto-fallback."""

    def get_active_config(self) -> Dict[str, Any]:
        return runtime_llm_store.get_state()

    def switch_provider(
        self,
        provider: LLMProviderType,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        fallback_provider: Optional[LLMProviderType] = None,
        persist_to_env: bool = False,
    ) -> Dict[str, Any]:
        return runtime_llm_store.switch_provider(
            provider=provider,
            model=model,
            api_key=api_key,
            fallback_provider=fallback_provider,
            persist_to_env=persist_to_env,
        )

    def _provider_chain(self) -> List[LLMProviderType]:
        chain: List[LLMProviderType] = [settings.llm_provider]
        if settings.llm_fallback_provider and settings.llm_fallback_provider not in chain:
            chain.append(settings.llm_fallback_provider)
        for candidate in ("gemini", "openai", "groq", "ollama"):
            if candidate not in chain and self._is_provider_ready(candidate):
                chain.append(candidate)  # type: ignore[arg-type]
        return chain

    @staticmethod
    def _is_provider_ready(provider: str) -> bool:
        if provider == "gemini":
            return bool(settings.gemini_api_key.strip())
        if provider == "openai":
            return bool(settings.openai_api_key.strip())
        if provider == "groq":
            return bool(settings.groq_api_key.strip())
        if provider == "ollama":
            return bool(settings.ollama_base_url.strip())
        return False

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4), reraise=True)
    async def _call_gemini(
        self, system_prompt: str, user_prompt: str, temperature: float, json_mode: bool
    ) -> str:
        if not settings.gemini_api_key.strip():
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.gemini_model}:generateContent"
        )
        generation_config: Dict[str, Any] = {"temperature": temperature}
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                endpoint,
                params={"key": settings.gemini_api_key},
                json=payload,
            )
            resp.raise_for_status()
            body = resp.json()
            candidates = body.get("candidates", [])
            if not candidates:
                raise RuntimeError(f"Empty Gemini response: {body}")
            parts = candidates[0].get("content", {}).get("parts", [])
            return "".join(str(p.get("text", "")) for p in parts).strip()

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4), reraise=True)
    async def _call_openai_compatible(
        self,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        json_mode: bool,
    ) -> str:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        payload: Dict[str, Any] = {
            "model": model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        async with httpx.AsyncClient(timeout=60.0, headers=headers) as client:
            resp = await client.post(f"{base_url.rstrip('/')}/chat/completions", json=payload)
            resp.raise_for_status()
            data = resp.json()
            return str(data["choices"][0]["message"]["content"]).strip()

    async def _invoke_provider(
        self,
        provider: LLMProviderType,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        json_mode: bool,
    ) -> str:
        if provider == "gemini":
            return await self._call_gemini(system_prompt, user_prompt, temperature, json_mode)
        if provider == "openai":
            if not settings.openai_api_key.strip():
                raise RuntimeError("OPENAI_API_KEY is not configured.")
            return await self._call_openai_compatible(
                "https://api.openai.com/v1",
                settings.openai_api_key,
                settings.openai_model,
                system_prompt,
                user_prompt,
                temperature,
                json_mode,
            )
        if provider == "groq":
            if not settings.groq_api_key.strip():
                raise RuntimeError("GROQ_API_KEY is not configured.")
            return await self._call_openai_compatible(
                "https://api.groq.com/openai/v1",
                settings.groq_api_key,
                settings.groq_model,
                system_prompt,
                user_prompt,
                temperature,
                json_mode,
            )
        if provider == "ollama":
            return await self._call_openai_compatible(
                settings.ollama_base_url,
                "ollama",
                settings.ollama_model,
                system_prompt,
                user_prompt,
                temperature,
                json_mode,
            )
        raise ValueError(f"Unknown LLM provider: {provider}")

    async def generate_text(
        self,
        user_prompt: str,
        system_prompt: str = "You are a Principal Technical & Content SEO Strategist.",
        temperature: Optional[float] = None,
        fallback_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        temp = settings.llm_temperature if temperature is None else temperature
        errors: List[str] = []

        for provider in self._provider_chain():
            if provider != "ollama" and not self._is_provider_ready(provider):
                continue
            try:
                text = await self._invoke_provider(
                    provider=provider,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temp,
                    json_mode=False,
                )
                if text:
                    return {"text": text, "provider_used": provider, "fallback_mode": False}
            except Exception as exc:
                err_msg = f"{provider}: {exc}"
                logger.warning("LLM provider failed (%s), attempting next in chain.", err_msg)
                errors.append(err_msg)

        if fallback_text is not None:
            return {
                "text": fallback_text,
                "provider_used": "deterministic_seo_engine",
                "fallback_mode": True,
                "errors": errors,
            }
        raise RuntimeError(
            "All configured LLM providers failed or lack API keys. "
            f"Configure GEMINI_API_KEY, OPENAI_API_KEY, GROQ_API_KEY, or run Ollama. Errors: {errors}"
        )

    async def generate_json(
        self,
        user_prompt: str,
        system_prompt: str = "You are an Autonomous SEO Systems AI. Output strictly valid JSON.",
        temperature: Optional[float] = None,
        fallback_json: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        temp = settings.llm_temperature if temperature is None else temperature
        errors: List[str] = []

        for provider in self._provider_chain():
            if provider != "ollama" and not self._is_provider_ready(provider):
                continue
            try:
                raw = await self._invoke_provider(
                    provider=provider,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temp,
                    json_mode=True,
                )
                parsed = self._extract_json(raw)
                return {"data": parsed, "provider_used": provider, "fallback_mode": False}
            except Exception as exc:
                errors.append(f"{provider}: {exc}")
                logger.warning("JSON generation failed on %s: %s", provider, exc)

        if fallback_json is not None:
            return {
                "data": fallback_json,
                "provider_used": "deterministic_seo_engine",
                "fallback_mode": True,
                "errors": errors,
            }
        raise RuntimeError(f"Failed to generate structured JSON across providers: {errors}")

    @staticmethod
    def _extract_json(raw_text: str) -> Dict[str, Any]:
        cleaned = raw_text.strip()
        fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
        if fence_match:
            cleaned = fence_match.group(1)
        else:
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                cleaned = cleaned[start : end + 1]
        obj = json.loads(cleaned)
        if not isinstance(obj, dict):
            raise ValueError("Expected JSON object at root.")
        return obj


llm_router = MultiProviderLLMRouter()
