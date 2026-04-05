"""
Preprocessing Nodes
전처리 노드 모음

- BackgroundRemovalNode: 배경 제거 (ClipDrop API 또는 rembg fallback)

작성자: 이현석
업데이트: 2026-03-19 (ClipDrop API 추가)
"""

from typing import Dict, Any, Literal
from PIL import Image
import io

from src.utils.logging import get_logger

from .base import BaseNode

logger = get_logger(__name__)

# rembg는 lazy import (메모리 절약)
_REMBG_SESSION = None


def get_rembg_session(model: str = "u2net"):
    """전역 rembg 세션 (lazy initialization)"""
    global _REMBG_SESSION

    if _REMBG_SESSION is None:
        try:
            from rembg import new_session
            # u2net: 범용 (176MB)
            # u2net_human_seg: 인물 특화 (176MB)
            # isnet-general-use: 고품질 (176MB)
            _REMBG_SESSION = new_session(model)
            logger.info(f"[BackgroundRemoval] rembg session initialized ({model})")
        except ImportError:
            logger.error("[BackgroundRemoval] rembg not installed. Run: pip install rembg")
            raise

    return _REMBG_SESSION


class BackgroundRemovalNode(BaseNode):
    """
    배경 제거 노드 (ClipDrop API 우선, rembg fallback)

    Method 1: ClipDrop API (권장 - MacBook Air M2)
    - Cost: $0.005/image (1 credit)
    - Speed: ~1-2초
    - Quality: Production-ready
    - No GPU required

    Method 2: rembg (Fallback - GPU required)
    - Cost: Free (local)
    - Memory: ~500MB VRAM
    - Speed: 1-2초/이미지

    Inputs:
        - image (PIL.Image): 원본 이미지
        - method (str): "clipdrop" (기본) 또는 "rembg"
        - alpha_matting (bool): rembg 전용 - 알파 매팅 활성화
        - alpha_matting_foreground_threshold (int): rembg 전용
        - alpha_matting_background_threshold (int): rembg 전용

    Outputs:
        - foreground (PIL.Image): 배경이 제거된 RGBA 이미지
        - mask (PIL.Image): 알파 마스크 (L mode)
    """

    def __init__(
        self,
        method: Literal["clipdrop", "rembg"] = "clipdrop",
        rembg_model: str = "u2net"
    ):
        """
        Args:
            method: 배경 제거 방법
                - "clipdrop": ClipDrop API (권장, M2 Mac)
                - "rembg": 로컬 GPU 모델
            rembg_model: rembg 모델 선택 (method="rembg"일 때만)
                - "u2net": 범용 (기본)
                - "u2net_human_seg": 인물 특화
                - "isnet-general-use": 고품질
        """
        super().__init__("BackgroundRemovalNode")
        self.method = method
        self.rembg_model = rembg_model

    def process(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """
        배경 제거 실행

        Returns:
            {
                "foreground": PIL.Image (RGBA),
                "mask": PIL.Image (L mode)
            }
        """
        image = inputs["image"]
        method = inputs.get("method", self.method)

        logger.info(f"[{self.node_name}] 배경 제거 시작 (method: {method})...")

        # Method 1: ClipDrop API (권장)
        if method == "clipdrop":
            try:
                from src.generation.image_generation.clipdrop_client import ClipDropClient

                client = ClipDropClient()
                result = client.remove_background(image)

                if result.success:
                    foreground = result.image
                    mask = foreground.split()[3]  # A 채널

                    logger.info(f"[{self.node_name}] ✅ ClipDrop 배경 제거 완료")

                    return {
                        "foreground": foreground,
                        "mask": mask
                    }
                else:
                    logger.warning(f"[{self.node_name}] ClipDrop 실패: {result.error}")
                    logger.warning(f"[{self.node_name}] rembg로 폴백...")
                    method = "rembg"

            except Exception as e:
                logger.warning(f"[{self.node_name}] ClipDrop 오류: {e}")
                logger.warning(f"[{self.node_name}] rembg로 폴백...")
                method = "rembg"

        # Method 2: rembg (Fallback 또는 명시적 선택)
        if method == "rembg":
            alpha_matting = inputs.get("alpha_matting", False)
            alpha_matting_fg = inputs.get("alpha_matting_foreground_threshold", 240)
            alpha_matting_bg = inputs.get("alpha_matting_background_threshold", 10)

            logger.info(f"   rembg 모델: {self.rembg_model}, Alpha matting: {alpha_matting}")

            # rembg 세션 가져오기
            session = get_rembg_session(self.rembg_model)

            # 배경 제거
            try:
                from rembg import remove

                # PIL Image → bytes
                img_bytes = io.BytesIO()
                image.save(img_bytes, format="PNG")
                img_bytes.seek(0)

                # 배경 제거 실행
                output_bytes = remove(
                    img_bytes.read(),
                    session=session,
                    alpha_matting=alpha_matting,
                    alpha_matting_foreground_threshold=alpha_matting_fg,
                    alpha_matting_background_threshold=alpha_matting_bg,
                )

                # bytes → PIL Image
                output_image = Image.open(io.BytesIO(output_bytes))

                # RGBA로 변환 (알파 채널 보장)
                if output_image.mode != "RGBA":
                    output_image = output_image.convert("RGBA")

                # 알파 마스크 추출
                mask = output_image.split()[3]  # A 채널

                logger.info(f"[{self.node_name}] ✅ rembg 배경 제거 완료")

                # VRAM 최적화: rembg 세션 언로드
                # Text2ImageNode가 로드되기 전에 메모리 확보
                global _REMBG_SESSION
                if _REMBG_SESSION is not None:
                    del _REMBG_SESSION
                    _REMBG_SESSION = None
                    try:
                        import torch
                        if torch.cuda.is_available():
                            torch.cuda.empty_cache()
                    except ImportError:
                        pass
                    logger.info(f"[{self.node_name}] rembg 세션 해제 (VRAM 확보)")

                return {
                    "foreground": output_image,
                    "mask": mask
                }

            except Exception as e:
                logger.error(f"[{self.node_name}] rembg 배경 제거 실패: {e}")
                # 실패 시 원본 반환
                rgba_image = image.convert("RGBA")
                mask = Image.new("L", image.size, 255)  # 전체 불투명 마스크
                return {
                    "foreground": rgba_image,
                    "mask": mask
                }

        # 모든 방법 실패
        logger.error(f"[{self.node_name}] 배경 제거 실패 - 원본 반환")
        rgba_image = image.convert("RGBA")
        mask = Image.new("L", image.size, 255)
        return {
            "foreground": rgba_image,
            "mask": mask
        }

    def get_required_inputs(self) -> list:
        return ["image"]

    def get_output_keys(self) -> list:
        return ["foreground", "mask"]
