"""
Image Generation Configuration
이미지 생성 모듈을 위한 설정 파일

지원 백엔드:
- local: Z-Image Turbo (GPU 필요, 기본값)
- dalle: DALL-E 3 (OpenAI API)
- stability: Stability AI (Stability API)
"""

import os
from dataclasses import dataclass, field
from typing import Optional, Tuple, Dict, List, Literal


@dataclass
class ModelConfig:
    """모델 관련 설정 (Legacy, 현재 미사용)"""

    # Legacy 설정 - 현재는 shared_cache.py에서 직접 ZIT 모델 로드
    MODEL_TYPE: str = "legacy"
    MODEL_ID: str = "legacy"

    # Legacy VAE 설정 (현재 미사용, ZIT VAE는 /mnt/models/zit에 별도 위치)
    VAE_ID: str = "legacy"

    # 데이터 타입
    DTYPE: str = "float16"
    VARIANT: str = "fp16"

    # 디바이스
    DEVICE: str = "cuda"


@dataclass
class AspectRatioTemplates:
    """해상도 템플릿 (비율별)"""

    # 비율별 해상도
    RATIOS: dict = None

    def __post_init__(self):
        if self.RATIOS is None:
            self.RATIOS = {
                "1:1": (1024, 1024),    # 정사각형 (SNS 프로필, 썸네일)
                "3:4": (896, 1152),     # 세로 (Instagram 피드, 포스터)
                "4:3": (1152, 896),     # 가로 (프레젠테이션, 배너)
                "16:9": (1344, 768),    # 와이드 (유튜브 썸네일, 웹 배너)
                "9:16": (768, 1344),    # 세로 (Instagram Story, 모바일)
            }

    def get_size(self, ratio: str) -> Tuple[int, int]:
        """비율에 맞는 해상도 반환"""
        return self.RATIOS.get(ratio, (1024, 1024))


@dataclass
class GenerationConfig:
    """이미지 생성 하이퍼파라미터"""

    # 기본 생성 설정
    DEFAULT_STEPS: int = 40
    DEFAULT_GUIDANCE_SCALE: float = 7.5
    DEFAULT_ASPECT_RATIO: str = "1:1"  # 기본 비율

    # 품질 설정 - 공통 네거티브 프롬프트
    NEGATIVE_PROMPT_BASE: str = (
        "low quality, blurry, distorted, ugly, deformed, bad anatomy, "
        "bad hands, extra fingers, missing fingers, fused fingers, too many fingers, "
        "mutated hands, poorly drawn hands, malformed limbs, "
        "watermark, text overlay, signature, logo, amateur photo, "
        "low resolution, oversaturated colors"
    )

    # 스타일별 추가 네거티브 프롬프트
    STYLE_NEGATIVE_PROMPTS: dict = None

    # 기본 네거티브 프롬프트 (Realistic 스타일용)
    NEGATIVE_PROMPT: str = (
        NEGATIVE_PROMPT_BASE + ", "
        "cartoon, anime style, 3d render, plastic looking, artificial"
    )

    # ControlNet 설정
    CONTROLNET_CONDITIONING_SCALE: float = 0.8

    # 업종별 스타일 프리셋
    INDUSTRY_STYLES: dict = None

    def __post_init__(self):
        # 스타일별 네거티브 프롬프트 초기화
        if self.STYLE_NEGATIVE_PROMPTS is None:
            self.STYLE_NEGATIVE_PROMPTS = {
                "ultra_realistic": self.NEGATIVE_PROMPT_BASE + ", cartoon, anime style, 3d render, plastic looking, artificial",
                "semi_realistic": self.NEGATIVE_PROMPT_BASE + ", cartoon, extreme anime style, 3d render",
                "anime": self.NEGATIVE_PROMPT_BASE + ", photorealistic, photograph, 3d render, plastic looking",
            }

        # 업종별 스타일 프리셋 초기화
        if self.INDUSTRY_STYLES is None:
            self.INDUSTRY_STYLES = {
                "cafe": {
                    "style_suffix": "warm lighting, cozy atmosphere, wooden furniture, coffee cups",
                    "negative_add": "cold atmosphere, sterile environment",
                },
                "restaurant": {
                    "style_suffix": "elegant dining, food presentation, ambient lighting",
                    "negative_add": "messy, unappetizing",
                },
                "retail": {
                    "style_suffix": "clean display, product showcase, bright lighting",
                    "negative_add": "cluttered, dark, disorganized",
                },
                "service": {
                    "style_suffix": "professional, clean, modern interior",
                    "negative_add": "unprofessional, messy",
                },
            }

    def get_negative_prompt(self, style: str = "ultra_realistic") -> str:
        """스타일에 맞는 네거티브 프롬프트 반환"""
        return self.STYLE_NEGATIVE_PROMPTS.get(style, self.NEGATIVE_PROMPT)


@dataclass
class PreprocessConfig:
    """전처리 설정"""

    # 배경 제거
    REMOVE_BG_ENABLED: bool = True

    # 이미지 품질 분석 임계값
    MIN_RESOLUTION: int = 512
    MIN_BRIGHTNESS: float = 0.3
    MAX_BRIGHTNESS: float = 0.9

    # 리사이징
    TARGET_SIZE: tuple = (1024, 1024)


