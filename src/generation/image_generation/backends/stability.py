"""
Stability AI Image Backend
Stability AI API를 사용한 이미지 생성 백엔드

특징:
- Stable Diffusion XL 기반
- seed 지원
- negative_prompt 지원
- 다양한 해상도 지원
"""

import time
import base64
from io import BytesIO
from typing import Optional, List, Tuple

import requests
from PIL import Image

from .base import ImageBackend, GenerationResult
from ..config import backend_config


class StabilityBackend(ImageBackend):
    """
    Stability AI 이미지 생성 백엔드

    Stability AI의 REST API를 사용하여 이미지 생성.
    Stable Diffusion XL 모델 기반.

    Usage:
        backend = StabilityBackend()
        result = backend.generate(
            prompt="A cozy cafe with warm lighting",
            width=1024,
            height=1024,
            seed=42
        )
        if result.success:
            result.image.save("output.png")
    """

    # Stability AI 지원 해상도 (SDXL 기준)
    SUPPORTED_SIZES = [
        (1024, 1024),   # 1:1
        (1152, 896),    # 4:3
        (896, 1152),    # 3:4
        (1216, 832),    # 3:2
        (832, 1216),    # 2:3
        (1344, 768),    # 16:9
        (768, 1344),    # 9:16
        (1536, 640),    # 21:9
        (640, 1536),    # 9:21
    ]

    def __init__(self, api_key: Optional[str] = None):
        """
        Args:
            api_key: Stability AI API 키 (미지정시 환경변수에서 로드)
        """
        self._api_key = api_key or backend_config.STABILITY_API_KEY
        self._api_host = backend_config.STABILITY_API_HOST
        self._model = backend_config.STABILITY_MODEL

    @property
    def name(self) -> str:
        return "stability"

    @property
    def supports_seed(self) -> bool:
        return True

    @property
    def supports_negative_prompt(self) -> bool:
        return True

    @property
    def requires_gpu(self) -> bool:
        return False  # API 기반

    @property
    def max_prompt_length(self) -> int:
        return 2000  # Stability AI 제한

    def is_available(self) -> bool:
        """API 키 설정 여부 확인"""
        return self._api_key is not None and len(self._api_key) > 0

    def get_supported_dimensions(self) -> List[Tuple[int, int]]:
        """Stability AI 지원 해상도"""
        return self.SUPPORTED_SIZES.copy()

    def _get_api_url(self) -> str:
        """API 엔드포인트 URL 생성"""
        return f"{self._api_host}/v1/generation/{self._model}/text-to-image"

    def generate(
        self,
        prompt: str,
        width: int,
        height: int,
        seed: Optional[int] = None,
        negative_prompt: Optional[str] = None,
        num_inference_steps: Optional[int] = None,
        cfg_scale: float = 7.0,
        sampler: str = "K_DPM_2_ANCESTRAL",
        **kwargs
    ) -> GenerationResult:
        """
        Stability AI로 이미지 생성

        Args:
            prompt: 생성 프롬프트 (영어 권장)
            width: 이미지 너비 (64의 배수)
            height: 이미지 높이 (64의 배수)
            seed: 랜덤 시드 (0-4294967295)
            negative_prompt: 네거티브 프롬프트
            num_inference_steps: 추론 스텝 수 (기본: 30)
            cfg_scale: CFG 스케일 (0-35, 기본: 7.0)
            sampler: 샘플러 종류

        Returns:
            GenerationResult: 생성 결과
        """
        start_time = time.time()

        if not self.is_available():
            return GenerationResult(
                success=False,
                error="Stability AI API key not configured",
                error_code="NO_API_KEY",
                backend_name=self.name,
                generation_time=time.time() - start_time,
            )

        try:
            # 해상도 검증 및 조정
            validated_dims = self.validate_dimensions(width, height)
            width, height = validated_dims

            # 시드 처리
            if seed is None:
                import random
                seed = random.randint(0, 4294967295)
            else:
                seed = seed % 4294967295  # 범위 제한

            # 스텝 수 기본값
            if num_inference_steps is None:
                num_inference_steps = 30

            # API 요청 본문
            body = {
                "text_prompts": [
                    {"text": prompt[:self.max_prompt_length], "weight": 1.0}
                ],
                "cfg_scale": cfg_scale,
                "height": height,
                "width": width,
                "samples": 1,
                "steps": num_inference_steps,
                "seed": seed,
                "sampler": sampler,
            }

            # 네거티브 프롬프트 추가
            if negative_prompt:
                body["text_prompts"].append({
                    "text": negative_prompt[:self.max_prompt_length],
                    "weight": -1.0
                })

            # API 호출
            response = requests.post(
                self._get_api_url(),
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "Authorization": f"Bearer {self._api_key}",
                },
                json=body,
                timeout=backend_config.API_TIMEOUT,
            )

            # 응답 처리
            if response.status_code != 200:
                error_data = response.json() if response.content else {}
                error_msg = error_data.get("message", f"API error: {response.status_code}")

                error_code = "API_ERROR"
                if response.status_code == 401:
                    error_code = "INVALID_API_KEY"
                elif response.status_code == 429:
                    error_code = "RATE_LIMIT"
                elif response.status_code == 400:
                    error_code = "BAD_REQUEST"

                return GenerationResult(
                    success=False,
                    error=error_msg,
                    error_code=error_code,
                    backend_name=self.name,
                    generation_time=time.time() - start_time,
                    prompt=prompt,
                )

            data = response.json()
            artifacts = data.get("artifacts", [])

            if not artifacts:
                return GenerationResult(
                    success=False,
                    error="No image generated",
                    error_code="NO_IMAGE",
                    backend_name=self.name,
                    generation_time=time.time() - start_time,
                    prompt=prompt,
                )

            # 이미지 디코딩
            artifact = artifacts[0]
            image_bytes = base64.b64decode(artifact["base64"])
            image = Image.open(BytesIO(image_bytes))

            generation_time = time.time() - start_time

            return GenerationResult(
                success=True,
                image=image,
                width=width,
                height=height,
                seed=seed,
                prompt=prompt,
                backend_name=self.name,
                generation_time=generation_time,
                metadata={
                    "cfg_scale": cfg_scale,
                    "sampler": sampler,
                    "steps": num_inference_steps,
                    "model": self._model,
                    "finish_reason": artifact.get("finishReason"),
                },
            )

        except requests.exceptions.Timeout:
            return GenerationResult(
                success=False,
                error="API request timeout",
                error_code="TIMEOUT",
                backend_name=self.name,
                generation_time=time.time() - start_time,
                prompt=prompt,
            )
        except Exception as e:
            return GenerationResult(
                success=False,
                error=str(e),
                error_code="UNKNOWN_ERROR",
                backend_name=self.name,
                generation_time=time.time() - start_time,
                prompt=prompt,
            )

    def validate_dimensions(self, width: int, height: int) -> Tuple[int, int]:
        """
        Stability AI 지원 해상도로 변환

        64의 배수로 조정하고, 가장 가까운 지원 해상도 선택
        """
        # 정확히 일치하는 경우
        if (width, height) in self.SUPPORTED_SIZES:
            return (width, height)

        # 비율 계산
        ratio = width / height

        # 가장 가까운 비율의 해상도 찾기
        best_match = self.SUPPORTED_SIZES[0]
        min_ratio_diff = float('inf')

        for w, h in self.SUPPORTED_SIZES:
            supported_ratio = w / h
            ratio_diff = abs(ratio - supported_ratio)

            if ratio_diff < min_ratio_diff:
                min_ratio_diff = ratio_diff
                best_match = (w, h)

        return best_match
