"""
Flux API Client (Black Forest Labs)

Official endpoints:
- text generation: /v1/{model}
- image editing: /v1/flux-kontext-pro
- image inpainting: /v1/flux-pro-1.0-fill
"""

import base64
import io
import json
import time
from dataclasses import dataclass
from typing import Literal, Optional

import requests
from PIL import Image

from src.utils.config import settings
from src.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class FluxResult:
    image: Optional[Image.Image]
    success: bool
    generation_time: float
    cost: float
    error: Optional[str] = None


class FluxClient:
    def __init__(
        self,
        model: Literal["flux-schnell", "flux-dev", "flux-pro-1.1"] = "flux-dev",
    ):
        self.api_key = settings.FLUX_API_KEY
        self.base_url = "https://api.bfl.ai"
        self.model = model
        self.timeout = 60
        self.costs = {
            "flux-schnell": 0.003,
            "flux-dev": 0.025,
            "flux-pro-1.1": 0.04,
            "flux-kontext-pro": 0.04,
            "flux-pro-1.0-fill": 0.04,
            "flux-2-pro-preview": 0.05,
        }

        if not self.api_key:
            logger.warning("FLUX_API_KEY가 설정되지 않았습니다.")

    def generate_image(
        self,
        prompt: str,
        width: int = 1024,
        height: int = 1024,
        steps: Optional[int] = None,
    ) -> FluxResult:
        payload = {
            "prompt": prompt,
            "width": width,
            "height": height,
            "output_format": "png",
        }
        if steps:
            payload["steps"] = steps
        return self._submit_and_poll(
            endpoint=self.model,
            payload=payload,
            cost_key=self.model,
            log_label=f"{self.model} t2i",
        )

    def edit_image(
        self,
        *,
        prompt: str,
        input_image: Image.Image,
        aspect_ratio: str,
    ) -> FluxResult:
        payload = {
            "prompt": prompt,
            "input_image": _image_to_base64(input_image),
            "aspect_ratio": aspect_ratio,
            "output_format": "png",
            "prompt_upsampling": False,
            "safety_tolerance": 2,
        }
        return self._submit_and_poll(
            endpoint="flux-kontext-pro",
            payload=payload,
            cost_key="flux-kontext-pro",
            log_label="flux-kontext-pro edit",
        )

    def edit_image_v2(
        self,
        *,
        prompt: str,
        input_image: Image.Image,
        width: int = 1024,
        height: int = 1024,
    ) -> FluxResult:
        """Flux 2 Pro를 사용한 프롬프트 기반 이미지 편집.

        Kontext Pro 대비 장점: 최신 모델, 더 높은 해상도(4MP), 더 나은 프롬프트 이해력.
        마스크 없이 프롬프트만으로 배경 변경.
        """
        payload = {
            "prompt": prompt,
            "input_image": _image_to_base64(input_image),
            "width": width,
            "height": height,
            "output_format": "png",
            "disable_pup": True,
            "safety_tolerance": 2,
        }
        return self._submit_and_poll(
            endpoint="flux-2-pro-preview",
            payload=payload,
            cost_key="flux-2-pro-preview",
            log_label="flux-2-pro edit",
        )

    def inpaint_image(
        self,
        *,
        prompt: str,
        image: Image.Image,
        mask: Image.Image,
        width: int = 1024,
        height: int = 1024,
    ) -> FluxResult:
        """
        Flux Fill Pro를 사용한 Inpainting

        Args:
            prompt: 배경 생성 프롬프트 (배경만 묘사, 제품 언급 X)
            image: 원본 제품 이미지
            mask: 마스크 이미지 (배경=흰색, 제품=검은색)
            width: 출력 이미지 너비
            height: 출력 이미지 높이

        Returns:
            FluxResult with inpainted image
        """
        payload = {
            "prompt": prompt,
            "image": _image_to_base64(image),
            "mask": _image_to_base64(mask, is_mask=True),
            # guidance 22: 중립 캔버스 방식과 함께 프롬프트를 강하게 따르도록 상향
            # prompt_upsampling=False: 입력 이미지를 분석해 원본 장면을 재묘사하지 않도록 끔
            "steps": 40,
            "guidance": 16,
            "prompt_upsampling": False,
            "output_format": "png",
            "safety_tolerance": 2,
        }
        # width/height는 Fill API 스펙의 핵심 필드가 아니므로 기본적으로 제외한다.
        # 다만 호출부 시그니처 호환을 위해 인자는 유지한다.
        _ = width
        _ = height
        return self._submit_and_poll(
            endpoint="flux-pro-1.0-fill",
            payload=payload,
            cost_key="flux-pro-1.0-fill",
            log_label="flux-pro-1.0-fill inpaint",
            max_wait=180,
        )

    def _submit_and_poll(
        self,
        *,
        endpoint: str,
        payload: dict,
        cost_key: str,
        log_label: str,
        max_wait: int = 90,
    ) -> FluxResult:
        if not self.api_key:
            return FluxResult(
                image=None,
                success=False,
                generation_time=0.0,
                cost=0.0,
                error="FLUX_API_KEY가 설정되지 않았습니다.",
            )

        start_time = time.time()

        try:
            logger.info("[Flux] %s 시작", log_label)
            response = requests.post(
                f"{self.base_url}/v1/{endpoint}",
                headers={
                    "x-key": self.api_key,
                    "Content-Type": "application/json",
                    "accept": "application/json",
                },
                json=payload,
                timeout=self.timeout,
            )

            if not response.ok:
                response_body = response.text[:500]
                error_msg = f"Flux API 실패: HTTP {response.status_code} - {response_body}"
                logger.error("[Flux] %s", error_msg)
                return FluxResult(
                    image=None,
                    success=False,
                    generation_time=time.time() - start_time,
                    cost=0.0,
                    error=error_msg,
                )

            body = response.json()
            polling_url = body.get("polling_url")
            if not polling_url:
                return FluxResult(
                    image=None,
                    success=False,
                    generation_time=time.time() - start_time,
                    cost=0.0,
                    error="polling_url을 가져올 수 없습니다.",
                )

            image = self._poll_result(
                polling_url,
                max_wait=max_wait,
            )
            if image is None:
                return FluxResult(
                    image=None,
                    success=False,
                    generation_time=time.time() - start_time,
                    cost=self.costs.get(cost_key, 0.0),
                    error="Flux 결과 폴링 실패 또는 타임아웃",
                )

            generation_time = time.time() - start_time
            cost = self.costs.get(cost_key, 0.0)
            logger.info("[Flux] ✅ %s 완료 (%.1f초, $%.4f)", log_label, generation_time, cost)
            return FluxResult(
                image=image,
                success=True,
                generation_time=generation_time,
                cost=cost,
            )

        except requests.exceptions.Timeout:
            return FluxResult(
                image=None,
                success=False,
                generation_time=time.time() - start_time,
                cost=0.0,
                error="Flux API 타임아웃",
            )
        except Exception as exc:
            logger.error("[Flux] API 오류: %s", exc, exc_info=True)
            return FluxResult(
                image=None,
                success=False,
                generation_time=time.time() - start_time,
                cost=0.0,
                error=f"Flux API 오류: {exc}",
            )

    def _poll_result(
        self,
        polling_url: str,
        max_wait: int = 90,
        poll_interval: float = 2.0,
    ) -> Optional[Image.Image]:
        start = time.time()
        last_status = None

        while time.time() - start < max_wait:
            try:
                response = requests.get(
                    polling_url,
                    headers={
                        "x-key": self.api_key,
                        "accept": "application/json",
                    },
                    timeout=15,
                )
                if not response.ok:
                    logger.warning("[Flux] Poll failed: HTTP %s", response.status_code)
                    time.sleep(poll_interval)
                    continue

                result = response.json()
                status = str(result.get("status") or "").strip()
                normalized_status = status.lower()

                if status != last_status:
                    logger.info(
                        "[Flux] Poll status changed: %s",
                        json.dumps(result, ensure_ascii=False),
                    )
                    last_status = status

                if normalized_status == "ready":
                    result_obj = result.get("result") or {}
                    image_url = (
                        result_obj.get("sample")
                        or result_obj.get("image_url")
                        or result_obj.get("url")
                        or result.get("sample")
                        or result.get("image_url")
                        or result.get("url")
                    )
                    if image_url:
                        image_response = requests.get(image_url, timeout=20)
                        if image_response.ok:
                            image = Image.open(io.BytesIO(image_response.content))
                            return image.convert("RGB")
                        logger.warning("[Flux] Ready image download failed: HTTP %s", image_response.status_code)
                    return None
                if normalized_status in {"error", "request moderated", "failed", "content_moderated"}:
                    logger.error("[Flux] Task failed: %s - %s", status, result)
                    return None

                time.sleep(poll_interval)
            except Exception as exc:
                logger.warning("[Flux] Poll error: %s", exc)
                time.sleep(poll_interval)

        return None


def _image_to_base64(image: Image.Image, *, is_mask: bool = False) -> str:
    converted = image.convert("L") if is_mask else image.convert("RGB")
    buffer = io.BytesIO()
    converted.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")
