"""
Image Generation Service - Lazy Import Wrapper
이미지 생성 모듈의 lazy import를 위한 wrapper 함수들

Note: generator.py와 nodes 패키지의 import가 startup 시 hang을 일으키므로
      lazy import를 사용합니다.
"""

from typing import Optional, Dict, Any, Callable
from PIL import Image

from src.utils.logging import get_logger

logger = get_logger(__name__)


def get_generator_function() -> Callable:
    """
    이미지 생성 함수를 lazy import로 가져옴

    Returns:
        generate_and_save_image 함수

    Note:
        Startup hang 방지를 위해 lazy import 사용
    """
    from src.generation.image_generation.generator import generate_and_save_image
    return generate_and_save_image


def get_text_overlay_node():
    """
    TextOverlayNode를 lazy import로 가져옴

    Returns:
        TextOverlayNode 클래스

    Note:
        Startup hang 방지를 위해 lazy import 사용
    """
    from src.generation.image_generation.nodes.text_overlay import TextOverlayNode
    return TextOverlayNode
