"""
Image Generation Backends
Strategy 패턴 기반 이미지 생성 백엔드 모듈

지원 백엔드:
- local: Z-Image Turbo (GPU 필요, 기본값)
- dalle: DALL-E 3 (OpenAI API)
- stability: Stability AI (Stability API)

Usage:
    # 팩토리 함수로 백엔드 생성
    backend = create_backend("dalle")
    result = backend.generate(prompt="A cat", width=1024, height=1024)

    # 또는 직접 임포트
    from .dalle import DalleBackend
    backend = DalleBackend(api_key="sk-...")
"""

from typing import Optional, Dict, Any, List

from .base import ImageBackend, GenerationResult
from .dalle import DalleBackend
from .stability import StabilityBackend
from .local import LocalBackend
from ..config import backend_config, BackendType


# 백엔드 레지스트리
_BACKEND_REGISTRY: Dict[str, type] = {
    "local": LocalBackend,
    "dalle": DalleBackend,
    "stability": StabilityBackend,
}


def create_backend(
    backend_type: Optional[BackendType] = None,
    **kwargs
) -> ImageBackend:
    """
    백엔드 인스턴스 생성 (팩토리 함수)

    Args:
        backend_type: 백엔드 타입 ("local", "dalle", "stability")
                     None이면 환경변수 또는 기본값 사용
        **kwargs: 백엔드별 추가 파라미터
            - local: device, auto_unload
            - dalle: api_key
            - stability: api_key

    Returns:
        ImageBackend: 백엔드 인스턴스

    Raises:
        ValueError: 지원하지 않는 백엔드 타입

    Examples:
        # 기본 백엔드 (환경변수 또는 local)
        backend = create_backend()

        # DALL-E 백엔드
        backend = create_backend("dalle")

        # 커스텀 API 키로 생성
        backend = create_backend("dalle", api_key="sk-...")

        # 로컬 백엔드 (자동 언로드 활성화)
        backend = create_backend("local", auto_unload=True)
    """
    if backend_type is None:
        backend_type = backend_config.DEFAULT_BACKEND

    if backend_type not in _BACKEND_REGISTRY:
        available = ", ".join(_BACKEND_REGISTRY.keys())
        raise ValueError(
            f"Unknown backend type: {backend_type}. "
            f"Available backends: {available}"
        )

    backend_class = _BACKEND_REGISTRY[backend_type]
    return backend_class(**kwargs)


def get_available_backends() -> List[str]:
    """
    사용 가능한 백엔드 목록 반환

    Returns:
        List[str]: 사용 가능한 백엔드 이름 목록

    Example:
        >>> backends = get_available_backends()
        >>> print(backends)  # ['local', 'dalle', 'stability']
    """
    available = []

    for name, backend_class in _BACKEND_REGISTRY.items():
        try:
            backend = backend_class()
            if backend.is_available():
                available.append(name)
        except Exception:
            pass

    return available


def get_backend_info(backend_type: Optional[BackendType] = None) -> Dict[str, Any]:
    """
    백엔드 정보 반환

    Args:
        backend_type: 백엔드 타입 (None이면 모든 백엔드)

    Returns:
        Dict: 백엔드 정보
    """
    if backend_type is not None:
        backend = create_backend(backend_type)
        return backend.get_info()

    # 모든 백엔드 정보
    info = {}
    for name in _BACKEND_REGISTRY:
        try:
            backend = create_backend(name)
            info[name] = backend.get_info()
        except Exception as e:
            info[name] = {"error": str(e)}

    return info


def register_backend(name: str, backend_class: type) -> None:
    """
    커스텀 백엔드 등록

    Args:
        name: 백엔드 이름
        backend_class: ImageBackend 서브클래스

    Raises:
        TypeError: ImageBackend를 상속하지 않은 경우
    """
    if not issubclass(backend_class, ImageBackend):
        raise TypeError(
            f"{backend_class.__name__} must be a subclass of ImageBackend"
        )

    _BACKEND_REGISTRY[name] = backend_class


__all__ = [
    # 기본 클래스
    "ImageBackend",
    "GenerationResult",
    # 백엔드 구현
    "DalleBackend",
    "StabilityBackend",
    "LocalBackend",
    # 팩토리 함수
    "create_backend",
    "get_available_backends",
    "get_backend_info",
    "register_backend",
]
