"""
API Backend Text2Image Node
API 백엔드(DALL-E 3, Stability AI)를 사용한 이미지 생성 노드

기존 워크플로우 시스템과 호환되도록 설계.
Text2ImageNode와 동일한 인터페이스 제공.
"""

from typing import Dict, Any, Optional, Literal

from src.utils.logging import get_logger

from .base import BaseNode
from ..backends import create_backend, ImageBackend
from ..config import backend_config, aspect_ratio_templates, BackendType

logger = get_logger(__name__)


class Text2ImageAPINode(BaseNode):
    """
    API 백엔드 기반 Text2Image 노드

    DALL-E 3 또는 Stability AI API를 사용하여 이미지 생성.
    기존 Text2ImageNode와 동일한 인터페이스를 제공하여
    워크플로우에서 교체 가능.

    Usage:
        # DALL-E 3 사용
        node = Text2ImageAPINode(backend_type="dalle")
        result = node.process({
            "prompt": "A cozy cafe",
            "aspect_ratio": "16:9"
        })

        # Stability AI 사용
        node = Text2ImageAPINode(backend_type="stability")
        result = node.process({
            "prompt": "A cozy cafe",
            "aspect_ratio": "16:9",
            "seed": 42
        })
    """

    def __init__(
        self,
        backend_type: Optional[BackendType] = None,
        backend: Optional[ImageBackend] = None,
        auto_unload: bool = False,
    ):
        """
        Args:
            backend_type: 사용할 백엔드 타입 ("dalle", "stability")
            backend: 직접 주입할 백엔드 인스턴스 (테스트용)
            auto_unload: 미사용 (API 백엔드는 상태 없음)
        """
        super().__init__("Text2ImageAPINode")

        if backend is not None:
            self._backend = backend
        elif backend_type is not None:
            self._backend = create_backend(backend_type)
        else:
            # 기본값: 설정된 기본 백엔드 (API만 해당)
            default = backend_config.DEFAULT_BACKEND
            if default == "local":
                # local이 기본이면 dalle로 폴백
                default = "dalle"
            self._backend = create_backend(default)

        self._auto_unload = auto_unload

    @property
    def backend(self) -> ImageBackend:
        """현재 사용 중인 백엔드"""
        return self._backend

    def process(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """
        API를 통해 이미지 생성

        Args:
            inputs: 입력 데이터
                - prompt (str): 생성 프롬프트 (필수)
                - aspect_ratio (str): 비율 (기본: "1:1")
                - style (str): 스타일 (참고용)
                - seed (int): 랜덤 시드 (Stability AI만)
                - num_inference_steps (int): 추론 스텝 (Stability AI만)
                - negative_prompt (str): 네거티브 프롬프트 (Stability AI만)
                - quality (str): DALL-E 품질 ("standard", "hd")
                - dalle_style (str): DALL-E 스타일 ("vivid", "natural")

        Returns:
            Dict[str, Any]:
                - image (PIL.Image): 생성된 이미지
                - seed (int): 사용된 시드 (Stability AI만)
                - width (int): 이미지 너비
                - height (int): 이미지 높이
                - revised_prompt (str): DALL-E 수정된 프롬프트 (DALL-E만)
                - backend (str): 사용된 백엔드 이름

        Raises:
            RuntimeError: 이미지 생성 실패 시
        """
        prompt = inputs["prompt"]
        aspect_ratio = inputs.get("aspect_ratio", "1:1")
        seed = inputs.get("seed")
        num_inference_steps = inputs.get("num_inference_steps")
        negative_prompt = inputs.get("negative_prompt")

        # 비율에서 해상도 가져오기
        width, height = aspect_ratio_templates.get_size(aspect_ratio)

        # 백엔드별 추가 파라미터
        kwargs = {}

        if self._backend.name == "dalle":
            kwargs["quality"] = inputs.get("quality", "standard")
            kwargs["style"] = inputs.get("dalle_style", "vivid")
        elif self._backend.name == "stability":
            kwargs["cfg_scale"] = inputs.get("cfg_scale", 7.0)
            kwargs["sampler"] = inputs.get("sampler", "K_DPM_2_ANCESTRAL")

        logger.info(
            f"[{self.node_name}] Generating via {self._backend.name} "
            f"({width}x{height}, seed={seed})..."
        )

        # 백엔드로 이미지 생성
        result = self._backend.generate(
            prompt=prompt,
            width=width,
            height=height,
            seed=seed,
            negative_prompt=negative_prompt,
            num_inference_steps=num_inference_steps,
            **kwargs
        )

        if not result.success:
            error_msg = f"[{self._backend.name}] {result.error}"
            logger.error(f"[{self.node_name}] Generation failed: {error_msg}")
            raise RuntimeError(error_msg)

        logger.info(
            f"[{self.node_name}] Generated in {result.generation_time:.2f}s"
        )

        output = {
            "image": result.image,
            "seed": result.seed,
            "width": result.width,
            "height": result.height,
            "backend": result.backend_name,
        }

        # DALL-E의 수정된 프롬프트 추가
        if result.revised_prompt:
            output["revised_prompt"] = result.revised_prompt

        # 메타데이터 추가
        if result.metadata:
            output["generation_metadata"] = result.metadata

        return output

    def get_required_inputs(self) -> list:
        return ["prompt"]

    def get_output_keys(self) -> list:
        return ["image", "seed", "width", "height", "backend"]

    def is_available(self) -> bool:
        """백엔드 사용 가능 여부"""
        return self._backend.is_available()

    def get_backend_info(self) -> Dict[str, Any]:
        """현재 백엔드 정보"""
        return self._backend.get_info()


class DalleNode(Text2ImageAPINode):
    """
    DALL-E 3 전용 노드

    Text2ImageAPINode의 편의 서브클래스.
    DALL-E 3 고유 기능에 최적화.
    """

    def __init__(self, api_key: Optional[str] = None):
        backend = create_backend("dalle", api_key=api_key) if api_key else None
        super().__init__(
            backend_type="dalle" if backend is None else None,
            backend=backend
        )
        self.node_name = "DalleNode"


class StabilityNode(Text2ImageAPINode):
    """
    Stability AI 전용 노드

    Text2ImageAPINode의 편의 서브클래스.
    Stability AI 고유 기능에 최적화.
    """

    def __init__(self, api_key: Optional[str] = None):
        backend = create_backend("stability", api_key=api_key) if api_key else None
        super().__init__(
            backend_type="stability" if backend is None else None,
            backend=backend
        )
        self.node_name = "StabilityNode"
