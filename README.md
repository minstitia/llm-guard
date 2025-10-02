# LLM Guard 데모 (FastAPI + Next.js)

FastAPI 백엔드에 [llm-guard](https://github.com/prefix-dev/llm-guard)를 적용하고, Next.js 프런트엔드로 동작을 확인할 수 있는 예제입니다.

## 프로젝트 구조

```
llm-guard-demo/
├─ backend/   # FastAPI + llm-guard + OpenAI SDK
└─ frontend/  # Next.js App Router (14.x)
```

## 사전 준비

- Python 3.10 이상
- Node.js 18 이상
- 실제 OpenAI 호출을 사용하려면 `OPENAI_API_KEY`가 필요하며, 그렇지 않으면 `MOCK_OPENAI=1`로 모의 응답을 사용할 수 있습니다.

## 백엔드 실행 방법

```bash
cd backend
python -m venv .venv
. .venv/Scripts/activate   # PowerShell
pip install -r requirements.txt

# 환경 변수 예시 복사 후 값 채우기
cp .env.example .env
# OPENAI_API_KEY 입력 또는 MOCK_OPENAI=1 설정

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 백엔드 테스트

```bash
.\.venv\Scripts\pytest.exe
```

## 프런트엔드 실행 방법

```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
```

접속은 `http://localhost:3000`에서 할 수 있으며, 대화 입력에 따라 차단/허용 여부와 `llm-guard` 이슈 목록이 함께 표시됩니다.

## 주요 파일

- `backend/app/llm_guard_setup.py`: 입력/출력 스캐너 구성 및 캐시
- `backend/app/main.py`: FastAPI 엔드포인트와 guard 함수 호출
- `frontend/app/api/chat/route.ts`: 백엔드 `/chat` API 프록시
- `.env`, `.env.local`: 실행 환경에서 필요한 설정 값

## Guard 설정

- `.env.example`을 `.env`로 복사한 뒤, 프로젝트 정책에 맞게 `GUARD_*` 변수를 조정하세요.
- `GUARD_BANNED_TOPICS`, `GUARD_BANNED_KEYWORDS`, `GUARD_BANNED_REGEX`는 콤마로 구분된 값 목록을 받으며, 비워 두면 `llm_guard_setup.py`의 기본값이 적용됩니다.
- `GUARD_TOPIC_THRESHOLD`, `GUARD_TOXICITY_THRESHOLD`, `GUARD_OUTPUT_TOXICITY_THRESHOLD`로 각 스캐너의 민감도를 조절할 수 있습니다.
- Guard 관련 환경 변수를 변경한 뒤에는 FastAPI 서버를 재시작하거나 `from app.llm_guard_setup import reset_guard_caches; reset_guard_caches()`를 호출해 캐시를 비워 주세요.