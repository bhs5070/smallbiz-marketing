import json
import os
import sys
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Optional, Literal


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
    FLUX_API_KEY: Optional[str] = None
    IMAGE_BACKEND: Literal["stability", "flux", "local"] = "stability"
    FLUX_MODEL: Literal["flux-schnell", "flux-dev", "flux-pro-1.1"] = "flux-dev"
    STABILITY_API_HOST: str = "https://api.stability.ai"
    STABILITY_TEXT_TO_IMAGE_ENGINE: str = "stable-diffusion-xl-1024-v1-0"
    STABILITY_IMAGE_TO_IMAGE_ENGINE: str = "stable-diffusion-xl-1024-v1-0"
    STABILITY_API_TIMEOUT: int = 180  # 3분 타임아웃 (안정성 개선)

    # JWT 인증
    JWT_SECRET_KEY: str
    JWT_ALGO: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60

    # 쿠키 설정 (프로덕션 HTTPS 환경에서는 반드시 True로 설정)
    COOKIE_SECURE: bool = False

    # CORS 허용 출처 목록 (쉼표 구분 또는 JSON 배열 형식)
    # 예: ALLOWED_ORIGINS=http://localhost:8000,https://example.com
    ALLOWED_ORIGINS: List[str] = ["http://localhost:8000", "http://127.0.0.1:8000"]

    # 관리자로 지정할 login_id 목록 (쉼표 구분 또는 JSON 배열 형식)
    # 예: ADMIN_LOGIN_IDS=admin,superuser
    ADMIN_LOGIN_IDS: List[str] = []

    # 모델 추론 디바이스 (auto | cuda | cpu | mps)
    # auto: torch 가용 여부에 따라 자동 감지 (cuda → mps → cpu 순)
    MODEL_DEVICE: str = "auto"

    model_config = SettingsConfigDict(
        env_file=env_path,
        env_file_encoding='utf-8',
        extra='ignore',
        case_sensitive=True,
    )

    @field_validator('ALLOWED_ORIGINS', 'ADMIN_LOGIN_IDS', mode='before')
    @classmethod
    def parse_string_list(cls, v):
        """환경변수에서 쉼표 구분 문자열 또는 JSON 배열을 list[str]로 파싱"""
        if isinstance(v, list):
            return v
        if isinstance(v, str):
            v = v.strip()
            if v.startswith('['):
                return json.loads(v)
            return [item.strip() for item in v.split(',') if item.strip()]
        return v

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
        """이미지 백엔드별 필수 API 키 검증"""
        if self.IMAGE_BACKEND == "stability" and not self.STABILITY_API_KEY:
            raise ValueError('STABILITY_API_KEY is required when IMAGE_BACKEND is "stability"')
        if self.IMAGE_BACKEND == "flux" and not self.FLUX_API_KEY:
            raise ValueError('FLUX_API_KEY is required when IMAGE_BACKEND is "flux"')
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
