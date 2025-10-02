from __future__ import annotations

from typing import Iterable

from openai import AsyncOpenAI

from .config import get_settings


class LLMClient:
    def __init__(self) -> None:
        settings = get_settings()
        if not settings.openai_api_key:
            raise RuntimeError(
                "OPENAI_API_KEY 환경 변수가 설정되지 않았습니다. "
                "테스트 모드에서는 MOCK_OPENAI=1로 대체 응답을 사용할 수 있습니다."
            )

        self._client = AsyncOpenAI(api_key=settings.openai_api_key)
        self._model = settings.openai_model

    async def chat(self, messages: Iterable[dict[str, str]]) -> str:
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=list(messages),
        )
        return response.choices[0].message.content or ""


async def fake_chat(messages: Iterable[dict[str, str]]) -> str:
    last = list(messages)[-1]["content"] if messages else ""
    return "[MOCKED RESPONSE] " + last[::-1]

