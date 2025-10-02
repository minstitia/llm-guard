from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, status

from .config import Settings, get_settings
from .llm_client import LLMClient, fake_chat
from .llm_guard_setup import guard_input, guard_output, reset_guard_caches
from .models import BlockedResponse, ChatRequest, ChatResponse

logger = logging.getLogger("llm_guard_demo")

app = FastAPI(title="LLM 가드 데모")


async def get_llm(settings: Settings = Depends(get_settings)):
    """OpenAI 클라이언트를 반환하고, 키가 없으면 모의 모드로 전환합니다."""
    use_mock = os.getenv("MOCK_OPENAI", "0") == "1"

    if use_mock:
        return None

    client = getattr(app.state, "llm_client", None)
    if client is None:
        try:
            client = LLMClient()
            app.state.llm_client = client
        except RuntimeError as exc:  # OPENAI_API_KEY가 없을 때 발생
            logger.warning("%s. MOCK_OPENAI=1로 모의 클라이언트를 사용합니다.", exc)
            os.environ["MOCK_OPENAI"] = "1"
            return None
    return client


@app.on_event("startup")
async def warmup_models() -> None:
    reset_guard_caches()
    guard_input("warmup")
    guard_output("warmup", "warmup")


@app.post(
    "/chat",
    response_model=ChatResponse,
    responses={
        status.HTTP_400_BAD_REQUEST: {"model": BlockedResponse},
        status.HTTP_200_OK: {"model": BlockedResponse},
    },
)
async def chat(payload: ChatRequest, llm: LLMClient | None = Depends(get_llm)):
    conversation = [message.model_dump() for message in payload.conversation]
    user_message = conversation[-1]["content"]

    # llm-guard: 모델 호출 전에 사용자 메시지를 검사합니다.
    ok, sanitized, issues = guard_input(user_message)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"type": "input_blocked", "issues": issues},
        )

    messages_for_model = [*conversation[:-1], {"role": "user", "content": sanitized}]

    if llm is None:
        reply = await fake_chat(messages_for_model)
        usage: dict[str, int] | None = None
    else:
        reply = await llm.chat(messages_for_model)
        usage = {"prompt_tokens": 0, "completion_tokens": 0}

    # llm-guard: 모델 응답을 검사하여 민감하거나 유해한 내용을 차단합니다.
    ok_output, safe_reply, out_issues = guard_output(sanitized, reply)
    if not ok_output:
        raise HTTPException(
            status_code=status.HTTP_200_OK,
            detail={"type": "output_blocked", "issues": out_issues},
        )

    return ChatResponse(reply=safe_reply, usage=usage, issues=out_issues if out_issues else None)


@app.get("/healthz")
async def health() -> dict[str, Any]:
    return {"status": "ok"}
