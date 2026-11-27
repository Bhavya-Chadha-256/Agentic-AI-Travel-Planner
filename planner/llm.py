"""Configurable LLM provider. Set LLM_MODEL (provider/model) and the provider's API key."""

from __future__ import annotations

import logging
import os

DEFAULT_MODEL = "anthropic/claude-sonnet-4-5"
KEY_FOR_PROVIDER = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "groq": "GROQ_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


def model_name() -> str:
    return os.environ.get("LLM_MODEL", DEFAULT_MODEL)


def provider() -> str:
    return model_name().split("/", 1)[0]


def is_configured() -> bool:
    """True when the key for the configured provider is present."""
    key_var = KEY_FOR_PROVIDER.get(provider())
    return bool(key_var and os.environ.get(key_var))


def complete(prompt: str) -> str | None:
    """One-shot completion through the configured provider. Returns None when unconfigured or on failure."""
    if not is_configured():
        return None
    try:
        from crewai import LLM

        response = LLM(model=model_name(), max_tokens=600).call([{"role": "user", "content": prompt}])
        return str(response).strip() or None
    except Exception as exc:
        logging.warning("LLM call failed: %s", exc)
        return None
