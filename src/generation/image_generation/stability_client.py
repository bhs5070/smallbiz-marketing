import base64
import io
import time
from dataclasses import dataclass
from typing import Optional

import requests
from PIL import Image

from src.generation.image_generation.config import (
    aspect_ratio_templates,
    generation_config,
)
from src.utils.config import settings
from src.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class StabilityImageResult:
    image_bytes: bytes
    seed: Optional[int]
    finish_reason: Optional[str]


class StabilityImageClient:
    def __init__(self) -> None:
        self.api_key = settings.STABILITY_API_KEY
        self.api_host = settings.STABILITY_API_HOST.rstrip("/")
        self.timeout = settings.STABILITY_API_TIMEOUT
        self.text_engine = settings.STABILITY_TEXT_TO_IMAGE_ENGINE
        self.image_engine = settings.STABILITY_IMAGE_TO_IMAGE_ENGINE

        if not self.api_key:
            raise ValueError("STABILITY_API_KEY가 설정되지 않았습니다.")

    def _make_request_with_retry(
        self,
        url: str,
        headers: dict,
        max_retries: int = 2,
        backoff_base: float = 1.5,
        **kwargs,
    ) -> requests.Response:
        """재시도 로직이 포함된 요청"""
        last_exception = None

        for attempt in range(max_retries + 1):
            try:
                response = requests.post(
                    url,
                    headers=headers,
                    timeout=self.timeout,
                    **kwargs,
                )

                # 성공
                if response.ok:
                    return response

                # 4xx 에러는 재시도 불가 (클라이언트 에러)
                if 400 <= response.status_code < 500:
                    return response

                # 5xx 에러는 재시도 (서버 에러)
                if attempt < max_retries:
                    wait_time = backoff_base**attempt
                    logger.warning(
                        f"Stability API 요청 실패 (시도 {attempt + 1}/{max_retries + 1}). "
                        f"{wait_time:.1f}초 후 재시도합니다. Status: {response.status_code}"
                    )
                    time.sleep(wait_time)
                    continue

                return response

            except requests.exceptions.Timeout as e:
                last_exception = e
                if attempt < max_retries:
                    wait_time = backoff_base**attempt
                    logger.warning(
                        f"Stability API 타임아웃 (시도 {attempt + 1}/{max_retries + 1}). "
                        f"{wait_time:.1f}초 후 재시도합니다."
                    )
                    time.sleep(wait_time)
                    continue
                raise

            except Exception as e:
                last_exception = e
                raise

        # 최대 재시도 실패
        if last_exception:
            raise last_exception
        return response

    def text_to_image(
        self,
        *,
        prompt: str,
        style: str,
        aspect_ratio: str,
        steps: int,
    ) -> StabilityImageResult:
        width, height = aspect_ratio_templates.get_size(aspect_ratio)
        payload = {
            "text_prompts": [{"text": prompt}],
            "cfg_scale": generation_config.DEFAULT_GUIDANCE_SCALE,
            "height": height,
            "width": width,
            "samples": 1,
            "steps": max(10, steps),
            "style_preset": _map_style_preset(style),
        }
        negative_prompt = generation_config.get_negative_prompt(style)
        if negative_prompt:
            payload["text_prompts"].append({"text": negative_prompt, "weight": -1})

        response = self._make_request_with_retry(
            url=f"{self.api_host}/v1/generation/{self.text_engine}/text-to-image",
            headers=_json_headers(self.api_key),
            json=payload,
            max_retries=2,
        )
        return _parse_generation_response(response)

    def image_to_image(
        self,
        *,
        prompt: str,
        style: str,
        reference_image: Image.Image,
        aspect_ratio: str,
        strength: float,
        steps: int,
    ) -> StabilityImageResult:
        prepared_image = _prepare_init_image(reference_image, aspect_ratio)
        image_bytes, content_type = _encode_image(prepared_image)
        response = self._make_request_with_retry(
            url=f"{self.api_host}/v1/generation/{self.image_engine}/image-to-image",
            headers=_multipart_headers(self.api_key),
            files={"init_image": ("input.png", image_bytes, content_type)},
            data={
                "text_prompts[0][text]": prompt,
                "text_prompts[1][text]": generation_config.get_negative_prompt(style),
                "text_prompts[1][weight]": "-1",
                "init_image_mode": "IMAGE_STRENGTH",
                "image_strength": f"{_clamp_strength(strength):.2f}",
                "cfg_scale": str(generation_config.DEFAULT_GUIDANCE_SCALE),
                "samples": "1",
                "steps": str(max(10, steps)),
                "style_preset": _map_style_preset(style),
            },
            max_retries=2,
        )
        return _parse_generation_response(response)

    def image_to_image_masking(
        self,
        *,
        prompt: str,
        style: str,
        init_image: Image.Image,
        mask_image: Image.Image,
        aspect_ratio: str,
        steps: int,
    ) -> StabilityImageResult:
        prepared_init = _prepare_init_image(init_image, aspect_ratio)
        prepared_mask = _prepare_mask_image(mask_image, prepared_init.size)
        init_bytes, init_content_type = _encode_image(prepared_init)
        mask_bytes, mask_content_type = _encode_image(prepared_mask)
        response = requests.post(
            f"{self.api_host}/v1/generation/{self.image_engine}/image-to-image/masking",
            headers=_multipart_headers(self.api_key),
            files={
                "init_image": ("input.png", init_bytes, init_content_type),
                "mask_image": ("mask.png", mask_bytes, mask_content_type),
            },
            data={
                "text_prompts[0][text]": prompt,
                "text_prompts[1][text]": generation_config.get_negative_prompt(style),
                "text_prompts[1][weight]": "-1",
                "mask_source": "MASK_IMAGE_WHITE",
                "cfg_scale": str(generation_config.DEFAULT_GUIDANCE_SCALE),
                "samples": "1",
                "steps": str(max(10, steps)),
                "style_preset": _map_style_preset(style),
            },
            timeout=self.timeout,
        )
        return _parse_generation_response(response)

    def remove_background(self, image: Image.Image) -> Image.Image:
        """
        Stability AI API를 사용하여 배경 제거

        Args:
            image: 배경을 제거할 이미지

        Returns:
            배경이 제거된 PNG 이미지 (투명 배경)

        Raises:
            RuntimeError: API 호출 실패 시
        """
        logger.info("[Stability] 배경 제거 API 호출 중...")

        # 이미지를 바이트로 변환
        image_bytes, _ = _encode_image(image)

        # Stability AI v2beta remove-background API 호출
        response = self._make_request_with_retry(
            url="https://api.stability.ai/v2beta/stable-image/edit/remove-background",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "image/*"  # Stability API 요구사항
            },
            files={"image": ("input.png", image_bytes, "image/png")},
            data={"output_format": "png"},
            max_retries=2,
        )

        if not response.ok:
            error_msg = response.text.strip() or f"HTTP {response.status_code}"
            logger.error(f"[Stability] 배경 제거 실패: {error_msg}")
            raise RuntimeError(f"Stability 배경 제거 실패: {error_msg}")

        # PNG 바이트를 PIL Image로 변환
        result_image = Image.open(io.BytesIO(response.content))
        logger.info("[Stability] ✅ 배경 제거 완료")

        return result_image


