"""
DALL-E 3 Image Backend
OpenAI DALL-E 3 API를 사용한 이미지 생성 백엔드

특징:
- 고품질 이미지 생성
- 프롬프트 자동 개선 (revised_prompt)
- seed 미지원
- negative_prompt 미지원
"""

import time
import base64
from io import BytesIO
from typing import Optional, List, Tuple

from PIL import Image

from .base import ImageBackend, GenerationResult
from ..config import backend_config


class DalleBackend(ImageBackend):
    """
    DALL-E 3 이미지 생성 백엔드

    OpenAI의 DALL-E 3 API를 사용하여 이미지 생성.
    자동 프롬프트 개선 기능이 있어 revised_prompt 반환.

    Usage:
        backend = DalleBackend()
        result = backend.generate(
            prompt="A cozy cafe with warm lighting",
            width=1024,
            height=1024
        )
        if result.success:
            result.image.save("output.png")
    """

    # DALL-E 3 지원 해상도
    SUPPORTED_SIZES = {
        (1024, 1024): "1024x1024",
        (1792, 1024): "1792x1024",
        (1024, 1792): "1024x1792",
    }

    def __init__(self, api_key: Optional[str] = None):
        """
        Args:
            api_key: OpenAI API 키 (미지정시 환경변수에서 로드)
        """
        self._api_key = api_key or backend_config.OPENAI_API_KEY
        self._client = None
        self._model = backend_config.DALLE_MODEL

    @property
    def name(self) -> str:
        return "dalle"

    @property
    def supports_seed(self) -> bool:
        return False  # DALL-E 3는 seed 미지원

    @property
    def supports_negative_prompt(self) -> bool:
        return False  # DALL-E 3는 negative_prompt 미지원

    @property
    def requires_gpu(self) -> bool:
        return False  # API 기반

    @property
    def max_prompt_length(self) -> int:
        return 4000  # DALL-E 3 최대 프롬프트 길이

    def is_available(self) -> bool:
        """API 키 설정 여부 확인"""
        return self._api_key is not None and len(self._api_key) > 0

    def get_supported_dimensions(self) -> List[Tuple[int, int]]:
        """DALL-E 3 지원 해상도"""
        return list(self.SUPPORTED_SIZES.keys())

    def _get_client(self):
        """OpenAI 클라이언트 lazy initialization"""
        if self._client is None:
            try:
                from openai import OpenAI
                self._client = OpenAI(
                    api_key=self._api_key,
                    timeout=backend_config.API_TIMEOUT
                )
            except ImportError:
                raise ImportError(
                    "openai package is required for DALL-E backend. "
                    "Install with: pip install openai"
                )
        return self._client

    def _get_size_string(self, width: int, height: int) -> str:
        """해상도를 DALL-E API 형식으로 변환"""
        validated = self.validate_dimensions(width, height)
        return self.SUPPORTED_SIZES[validated]

    def generate(
        self,
        prompt: str,
        width: int,
        height: int,
        seed: Optional[int] = None,
        negative_prompt: Optional[str] = None,
        num_inference_steps: Optional[int] = None,
        quality: str = "standard",
        style: str = "vivid",
        **kwargs
    ) -> GenerationResult:
        """
        DALL-E 3로 이미지 생성

        Args:
            prompt: 생성 프롬프트 (영어 권장)
            width: 이미지 너비
            height: 이미지 높이
            seed: 미지원 (무시됨)
            negative_prompt: 미지원 (무시됨)
            num_inference_steps: 미지원 (무시됨)
            quality: "standard" 또는 "hd"
            style: "vivid" 또는 "natural"

        Returns:
            GenerationResult: 생성 결과
        """
        start_time = time.time()

        if not self.is_available():
            return GenerationResult(
                success=False,
                error="DALL-E API key not configured",
                error_code="NO_API_KEY",
                backend_name=self.name,
                generation_time=time.time() - start_time,
            )

        try:
            client = self._get_client()
            size = self._get_size_string(width, height)
            validated_dims = self.validate_dimensions(width, height)

            # DALL-E 3 API 호출
            response = client.images.generate(
                model=self._model,
                prompt=prompt[:self.max_prompt_length],
                size=size,
                quality=quality,
                style=style,
                n=1,
                response_format="b64_json",
            )

            # 이미지 디코딩
            image_data = response.data[0]
            image_bytes = base64.b64decode(image_data.b64_json)
            image = Image.open(BytesIO(image_bytes))

            generation_time = time.time() - start_time

            return GenerationResult(
                success=True,
                image=image,
                width=validated_dims[0],
                height=validated_dims[1],
                seed=None,
                prompt=prompt,
                revised_prompt=image_data.revised_prompt,
                backend_name=self.name,
                generation_time=generation_time,
                metadata={
                    "quality": quality,
                    "style": style,
                    "model": self._model,
                },
            )

        except Exception as e:
            generation_time = time.time() - start_time
            error_code = "API_ERROR"

            # OpenAI 에러 타입 분류
            error_msg = str(e)
            if "rate_limit" in error_msg.lower():
                error_code = "RATE_LIMIT"
            elif "content_policy" in error_msg.lower():
                error_code = "CONTENT_POLICY"
            elif "invalid_api_key" in error_msg.lower():
                error_code = "INVALID_API_KEY"

            return GenerationResult(
                success=False,
                error=error_msg,
                error_code=error_code,
                backend_name=self.name,
                generation_time=generation_time,
                prompt=prompt,
            )

    def validate_dimensions(self, width: int, height: int) -> Tuple[int, int]:
        """
        DALL-E 3 지원 해상도로 변환

        비율에 따라 가장 적합한 해상도 선택:
        - 1:1 비율 → 1024x1024
        - 가로 비율 → 1792x1024
        - 세로 비율 → 1024x1792
        """
        if (width, height) in self.SUPPORTED_SIZES:
            return (width, height)

        ratio = width / height

        # 비율에 따른 매핑
        if ratio > 1.3:
            # 가로 (16:9 등)
            return (1792, 1024)
        elif ratio < 0.77:
            # 세로 (9:16 등)
            return (1024, 1792)
        else:
            # 정사각형에 가까움
            return (1024, 1024)
