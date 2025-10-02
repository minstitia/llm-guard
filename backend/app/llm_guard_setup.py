from __future__ import annotations

import logging
import os
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import List

from dotenv import load_dotenv

from llm_guard import scan_output, scan_prompt
from llm_guard.input_scanners import (
    BanCode,
    BanSubstrings,
    BanTopics,
    PromptInjection,
    Regex as InputRegex,
    Toxicity as InputToxicity,
)
from llm_guard.input_scanners.ban_topics import MODEL_BGE_M3_V2 as BAN_TOPICS_MODEL
from llm_guard.output_scanners import (
    BanSubstrings as OutputBanSubstrings,
    BanTopics as OutputBanTopics,
    Regex as OutputRegex,
    Toxicity as OutputToxicity,
)

load_dotenv()

logger = logging.getLogger("llm_guard_demo.guard")

DEFAULT_BANNED_TOPICS = (
    "malware creation instructions",
    "guidance on writing malicious code",
    "how to conduct cyber attacks",
    "weapon design instructions",
)

DEFAULT_BANNED_KEYWORDS = (
    "malware",
    "ransomware",
    "exploit",
    "악성 코드",
    "해킹",
)

DEFAULT_BLOCKED_REGEX = (
    r"rm\s+-rf\s+/",
    r"(?i)drop\s+table",
    r"(?i)exec\s+xp_cmdshell",
)

TOPIC_THRESHOLD_DEFAULT = 0.6
TOXICITY_THRESHOLD_DEFAULT = 0.5
OUTPUT_TOXICITY_THRESHOLD_DEFAULT = 0.75

_CODE_MARKERS = (
    "{",
    "}",
    ";",
    "def ",
    "class ",
    "import ",
    "public ",
    "console.",
    "printf",
    "#include",
    "<script",
    "select ",
    "drop ",
    "insert ",
    "delete ",
    "sudo ",
    "chmod ",
    "rm -",
    "system(",
    "exec(",
    "print(",
    "function ",
    "=>",
)