def _json_headers(api_key: str) -> dict:
    return {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


def _multipart_headers(api_key: str) -> dict:
    return {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }


def _map_style_preset(style: str) -> str:
    presets = {
        "realistic": "photographic",
        "ultra_realistic": "photographic",
        "semi_realistic": "cinematic",
        "anime": "anime",
    }
    return presets.get(style, "photographic")


def _encode_image(image: Image.Image) -> tuple[bytes, str]:
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGB")
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue(), "image/png"


def _prepare_init_image(image: Image.Image, aspect_ratio: str) -> Image.Image:
    target_width, target_height = aspect_ratio_templates.get_size(aspect_ratio)
    source = image.convert("RGB")
    if source.size == (target_width, target_height):
        return source

    resized = source.copy()
    resized.thumbnail((target_width, target_height), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (target_width, target_height), _dominant_background_color(source))
    offset_x = (target_width - resized.width) // 2
    offset_y = (target_height - resized.height) // 2
    canvas.paste(resized, (offset_x, offset_y))
    return canvas


def _prepare_mask_image(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    mask = image.convert("L")
    if mask.size == size:
        return mask
    return mask.resize(size, Image.Resampling.LANCZOS)


def _dominant_background_color(image: Image.Image) -> tuple[int, int, int]:
    reduced = image.resize((1, 1), Image.Resampling.BILINEAR)
    return reduced.getpixel((0, 0))


def _parse_generation_response(response: requests.Response) -> StabilityImageResult:
    if not response.ok:
        detail = response.text.strip() or f"HTTP {response.status_code}"
        raise RuntimeError(f"Stability API 요청 실패: {detail}")

    payload = response.json()
    artifacts = payload.get("artifacts") or []
    if not artifacts:
        raise RuntimeError("Stability API 응답에 artifacts가 없습니다.")

    artifact = artifacts[0]
    base64_image = artifact.get("base64")
    if not base64_image:
        raise RuntimeError("Stability API 응답에 이미지 데이터가 없습니다.")

    return StabilityImageResult(
        image_bytes=base64.b64decode(base64_image),
        seed=artifact.get("seed"),
        finish_reason=artifact.get("finishReason"),
    )


def _clamp_strength(value: float) -> float:
    return max(0.05, min(0.9, value))
