import os
import sys
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional, Literal


def _find_project_root(start_path: str) -> str:
    """
    현재 파일 위치에서 상위로 올라가며 src/ 디렉토리를 가진 루트를 찾는다.
    """
    current = os.path.abspath(start_path)
    if os.path.isfile(current):
        current = os.path.dirname(current)

    while True:
        if os.path.isdir(os.path.join(current, "src")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            raise RuntimeError("프로젝트 루트를 찾을 수 없습니다.")
        current = parent


PROJECT_ROOT = _find_project_root(__file__)
env_path = os.path.join(PROJECT_ROOT, ".env")

if not os.path.exists(env_path):
    print(f"[!] Warning: .env file not found at {env_path}")


class Settings(BaseSettings):
    """애플리케이션 설정 (환경 변수 기반)"""

    # 데이터베이스
    DATABASE_URL: str

    # OpenAI
    OPENAI_API_KEY: str
    LLM_MODEL: str = "gpt-4o-mini"

    # Tavily (웹 검색)
    TAVILY_API_KEY: Optional[str] = None

    # Stability AI (이미지 생성)
    STABILITY_API_KEY: Optional[str] = None
    IMAGE_BACKEND: Literal["stability", "local"] = "stability"
    STABILITY_API_HOST: str = "https://api.stability.ai"
    STABILITY_TEXT_TO_IMAGE_ENGINE: str = "stable-diffusion-xl-1024-v1-0"
    STABILITY_IMAGE_TO_IMAGE_ENGINE: str = "stable-diffusion-xl-1024-v1-0"
    STABILITY_API_TIMEOUT: int = 180  # 3분 타임아웃 (안정성 개선)

    # JWT 인증
    JWT_SECRET_KEY: str
    JWT_ALGO: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60

    # 쿠키 설정
    COOKIE_SECURE: bool = False

    model_config = SettingsConfigDict(
        env_file=env_path,
        env_file_encoding='utf-8',
        extra='ignore',
        case_sensitive=True,
    )

    @field_validator('OPENAI_API_KEY')
    @classmethod
    def validate_openai_key(cls, v: str) -> str:
        if not v:
            raise ValueError('OPENAI_API_KEY is required')
        if not v.startswith('sk-'):
            raise ValueError('OPENAI_API_KEY must start with "sk-"')
        return v

    @field_validator('JWT_SECRET_KEY')
    @classmethod
    def validate_jwt_secret(cls, v: str) -> str:
        if not v:
            raise ValueError('JWT_SECRET_KEY is required')
        if len(v) < 32:
            raise ValueError('JWT_SECRET_KEY must be at least 32 characters long')
        return v

    @field_validator('DATABASE_URL')
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        if not v:
            raise ValueError('DATABASE_URL is required')
        if not (v.startswith('sqlite:///') or v.startswith('postgresql://')):
            raise ValueError('DATABASE_URL must be sqlite:/// or postgresql://')
        return v

    @model_validator(mode='after')
    def validate_image_backend(self):
        """이미지 백엔드가 stability일 때 API 키 필수"""
        if self.IMAGE_BACKEND == "stability" and not self.STABILITY_API_KEY:
            raise ValueError('STABILITY_API_KEY is required when IMAGE_BACKEND is "stability"')
        return self


# 싱글톤 인스턴스
try:
    settings = Settings()
    print(f"[✓] Settings loaded successfully from {env_path}")
    print(f"[✓] Database: {settings.DATABASE_URL}")
    print(f"[✓] LLM Model: {settings.LLM_MODEL}")
    print(f"[✓] Image Backend: {settings.IMAGE_BACKEND}")
except Exception as e:
    print(f"[✗] Failed to load settings: {e}")
    raise
