"""
Image Generation Module
다중 백엔드 지원 이미지 생성 모듈

지원 백엔드:
- local: Z-Image Turbo (GPU, 기본값)
- dalle: DALL-E 3 (OpenAI API)
- stability: Stability AI (API)

Usage:
    # 기본 사용 (local 백엔드)
    from src.generation.image_generation import generate_and_save_image
    result = generate_and_save_image(user_input="카페 홍보")

    # 백엔드 지정
    result = generate_and_save_image(user_input="카페 홍보", backend="dalle")

    # Service 직접 사용
    from src.generation.image_generation import ImageGenerationService
    service = ImageGenerationService(backend_type="stability")
    result = service.generate(user_input="카페 홍보")

    # 백엔드 직접 사용
    from src.generation.image_generation.backends import create_backend
    backend = create_backend("dalle")
    result = backend.generate(prompt="A cafe", width=1024, height=1024)
"""

from .generator import (
    generate_and_save_image,
    generate_batch_images,
    generate_product_composite,
)
from .service import ImageGenerationService
from .config import (
    backend_config,
    BackendType,
    BackendConfig,
    BackendDimensionConfig,
)

__all__ = [
    # Main functions
    "generate_and_save_image",
    "generate_batch_images",
    "generate_product_composite",
    # Service
    "ImageGenerationService",
    # Config
    "backend_config",
    "BackendType",
    "BackendConfig",
    "BackendDimensionConfig",
]
