"""
Local Image Backend
기존 Z-Image Turbo 로직을 ImageBackend 인터페이스로 래핑

특징:
- Z-Image Turbo 모델 사용
- GPU 필요 (CUDA)
- 빠른 생성 속도 (~1-2초)
- seed 지원
- negative_prompt 미지원 (CFG 미사용)
"""

import time
from typing import Optional, List, Tuple

from PIL import Image

from .base import ImageBackend, GenerationResult
from ..config import backend_config, aspect_ratio_templates


class LocalBackend(ImageBackend):
    """
    로컬 Z-Image Turbo 백엔드

    기존 Text2ImageNode를 래핑하여 ImageBackend 인터페이스 구현.
    GPU에서 직접 이미지 생성.

    Usage:
        backend = LocalBackend()
        if backend.is_available():
            result = backend.generate(
                prompt="A cozy cafe with warm lighting",
                width=1024,
                height=1024,
                seed=42
            )
            if result.success:
                result.image.save("output.png")
    """

    # 로컬 모델 지원 해상도
    SUPPORTED_SIZES = [
        (1024, 1024),   # 1:1
        (896, 1152),    # 3:4
        (1152, 896),    # 4:3
        (1344, 768),    # 16:9
        (768, 1344),    # 9:16
    ]

    def __init__(self, device: Optional[str] = None, auto_unload: bool = False):
        """
        Args:
            device: 사용할 디바이스 ("cuda" 또는 "cpu")
            auto_unload: 생성 후 모델 언로드 여부
        """
        self._device = device
        self._auto_unload = auto_unload
        self._node = None

    @property
    def name(self) -> str:
        return "local"

    @property
    def supports_seed(self) -> bool:
        return True

    @property
    def supports_negative_prompt(self) -> bool:
        return False  # Z-Image Turbo는 CFG 미사용

    @property
    def requires_gpu(self) -> bool:
        return True

    @property
    def max_prompt_length(self) -> int:
        return 10000  # T5 기반으로 긴 프롬프트 지원

    def is_available(self) -> bool:
        """GPU 가용성 확인"""
        try:
            import torch
            return torch.cuda.is_available()
        except ImportError:
            return False

    def get_supported_dimensions(self) -> List[Tuple[int, int]]:
        """로컬 모델 지원 해상도"""
        return self.SUPPORTED_SIZES.copy()

    def _get_node(self):
        """Text2ImageNode lazy initialization"""
        if self._node is None:
            from ..nodes.text2image import Text2ImageNode
            self._node = Text2ImageNode(
                device=self._device,
                auto_unload=self._auto_unload
            )
        return self._node

    def generate(
        self,
        prompt: str,
        width: int,
        height: int,
        seed: Optional[int] = None,
        negative_prompt: Optional[str] = None,
        num_inference_steps: Optional[int] = None,
        style: str = "realistic",
        aspect_ratio: Optional[str] = None,
        **kwargs
    ) -> GenerationResult:
        """
        로컬 모델로 이미지 생성

        Args:
            prompt: 생성 프롬프트
            width: 이미지 너비
            height: 이미지 높이
            seed: 랜덤 시드
            negative_prompt: 미지원 (무시됨)
            num_inference_steps: 추론 스텝 수 (기본: 8)
            style: LoRA 스타일 (현재 비활성화)
            aspect_ratio: 비율 문자열 (예: "16:9")

        Returns:
            GenerationResult: 생성 결과
        """
        start_time = time.time()

        if not self.is_available():
            return GenerationResult(
                success=False,
                error="GPU (CUDA) not available",
                error_code="NO_GPU",
                backend_name=self.name,
                generation_time=time.time() - start_time,
            )

        try:
            node = self._get_node()

            # 해상도 조정 (16의 배수로)
            validated_dims = self.validate_dimensions(width, height)
            width = int(round(validated_dims[0] / 16) * 16)
            height = int(round(validated_dims[1] / 16) * 16)

            # 스텝 수 기본값
            if num_inference_steps is None:
                num_inference_steps = 8

            # aspect_ratio에서 해상도 가져오기 (지정된 경우)
            if aspect_ratio:
                ar_width, ar_height = aspect_ratio_templates.get_size(aspect_ratio)
                width = int(round(ar_width / 16) * 16)
                height = int(round(ar_height / 16) * 16)

            # 노드 입력 구성
            inputs = {
                "prompt": prompt,
                "aspect_ratio": aspect_ratio or "1:1",
                "style": style,
                "num_inference_steps": num_inference_steps,
            }

            if seed is not None:
                inputs["seed"] = seed

            # 노드 실행
            result = node.process(inputs)

            generation_time = time.time() - start_time

            return GenerationResult(
                success=True,
                image=result["image"],
                width=result["width"],
                height=result["height"],
                seed=result.get("seed"),
                prompt=prompt,
                backend_name=self.name,
                generation_time=generation_time,
                metadata={
                    "style": style,
                    "steps": num_inference_steps,
                    "model": "Z-Image-Turbo",
                },
            )

        except Exception as e:
            import traceback
            return GenerationResult(
                success=False,
                error=f"{str(e)}\n{traceback.format_exc()}",
                error_code="GENERATION_ERROR",
                backend_name=self.name,
                generation_time=time.time() - start_time,
                prompt=prompt,
            )

    def validate_dimensions(self, width: int, height: int) -> Tuple[int, int]:
        """
        로컬 모델 지원 해상도로 변환

        16의 배수로 조정하고, 가장 가까운 지원 해상도 선택
        """
        # 16의 배수로 반올림
        width = int(round(width / 16) * 16)
        height = int(round(height / 16) * 16)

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

    def flush(self):
        """모델 캐시 정리"""
        if self._node is not None:
            self._node.flush_global()
            self._node = None
