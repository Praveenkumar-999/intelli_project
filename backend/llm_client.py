import json
import logging
from typing import Optional, Type, TypeVar

from pydantic import BaseModel

from backend.config import settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class LLMClient:
    """Wrapper around Google GenAI SDK with deterministic fallback when API key is absent."""

    def __init__(self):
        self._client = None
        if settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip() and "your_gemini" not in settings.GEMINI_API_KEY:
            try:
                from google import genai
                self._client = genai.Client(api_key=settings.GEMINI_API_KEY.strip())
            except Exception as exc:
                logger.warning("Failed to initialize Gemini client: %s", exc)
                self._client = None

    @property
    def is_live(self) -> bool:
        return self._client is not None

    def generate_text(self, prompt: str, system_instruction: Optional[str] = None) -> Optional[str]:
        if not self._client:
            return None
        try:
            from google.genai import types

            config = types.GenerateContentConfig(
                temperature=0.2,
                system_instruction=system_instruction,
            )
            response = self._client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=prompt,
                config=config,
            )
            return response.text
        except Exception as exc:
            logger.warning("Gemini text generation failed: %s", exc)
            return None

    def generate_structured(
        self,
        prompt: str,
        schema: Type[T],
        system_instruction: Optional[str] = None,
    ) -> Optional[T]:
        if not self._client:
            return None
        try:
            from google.genai import types

            config = types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
                response_schema=schema,
                system_instruction=system_instruction,
            )
            response = self._client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=prompt,
                config=config,
            )
            raw_text = response.text
            if not raw_text:
                return None
            data = json.loads(raw_text)
            return schema.model_validate(data)
        except Exception as exc:
            logger.warning("Gemini structured generation failed: %s", exc)
            return None


llm_client = LLMClient()
