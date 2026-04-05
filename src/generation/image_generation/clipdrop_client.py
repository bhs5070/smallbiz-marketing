"""
ClipDrop API Client (Stability AI)
배경 제거를 위한 ClipDrop API 클라이언트

Cost: $0.005/image (1 credit)
Speed: ~1-2 seconds
Quality: Production-ready
"""

import io
import requests
from dataclasses import dataclass
from typing import Optional

from PIL import Image

from src.utils.config import settings
from src.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ClipDropResult:
    """ClipDrop API 결과"""
    image: Image.Image
    success: bool
    error: Optional[str] = None


class ClipDropClient:
    """
    Stability AI ClipDrop API 클라이언트

    Features:
    - Background removal (배경 제거): $0.005/image
    - Text removal (텍스트 제거): $0.005/image
    - Image upscaling (업스케일링): varies

    Current implementation: Background removal only
    """

    def __init__(self):
        self.api_key = settings.STABILITY_API_KEY
        self.base_url = "https://clipdrop-api.co"
        self.timeout = 30

        if not self.api_key:
            raise ValueError("STABILITY_API_KEY가 설정되지 않았습니다.")

    def remove_background(
        self,
        image: Image.Image,
        format: str = "PNG"
    ) -> ClipDropResult:
        """
        배경 제거 API

        Args:
            image: 입력 이미지 (PIL.Image)
            format: 출력 포맷 ("PNG" 또는 "JPEG")

        Returns:
            ClipDropResult: 배경 제거된 이미지 (RGBA)

        Cost: $0.005/image (1 Stability AI credit)
        Speed: ~1-2 seconds
        """
        try:
            # PIL Image → bytes
            img_bytes = io.BytesIO()

            # RGB로 변환 (API는 RGB만 지원)
            if image.mode == "RGBA":
                # RGBA → RGB (흰 배경)
                rgb_image = Image.new("RGB", image.size, (255, 255, 255))
                rgb_image.paste(image, mask=image.split()[3])
                rgb_image.save(img_bytes, format="PNG")
            elif image.mode == "RGB":
                image.save(img_bytes, format="PNG")
            else:
                # 기타 모드 → RGB 변환
                image.convert("RGB").save(img_bytes, format="PNG")

            img_bytes.seek(0)

            # API 요청
            logger.info("[ClipDrop] 배경 제거 API 호출 중...")
            response = requests.post(
                f"{self.base_url}/remove-background/v1",
                files={
                    "image_file": ("input.png", img_bytes, "image/png")
                },
                headers={
                    "x-api-key": self.api_key
                },
                timeout=self.timeout
            )

            if not response.ok:
                error_msg = f"ClipDrop API 실패: HTTP {response.status_code}"
                logger.error(f"[ClipDrop] {error_msg}")
                logger.error(f"[ClipDrop] Response: {response.text[:200]}")
                return ClipDropResult(
                    image=image,
                    success=False,
                    error=error_msg
                )

            # 응답 이미지 파싱
            output_image = Image.open(io.BytesIO(response.content))

            # RGBA로 변환 보장
            if output_image.mode != "RGBA":
                output_image = output_image.convert("RGBA")

            logger.info("[ClipDrop] ✅ 배경 제거 완료")

            return ClipDropResult(
                image=output_image,
                success=True
            )

        except requests.exceptions.Timeout:
            error_msg = "ClipDrop API 타임아웃"
            logger.error(f"[ClipDrop] {error_msg}")
            return ClipDropResult(
                image=image,
                success=False,
                error=error_msg
            )

        except Exception as e:
            error_msg = f"ClipDrop API 오류: {str(e)}"
            logger.error(f"[ClipDrop] {error_msg}", exc_info=True)
            return ClipDropResult(
                image=image,
                success=False,
                error=error_msg
            )

    def remove_text(self, image: Image.Image) -> ClipDropResult:
        """
        텍스트 제거 API (향후 구현)

        Cost: $0.005/image
        """
        raise NotImplementedError("Text removal not yet implemented")

    def upscale(self, image: Image.Image, target_size: tuple) -> ClipDropResult:
        """
        이미지 업스케일링 API (향후 구현)

        Cost: varies
        """
        raise NotImplementedError("Upscaling not yet implemented")