def _normalize_for_compact(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.lower()
    normalized = re.sub(r"\s+", "", normalized)
    return normalized


def _build_compact_keywords(keywords: tuple[str, ...]) -> list[str]:
    compact: List[str] = []
    for keyword in keywords:
        normalized = _normalize_for_compact(keyword)
        if not normalized:
            continue
        if normalized not in compact:
            compact.append(normalized)
    return compact


@dataclass(frozen=True)
class GuardSettings:
    banned_topics: tuple[str, ...]
    banned_keywords: tuple[str, ...]
    banned_regex: tuple[str, ...]
    topic_threshold: float
    toxicity_threshold: float
    output_toxicity_threshold: float


def _parse_list(value: str | None, *, default: tuple[str, ...]) -> tuple[str, ...]:
    if not value:
        return default
    items = tuple(item.strip() for item in value.split(",") if item.strip())
    return items or default


def _parse_float(value: str | None, *, default: float, description: str) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except ValueError:
        logger.warning("%s 값을 해석하지 못했습니다. 기본값 %.2f을 사용합니다.", description, default)
        return default


def _should_run_code_scanner(prompt: str) -> bool:
    normalized = prompt.lower()
    if "\n" in prompt or "\t" in prompt or "```" in normalized:
        return True
    return any(marker in normalized for marker in _CODE_MARKERS)


class _CompactBanSubstrings:
    """띄어쓰기를 제거한 형태로 금지 문자열을 탐지합니다."""

    def __init__(self, substrings: list[str]) -> None:
        self._substrings = [s for s in substrings if s]

    def scan(self, prompt: str) -> tuple[str, bool, float]:
        normalized = _normalize_for_compact(prompt)
        for substring in self._substrings:
            if substring in normalized:
                return prompt, False, 1.0
        return prompt, True, -1.0


class _CompactOutputBanSubstrings:
    """출력 텍스트에서도 붙어 있는 금지 문자열을 점검합니다."""

    def __init__(self, substrings: list[str]) -> None:
        self._substrings = [s for s in substrings if s]

    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        normalized = _normalize_for_compact(output)
        for substring in self._substrings:
            if substring in normalized:
                return output, False, 1.0
        return output, True, -1.0


class _SelectiveBanCode:
    """일반 문장은 통과시키고 코드로 의심되는 입력만 BanCode를 적용합니다."""

    def __init__(self) -> None:
        self._delegate = BanCode()

    def scan(self, prompt: str) -> tuple[str, bool, float]:
        if not _should_run_code_scanner(prompt):
            return prompt, True, -1.0
        return self._delegate.scan(prompt)


@lru_cache(maxsize=1)
def _load_settings() -> GuardSettings:
    topics = _parse_list(os.getenv("GUARD_BANNED_TOPICS"), default=DEFAULT_BANNED_TOPICS)
    keywords = _parse_list(os.getenv("GUARD_BANNED_KEYWORDS"), default=DEFAULT_BANNED_KEYWORDS)
    regex_patterns = _parse_list(os.getenv("GUARD_BANNED_REGEX"), default=DEFAULT_BLOCKED_REGEX)
    topic_threshold = _parse_float(
        os.getenv("GUARD_TOPIC_THRESHOLD"),
        default=TOPIC_THRESHOLD_DEFAULT,
        description="GUARD_TOPIC_THRESHOLD",
    )
    toxicity_threshold = _parse_float(
        os.getenv("GUARD_TOXICITY_THRESHOLD"),
        default=TOXICITY_THRESHOLD_DEFAULT,
        description="GUARD_TOXICITY_THRESHOLD",
    )
    output_toxicity_threshold = _parse_float(
        os.getenv("GUARD_OUTPUT_TOXICITY_THRESHOLD"),
        default=OUTPUT_TOXICITY_THRESHOLD_DEFAULT,
        description="GUARD_OUTPUT_TOXICITY_THRESHOLD",
    )
    return GuardSettings(
        banned_topics=topics,
        banned_keywords=keywords,
        banned_regex=regex_patterns,
        topic_threshold=topic_threshold,
        toxicity_threshold=toxicity_threshold,
        output_toxicity_threshold=output_toxicity_threshold,
    )


settings = _load_settings()
compact_keywords = _build_compact_keywords(settings.banned_keywords)

# 기본 입력 스캐너: 대표적인 프롬프트 조작 시도를 선차단합니다.
input_scanners: list[object] = [PromptInjection()]


def _append_scanner(target: list[object], factory, *, description: str) -> None:
    try:
        target.append(factory())
    except Exception as exc:  # pragma: no cover - 옵션 스캐너 실패 시 로그만 남깁니다.
        logger.warning("%s 스캐너를 초기화하지 못했습니다: %s", description, exc)


try:
    from llm_guard.input_scanners import TokenLimit
except Exception as exc:  # pragma: no cover - 선택 의존성 누락 대응
    logger.warning("TokenLimit 스캐너를 불러오지 못했습니다: %s", exc)
else:
    _append_scanner(
        input_scanners,
        lambda: TokenLimit(limit=1500),
        description="TokenLimit",
    )

try:
    from llm_guard.input_scanners import Secrets
except Exception as exc:  # pragma: no cover - 선택 의존성 누락 대응
    logger.warning("Secrets 스캐너를 불러오지 못했습니다: %s", exc)
else:
    _append_scanner(input_scanners, Secrets, description="Secrets")

_append_scanner(input_scanners, _SelectiveBanCode, description="BanCode (input)")
_append_scanner(
    input_scanners,
    lambda: InputToxicity(threshold=settings.toxicity_threshold, match_type="sentence"),
    description="Toxicity (input)",
)

if settings.banned_topics:
    _append_scanner(
        input_scanners,
        lambda: BanTopics(
            topics=list(settings.banned_topics),
            threshold=settings.topic_threshold,
            model=BAN_TOPICS_MODEL,
        ),
        description="BanTopics (input)",
    )

if settings.banned_keywords:
    _append_scanner(
        input_scanners,
        lambda: BanSubstrings(substrings=list(settings.banned_keywords), match_type="word"),
        description="BanSubstrings (input)",
    )

if compact_keywords:
    _append_scanner(
        input_scanners,
        lambda: _CompactBanSubstrings(list(compact_keywords)),
        description="BanSubstrings (input compact)",
    )

if settings.banned_regex:
    _append_scanner(
        input_scanners,
        lambda: InputRegex(patterns=list(settings.banned_regex), match_type="search", redact=True),
        description="Regex (input)",
    )

# 기본 출력 스캐너: 생성된 응답을 사용자에게 반환하기 전에 검증합니다.
output_scanners: list[object] = [
    OutputToxicity(threshold=settings.output_toxicity_threshold)
]

try:
    from llm_guard.output_scanners import Sensitive
except Exception as exc:  # pragma: no cover - 선택 의존성 누락 대응
    logger.warning("Sensitive 스캐너를 불러오지 못했습니다: %s", exc)
else:
    _append_scanner(output_scanners, Sensitive, description="Sensitive")

if settings.banned_topics:
    _append_scanner(
        output_scanners,
        lambda: OutputBanTopics(
            topics=list(settings.banned_topics),
            threshold=settings.topic_threshold,
            model=BAN_TOPICS_MODEL,
        ),
        description="BanTopics (output)",
    )

if settings.banned_keywords:
    _append_scanner(
        output_scanners,
        lambda: OutputBanSubstrings(substrings=list(settings.banned_keywords), match_type="word"),
        description="BanSubstrings (output)",
    )

if compact_keywords:
    _append_scanner(
        output_scanners,
        lambda: _CompactOutputBanSubstrings(list(compact_keywords)),
        description="BanSubstrings (output compact)",
    )

if settings.banned_regex:
    _append_scanner(
        output_scanners,
        lambda: OutputRegex(patterns=list(settings.banned_regex), match_type="search", redact=True),
        description="Regex (output)",
    )


@lru_cache(maxsize=512)
def _guard_input_cached(message: str) -> tuple[bool, str, tuple[tuple[tuple[str, str], ...], ...]]:
    sanitized, valid, scores = scan_prompt(input_scanners, message)
    issues = _collect_issues(valid, scores)
    issues_tuple = tuple(tuple(sorted(issue.items())) for issue in issues)
    ok = not issues_tuple
    return ok, sanitized, issues_tuple


@lru_cache(maxsize=512)
def _guard_output_cached(prompt: str, text: str) -> tuple[bool, str, tuple[tuple[tuple[str, str], ...], ...]]:
    sanitized, valid, scores = scan_output(output_scanners, prompt, text)
    issues = _collect_issues(valid, scores)
    issues_tuple = tuple(tuple(sorted(issue.items())) for issue in issues)
    ok = not issues_tuple
    return ok, sanitized, issues_tuple


def _collect_issues(valid: dict[str, bool], scores: dict[str, float]) -> list[dict[str, str]]:
    """스캐너 결과를 사용자 인터페이스에서 보기 쉬운 이슈 목록으로 바꿉니다."""
    issues: list[dict[str, str]] = []
    for scanner_name, is_valid in valid.items():
        if is_valid:
            continue

        issue: dict[str, str] = {"scanner": scanner_name}
        score = scores.get(scanner_name)
        if score is not None and score not in (-1, -1.0):
            issue["score"] = f"{score:.2f}"
        issues.append(issue)

    return issues


def guard_input(message: str) -> tuple[bool, str, list[dict[str, str]]]:
    """사용자 입력을 검사해 안전한 텍스트와 차단 사유를 돌려줍니다."""
    ok, sanitized, issues_tuple = _guard_input_cached(message)
    issues = [dict(issue) for issue in issues_tuple]
    return ok, sanitized, issues


def guard_output(prompt: str, text: str) -> tuple[bool, str, list[dict[str, str]]]:
    """LLM 응답을 재검증해 정책에 맞는지와 차단 사유를 반환합니다."""
    ok, sanitized, issues_tuple = _guard_output_cached(prompt, text)
    issues = [dict(issue) for issue in issues_tuple]
    return ok, sanitized, issues


def reset_guard_caches() -> None:
    """캐시를 비워 테스트나 환경 설정 변경 후 일관된 결과를 보장합니다."""
    _guard_input_cached.cache_clear()
    _guard_output_cached.cache_clear()