@dataclass
class PostprocessConfig:
    """후처리 설정"""

    # 압축
    JPEG_QUALITY: int = 95
    PNG_COMPRESSION: int = 6

    # 텍스트 오버레이
    FONT_SIZE: int = 48
    FONT_COLOR: tuple = (255, 255, 255)  # RGB
    TEXT_POSITION: str = "bottom"  # top, bottom, center
    TEXT_PADDING: int = 20


# =============================================================================
# Backend Configuration (Strategy 패턴)
# =============================================================================

BackendType = Literal["local", "dalle", "stability"]


@dataclass
class BackendDimensionConfig:
    """백엔드별 해상도 제약"""

    # 지원 해상도 목록 (width, height)
    supported_dimensions: List[Tuple[int, int]] = field(default_factory=list)

    # 해상도 제약
    min_dimension: int = 256
    max_dimension: int = 4096

    # 배수 제약 (예: 64의 배수)
    dimension_multiple: int = 1

    def __post_init__(self):
        if not self.supported_dimensions:
            self.supported_dimensions = [(1024, 1024)]


@dataclass
class BackendConfig:
    """
    이미지 생성 백엔드 설정

    환경변수:
        OPENAI_API_KEY: DALL-E 3 API 키
        STABILITY_API_KEY: Stability AI API 키
        IMAGE_BACKEND: 기본 백엔드 (local, dalle, stability)
    """

    # 기본 백엔드 (환경변수로 오버라이드 가능)
    DEFAULT_BACKEND: BackendType = "local"

    # API 키 (환경변수에서 로드)
    OPENAI_API_KEY: Optional[str] = None
    STABILITY_API_KEY: Optional[str] = None

    # API 엔드포인트
    DALLE_MODEL: str = "dall-e-3"
    STABILITY_MODEL: str = "stable-diffusion-xl-1024-v1-0"
    STABILITY_API_HOST: str = "https://api.stability.ai"

    # 백엔드별 해상도 설정
    BACKEND_DIMENSIONS: Dict[str, BackendDimensionConfig] = field(default_factory=dict)

    # 타임아웃 (초)
    API_TIMEOUT: int = 120

    # 재시도 설정
    MAX_RETRIES: int = 3
    RETRY_DELAY: float = 1.0

    def __post_init__(self):
        # 환경변수에서 API 키 로드
        if self.OPENAI_API_KEY is None:
            self.OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

        if self.STABILITY_API_KEY is None:
            self.STABILITY_API_KEY = os.getenv("STABILITY_API_KEY")

        # 환경변수에서 기본 백엔드 오버라이드
        env_backend = os.getenv("IMAGE_BACKEND")
        if env_backend and env_backend in ("local", "dalle", "stability"):
            self.DEFAULT_BACKEND = env_backend

        # 백엔드별 해상도 설정 초기화
        if not self.BACKEND_DIMENSIONS:
            self.BACKEND_DIMENSIONS = {
                "local": BackendDimensionConfig(
                    supported_dimensions=[
                        (1024, 1024),   # 1:1
                        (896, 1152),    # 3:4
                        (1152, 896),    # 4:3
                        (1344, 768),    # 16:9
                        (768, 1344),    # 9:16
                    ],
                    dimension_multiple=16,
                ),
                "dalle": BackendDimensionConfig(
                    supported_dimensions=[
                        (1024, 1024),   # 정사각형
                        (1792, 1024),   # 가로 (Wide)
                        (1024, 1792),   # 세로 (Tall)
                    ],
                ),
                "stability": BackendDimensionConfig(
                    supported_dimensions=[
                        (1024, 1024),   # 1:1
                        (1152, 896),    # 4:3
                        (896, 1152),    # 3:4
                        (1216, 832),    # 3:2
                        (832, 1216),    # 2:3
                        (1344, 768),    # 16:9
                        (768, 1344),    # 9:16
                        (1536, 640),    # 21:9
                        (640, 1536),    # 9:21
                    ],
                    dimension_multiple=64,
                ),
            }

    def get_api_key(self, backend: BackendType) -> Optional[str]:
        """백엔드별 API 키 반환"""
        if backend == "dalle":
            return self.OPENAI_API_KEY
        elif backend == "stability":
            return self.STABILITY_API_KEY
        return None

    def get_dimension_config(self, backend: BackendType) -> BackendDimensionConfig:
        """백엔드별 해상도 설정 반환"""
        return self.BACKEND_DIMENSIONS.get(
            backend,
            BackendDimensionConfig()
        )

    def is_backend_available(self, backend: BackendType) -> bool:
        """백엔드 사용 가능 여부 확인"""
        if backend == "local":
            # GPU 체크는 런타임에 수행
            return True
        elif backend == "dalle":
            return self.OPENAI_API_KEY is not None
        elif backend == "stability":
            return self.STABILITY_API_KEY is not None
        return False


# 전역 설정 인스턴스
model_config = ModelConfig()
aspect_ratio_templates = AspectRatioTemplates()
generation_config = GenerationConfig()
preprocess_config = PreprocessConfig()
postprocess_config = PostprocessConfig()
backend_config = BackendConfig()
