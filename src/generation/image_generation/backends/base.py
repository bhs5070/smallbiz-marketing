"""
Image Backend Base Class
Strategy 패턴 기반 이미지 생성 백엔드 추상 클래스

지원 백엔드:
- local: Z-Image Turbo (GPU 필요)
- dalle: DALL-E 3 (OpenAI API)
- stability: Stability AI (Stability API)
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, Tuple, List
from PIL import Image


@dataclass
class GenerationResult:
    """이미지 생성 결과 데이터클래스"""

    # 필수 필드
    success: bool
    image: Optional[Image.Image] = None

    # 메타데이터
    width: int = 0
    height: int = 0
    seed: Optional[int] = None
    prompt: str = ""
    revised_prompt: Optional[str] = None  # DALL-E의 수정된 프롬프트

    # 백엔드 정보
    backend_name: str = ""
    generation_time: float = 0.0

    # 에러 처리
    error: Optional[str] = None
    error_code: Optional[str] = None

    # 추가 메타데이터 (백엔드별 확장용)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리 변환 (image 제외)"""
        return {
            "success": self.success,
            "width": self.width,
            "height": self.height,
            "seed": self.seed,
            "prompt": self.prompt,
            "revised_prompt": self.revised_prompt,
            "backend_name": self.backend_name,
            "generation_time": self.generation_time,
            "error": self.error,
            "error_code": self.error_code,
            "metadata": self.metadata,
        }


class ImageBackend(ABC):
    """
    이미지 생성 백엔드 추상 클래스

    모든 백엔드는 이 클래스를 상속하여 구현해야 함.
    Strategy 패턴을 통해 런타임에 백엔드 교체 가능.

    Usage:
        backend = DalleBackend(api_key="...")
        result = backend.generate(prompt="A cat", width=1024, height=1024)
        if result.success:
            result.image.save("output.png")
    """

    @abstractmethod
    def generate(
        self,
        prompt: str,
        width: int,
        height: int,
        seed: Optional[int] = None,
        negative_prompt: Optional[str] = None,
        num_inference_steps: Optional[int] = None,
        **kwargs
    ) -> GenerationResult:
        """
        이미지 생성

        Args:
            prompt: 생성 프롬프트 (영어 권장)
            width: 이미지 너비 (픽셀)
            height: 이미지 높이 (픽셀)
            seed: 랜덤 시드 (지원하는 백엔드만)
            negative_prompt: 네거티브 프롬프트 (지원하는 백엔드만)
            num_inference_steps: 추론 스텝 수 (지원하는 백엔드만)
            **kwargs: 백엔드별 추가 파라미터

        Returns:
            GenerationResult: 생성 결과
        """
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """
        백엔드 사용 가능 여부 확인

        Returns:
            bool: API 키 설정, GPU 가용성 등 확인
        """
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        """백엔드 이름 (예: 'dalle', 'stability', 'local')"""
        pass

    @property
    def supports_seed(self) -> bool:
        """시드 지원 여부 (기본값: False)"""
        return False

    @property
    def supports_negative_prompt(self) -> bool:
        """네거티브 프롬프트 지원 여부 (기본값: False)"""
        return False

    @property
    def requires_gpu(self) -> bool:
        """GPU 필요 여부 (기본값: False)"""
        return False

    @property
    def max_prompt_length(self) -> int:
        """최대 프롬프트 길이 (기본값: 4000)"""
        return 4000

    def get_supported_dimensions(self) -> List[Tuple[int, int]]:
        """
        지원 해상도 목록

        Returns:
            List[Tuple[int, int]]: (width, height) 튜플 리스트
        """
        return [(1024, 1024)]  # 기본값

    def validate_dimensions(self, width: int, height: int) -> Tuple[int, int]:
        """
        해상도 유효성 검사 및 조정

        Args:
            width: 요청된 너비
            height: 요청된 높이

        Returns:
            Tuple[int, int]: 유효한 (width, height)

        Raises:
            ValueError: 지원하지 않는 해상도일 경우
        """
        supported = self.get_supported_dimensions()

        # 정확히 일치하는 해상도 찾기
        if (width, height) in supported:
            return (width, height)

        # 가장 가까운 해상도 찾기
        min_diff = float('inf')
        closest = supported[0]

        for w, h in supported:
            # 비율이 같은 것 우선
            req_ratio = width / height
            sup_ratio = w / h

            if abs(req_ratio - sup_ratio) < 0.1:
                diff = abs(w - width) + abs(h - height)
                if diff < min_diff:
                    min_diff = diff
                    closest = (w, h)

        return closest

    def get_info(self) -> Dict[str, Any]:
        """
        백엔드 정보 반환

        Returns:
            Dict: 백엔드 메타정보
        """
        return {
            "name": self.name,
            "available": self.is_available(),
            "supports_seed": self.supports_seed,
            "supports_negative_prompt": self.supports_negative_prompt,
            "requires_gpu": self.requires_gpu,
            "max_prompt_length": self.max_prompt_length,
            "supported_dimensions": self.get_supported_dimensions(),
        }

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}(name='{self.name}', available={self.is_available()})>"
