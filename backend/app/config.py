from functools import lru_cache
from typing import Optional
import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    app_name: str = "LLM Guard Demo"
    openai_api_key: Optional[str] = os.getenv("OPENAI_API_KEY")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    backend_host: str = os.getenv("BACKEND_HOST", "0.0.0.0")
    backend_port: int = int(os.getenv("BACKEND_PORT", "8000"))


@lru_cache
def get_settings() -> Settings:
    return Settings()
