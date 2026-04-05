"""
소상공인 광고 이미지 생성기 (Template-based)

rembg + PIL 기반의 빠르고 저렴한 광고 이미지 생성
- 비용: $0 (rembg 성공 시) / $0.004 (Stability fallback 시)
- 속도: 2-3초
- 품질: Production-ready, 한국어 텍스트 완벽 지원

작성자: 배현석
작성일: 2026-03-19
"""

import io
import time
import gc
import base64
import json
from pathlib import Path
from typing import Any, Dict, Literal, Optional, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
import numpy as np

from src.generation.image_generation.stability_client import StabilityImageClient
from src.utils.config import settings
from src.utils.logging import get_logger

try:
    from rembg import remove as rembg_remove
    REMBG_AVAILABLE = True
except ImportError:
    REMBG_AVAILABLE = False
    rembg_remove = None

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

logger = get_logger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_STORAGE_DIR = _PROJECT_ROOT / "data" / "ad_images"
DEFAULT_STORAGE_DIR.mkdir(parents=True, exist_ok=True)

_INPAINT_ACCEPT_SCORE = 0.52
_INPAINT_EARLY_ACCEPT_SCORE = 0.78
_INPAINT_REJECT_SCORE = 0.40
_TEXT_CLEAN_GATE_SCORE = 0.55


class AdImageGenerator:
    """
    소상공인 광고 이미지 생성기

    Pipeline:
    1. 제품 이미지 배경 제거 (rembg → Stability fallback)
    2. 이미지 보정 (PIL - 명도/채도/선명도)
    3. 템플릿 합성 (PIL - 레이아웃/배경)
    4. 텍스트 오버레이 (GPT-4o-mini + PIL)

    Cost: ~$0-0.005/image
    - rembg (배경 제거): $0 (로컬)
    - Stability AI (fallback): $0.004
    - GPT-4o-mini: ~$0.0001
    - PIL processing: Free (local)

    Speed: 2-3 seconds
    """

    def __init__(self):
        # Stability는 필요할 때만 로드 (fallback용)
        self._stability = None

        if OpenAI and settings.OPENAI_API_KEY:
            self.openai = OpenAI(api_key=settings.OPENAI_API_KEY, timeout=20.0, max_retries=1)
        else:
            self.openai = None

    def _get_stability_client(self) -> StabilityImageClient:
        """Lazy loading of Stability client"""
        if self._stability is None:
            self._stability = StabilityImageClient()
        return self._stability

    def _remove_background(self, image: Image.Image) -> Tuple[Image.Image, float]:
        """
        배경 제거 (rembg 우선, 실패 시 Stability API fallback)

        Returns:
            (배경 제거된 이미지, 비용)
        """
        # 1차 시도: rembg (무료, 로컬)
        if REMBG_AVAILABLE:
            try:
                logger.info("[AdGenerator] rembg로 배경 제거 시도 중... (무료)")

                # PIL Image를 bytes로 변환
                img_byte_arr = io.BytesIO()
                image.save(img_byte_arr, format='PNG')
                img_byte_arr.seek(0)

                # rembg 실행
                output = rembg_remove(img_byte_arr.read())

                # bytes를 PIL Image로 변환
                result_image = Image.open(io.BytesIO(output))

                # 메모리 정리 (8GB RAM 최적화)
                del output
                gc.collect()

                logger.info("[AdGenerator] ✅ rembg 배경 제거 성공! (비용: $0)")
                return result_image, 0.0

            except Exception as e:
                logger.warning(f"[AdGenerator] rembg 실패, Stability API로 전환: {e}")
                # 메모리 정리
                gc.collect()
        else:
            logger.info("[AdGenerator] rembg 사용 불가, Stability API 사용")

        # 2차 시도: Stability API (유료 fallback)
        try:
            logger.info("[AdGenerator] Stability API로 배경 제거 중... ($0.004)")
            stability = self._get_stability_client()
            result_image = stability.remove_background(image)
            logger.info("[AdGenerator] ✅ Stability 배경 제거 성공! (비용: $0.004)")
            return result_image, 0.004
        except Exception as e:
            logger.error(f"[AdGenerator] Stability 배경 제거도 실패: {e}")
            raise RuntimeError(f"배경 제거 실패: {e}")

    def _create_mask_from_nobg(self, image_with_alpha: Image.Image) -> Image.Image:
        """
        배경 제거된 이미지에서 마스크 생성

        Args:
            image_with_alpha: 알파 채널이 있는 이미지 (rembg 결과)

        Returns:
            마스크 이미지 (배경=흰색 255, 제품=검은색 0)
        """
        if image_with_alpha.mode != "RGBA":
            logger.warning("[AdGenerator] 이미지에 알파 채널이 없습니다. RGBA로 변환 시도")
            image_with_alpha = image_with_alpha.convert("RGBA")

        alpha = image_with_alpha.split()[3]
        alpha_np = np.array(alpha, dtype=np.uint8)

        # 제품과 맞닿은 가장자리까지 과도하게 다시 그리면 blur band가 생기기 쉬워서,
        # 제품 주변은 더 넓게 보호하고 프레임 외곽도 일부 보존한다.
        product_region = alpha_np > 32
        protected = product_region.copy()

        try:
            import cv2  # type: ignore

            h, w = alpha_np.shape
            # erode: 제품 보호 영역을 1-2px 안쪽으로 침식
            # → Flux가 제품 가장자리까지 배경을 생성하여 white halo 방지
            # post-composite에서 원본 제품을 다시 올리므로 제품 훼손 없음
            erode_size = max(3, int(min(h, w) * 0.005))
            if erode_size % 2 == 0:
                erode_size += 1
            erode_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (erode_size, erode_size))
            protected = cv2.erode(product_region.astype(np.uint8), erode_kernel, iterations=1) > 0

            # 프레임 외곽 보호를 줄여 가장자리 배경도 일관되게 생성
            border_margin = max(12, int(min(h, w) * 0.04))
            preserve_border = np.zeros((h, w), dtype=bool)
            preserve_border[:border_margin, :] = True
            preserve_border[-border_margin:, :] = True
            preserve_border[:, :border_margin] = True
            preserve_border[:, -border_margin:] = True
            protected = np.logical_or(protected, preserve_border)
        except Exception:
            pass

        editable = np.where(protected, 0, 255).astype(np.uint8)
        # 반경을 최소화해 경계를 선명하게 유지 – 큰 blur는 Flux Fill이 경계 주변을 뭉개는 원인
        mask = Image.fromarray(editable, mode="L").filter(ImageFilter.GaussianBlur(radius=1))

        logger.info("[AdGenerator] 마스크 생성 완료")
        return mask

    def _generate_background_prompt(
        self,
        template_style: str,
        background_description: Optional[str] = None,
    ) -> str:
        """
        배경 프롬프트 생성 (제품 이름 언급 없이 배경만 묘사)

        Args:
            template_style: 템플릿 스타일
            background_description: 사용자 지정 배경 설명 (우선순위 높음)

        Returns:
            배경 생성 프롬프트
        """
        no_text_clause = " no text, no signage, no watermark."

        # 사용자 지정 배경이 있으면 우선 사용
        if background_description:
            cleaned = " ".join((background_description or "").split()).strip()
            if cleaned:
                return cleaned + no_text_clause

        # 템플릿 스타일별 기본 프롬프트
        style_prompts = {
            "simple": "clean white background, natural lighting, studio setting, minimal and modern",
            "discount": "warm wooden table background, soft natural light, cozy cafe atmosphere",
            "new_menu": "marble countertop background, bright studio lighting, premium modern kitchen",
            "seasonal": "natural wood table, warm sunlight from window, cozy warm atmosphere",
        }

        prompt = style_prompts.get(template_style, style_prompts["simple"])
        prompt += no_text_clause
        logger.info(f"[AdGenerator] 배경 프롬프트 생성: {prompt}")
        return prompt

    def _build_inpaint_prompt_variants(self, prompt: str) -> list[str]:
        """긍정 묘사 중심의 inpainting 프롬프트 변형을 생성한다.

        Flux Fill은 부정어("no X")보다 구체적인 장면 묘사에 잘 반응하므로,
        원하는 배경을 적극적으로 묘사하는 방식으로 작성한다.
        """
        prompt_lower = prompt.lower()
        if "marble" in prompt_lower:
            surface_desc = "polished light marble tabletop"
        elif "glass" in prompt_lower:
            surface_desc = "clear glass tabletop"
        elif "wooden" in prompt_lower or "wood" in prompt_lower:
            surface_desc = "warm wooden tabletop with natural grain"
        else:
            surface_desc = "clean tabletop surface"

        grounding_clause = (
            "product resting directly on the table surface with natural shadow and visible contact point, "
            "stable grounded placement"
        )

        quality_clause = (
            "professional product photography, sharp focus throughout the frame, "
            "consistent lighting across the entire scene, smooth continuous background, "
            "natural contact shadow under the product"
        )

        variants = [
            (
                f"{prompt}, {surface_desc} in the foreground center, "
                f"{grounding_clause}, "
                "soft natural daylight from the side, sharp focus throughout entire scene, "
                "clear detailed background, "
                f"single cohesive scene composition, {quality_clause}"
            ),
            (
                f"{prompt}, {grounding_clause}, product grounded on {surface_desc} with realistic shadow, "
                "warm ambient interior lighting, sharp focus on both product and background, "
                "clear detailed surroundings, "
                f"premium commercial advertisement style, {quality_clause}"
            ),
            (
                f"{prompt}, hero product on {surface_desc}, "
                f"{grounding_clause}, "
                "clean minimalist surroundings, even studio-quality illumination, "
                "sharp background details, "
                f"smooth tonal transitions at frame edges, {quality_clause}"
            ),
        ]
        deduped: list[str] = []
        seen = set()
        for variant in variants:
            normalized = " ".join(variant.split()).strip()
            if normalized and normalized not in seen:
                deduped.append(normalized)
                seen.add(normalized)
        return deduped

    def _score_inpaint_candidate(
        self,
        image: Image.Image,
        *,
        original_prompt: str,
        original_image: Optional[Image.Image] = None,
        relaxed_text_gate: bool = False,
    ) -> Tuple[float, Dict[str, float]]:
        heuristic_text_cleanliness = self._estimate_margin_text_cleanliness(image)
        heuristic_gate = 0.15 if relaxed_text_gate else 0.35
        if heuristic_text_cleanliness < heuristic_gate:
            logger.info(
                "[AdGenerator] 휴리스틱 텍스트 게이트 탈락 text_cleanliness=%.3f (gate=%.2f, relaxed=%s)",
                heuristic_text_cleanliness, heuristic_gate, relaxed_text_gate,
            )
            return 0.0, {
                "support_surface": 0.0,
                "grounding": 0.0,
                "text_cleanliness": heuristic_text_cleanliness,
                "prop_realism": 0.0,
                "clutter_level": 0.0,
                "product_focus": 0.0,
                "background_coherence": 0.0,
                "edge_cleanliness": 0.0,
                "request_match": 0.0,
                "background_change": 0.0,
                "ad_quality": 0.0,
            }

        if not self.openai:
            return self._fallback_heuristic_candidate_score(
                heuristic_text_cleanliness,
                original_prompt=original_prompt,
                original_image=original_image,
                candidate_image=image,
            )

        try:
            reduced = image.convert("RGB").copy()
            reduced.thumbnail((512, 512), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            reduced.save(buffer, format="PNG")
            encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")

            response = self.openai.chat.completions.create(
                model="gpt-4o-mini",
                response_format={"type": "json_object"},
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You evaluate generated product-ad background edits. "
                            "Return JSON with numeric keys support_surface, grounding, text_cleanliness, "
                            "prop_realism, clutter_level, product_focus, background_coherence, edge_cleanliness, request_match, background_change, ad_quality, total_score. "
                            "support_surface: is there a clear support surface or grounded base under the product. "
                            "grounding: does the product look naturally placed on that surface. "
                            "text_cleanliness: no hallucinated text, watermark, random letters, or fake typography in the background. "
                            "Ignore any real logo or printed text that already belongs to the uploaded product itself, "
                            "such as branding printed on the cup or package. Only penalize newly hallucinated text outside the product. "
                            + (
                                "IMPORTANT: For indoor scenes like cafes, restaurants, or kitchens, "
                                "small menu boards, chalkboard signs, or decorative text on walls are NATURAL "
                                "and should NOT reduce text_cleanliness. Only penalize clearly nonsensical, "
                                "garbled, or hallucinated text (random letters, gibberish words). "
                                if relaxed_text_gate else ""
                            ) +
                            "prop_realism: any extra background props should look plausible, undistorted, and visually coherent. "
                            "clutter_level: higher score means the image stays clean, uncluttered, and compositionally controlled. "
                            "product_focus: higher score means the product remains the clear hero subject and is not visually overshadowed. "
                            "background_coherence: higher score means the background is spatially continuous and natural, "
                            "with no pasted paper-board look, no geometric cutout shapes, and no broken edge fragments. "
                            "Penalize isolated pasted-looking objects, abrupt edge crops, unnaturally blurred fragments, "
                            "and objects that do not blend into the cafe scene. "
                            "edge_cleanliness: higher score means there are no smeared blur bands, stretched patches, "
                            "washed-out blurry slabs, or horizontal streak artifacts near the image borders. "
                            "request_match: higher score means the edited background clearly follows the user's requested scene change "
                            "such as cafe context, visible tabletop/support surface, and requested environment style. "
                            "background_change: higher score means the background changed enough from the likely plain original scene, "
                            "rather than staying too similar to the source image background. "
                            "ad_quality: overall premium commercial image quality. "
                            "Each score should be 0.0 to 1.0. total_score should be the weighted overall score."
                        ),
                    },
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": f"Original request: {original_prompt}"},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/png;base64,{encoded}",
                                    "detail": "low",
                                },
                            },
                        ],
                    },
                ],
                max_tokens=220,
                temperature=0.0,
            )
            payload = json.loads(response.choices[0].message.content)
            support_surface = float(payload.get("support_surface", 0.0) or 0.0)
            grounding = float(payload.get("grounding", 0.0) or 0.0)
            gpt_text_cleanliness = float(payload.get("text_cleanliness", 0.0) or 0.0)
            # GPT가 텍스트 오염을 명확히 감지(≤0.1)하면 GPT 판단을 신뢰
            # 휴리스틱은 단순 픽셀 분석이라 텍스트를 놓칠 수 있음
            if gpt_text_cleanliness <= 0.1:
                text_cleanliness = gpt_text_cleanliness
            else:
                text_cleanliness = max(gpt_text_cleanliness, heuristic_text_cleanliness)
            prop_realism = float(payload.get("prop_realism", 0.0) or 0.0)
            clutter_level = float(payload.get("clutter_level", 0.0) or 0.0)
            product_focus = float(payload.get("product_focus", 0.0) or 0.0)
            background_coherence = float(payload.get("background_coherence", 0.0) or 0.0)
            edge_cleanliness = float(payload.get("edge_cleanliness", 0.0) or 0.0)
            request_match = float(payload.get("request_match", 0.0) or 0.0)
            background_change = float(payload.get("background_change", 0.0) or 0.0)
            ad_quality = float(payload.get("ad_quality", 0.0) or 0.0)

            heuristic_change = self._estimate_background_change(original_image, image)
            background_change = max(background_change, heuristic_change)

            score = (
                support_surface * 0.13
                + grounding * 0.14
                + text_cleanliness * 0.15
                + prop_realism * 0.09
                + clutter_level * 0.06
                + product_focus * 0.12
                + background_coherence * 0.14
                + edge_cleanliness * 0.11
                + request_match * 0.10
                + background_change * 0.12
                + ad_quality * 0.04
            )
            # 실내 배경(카페 등)은 자연스러운 텍스트 요소가 있을 수 있으므로 게이트 비활성화
            # text_cleanliness는 가중 점수에만 반영하고 score=0.0 킬러로 사용하지 않음
            if not relaxed_text_gate and text_cleanliness < _TEXT_CLEAN_GATE_SCORE:
                score = 0.0
                logger.info(
                    "[AdGenerator] 텍스트 게이트 탈락 (text_cleanliness=%.3f < %.2f, relaxed=%s)",
                    text_cleanliness, _TEXT_CLEAN_GATE_SCORE, relaxed_text_gate,
                )
            if request_match < 0.45:
                score -= 0.15
            if background_change < 0.35:
                score -= 0.18
            if text_cleanliness < 0.15:
                score -= 0.08
            if prop_realism < 0.30:
                score -= 0.06
            if product_focus < 0.40:
                score -= 0.08
            if background_coherence < 0.45:
                score -= 0.12
            if edge_cleanliness < 0.45:
                score -= 0.12
            if clutter_level < 0.25:
                score -= 0.04
            if support_surface < 0.40:
                score -= 0.05
            score = max(0.0, min(1.0, score))
            payload["computed_score"] = round(score, 4)
            logger.info("[AdGenerator] 후보 평가 점수: %.3f payload=%s", score, payload)
            return score, {
                "support_surface": support_surface,
                "grounding": grounding,
                "text_cleanliness": text_cleanliness,
                "prop_realism": prop_realism,
                "clutter_level": clutter_level,
                "product_focus": product_focus,
                "background_coherence": background_coherence,
                "edge_cleanliness": edge_cleanliness,
                "request_match": request_match,
                "background_change": background_change,
                "ad_quality": ad_quality,
            }
        except Exception as exc:
            logger.warning("[AdGenerator] 후보 평가 실패: %s", exc)
            return self._fallback_heuristic_candidate_score(
                heuristic_text_cleanliness,
                original_prompt=original_prompt,
                original_image=original_image,
                candidate_image=image,
            )

    def _fallback_heuristic_candidate_score(
        self,
        heuristic_text_cleanliness: float,
        *,
        original_prompt: str,
        original_image: Optional[Image.Image],
        candidate_image: Image.Image,
    ) -> Tuple[float, Dict[str, float]]:
        request_match = self._estimate_request_match(original_prompt)
        background_change = self._estimate_background_change(original_image, candidate_image)
        metrics = {
            "support_surface": 0.7,
            "grounding": 0.68,
            "text_cleanliness": heuristic_text_cleanliness,
            "prop_realism": 0.62,
            "clutter_level": 0.62,
            "product_focus": 0.82,
            "background_coherence": 0.58,
            "edge_cleanliness": 0.58,
            "request_match": request_match,
            "background_change": background_change,
            "ad_quality": 0.62,
        }
        score = (
            metrics["support_surface"] * 0.13
            + metrics["grounding"] * 0.14
            + metrics["text_cleanliness"] * 0.15
            + metrics["prop_realism"] * 0.09
            + metrics["clutter_level"] * 0.06
            + metrics["product_focus"] * 0.12
            + metrics["background_coherence"] * 0.14
            + metrics["edge_cleanliness"] * 0.11
            + metrics["request_match"] * 0.10
            + metrics["background_change"] * 0.12
            + metrics["ad_quality"] * 0.04
        )
        if metrics["text_cleanliness"] < _TEXT_CLEAN_GATE_SCORE:
            score = 0.0
        if metrics["request_match"] < 0.45:
            score -= 0.15
        if metrics["background_change"] < 0.35:
            score -= 0.18
        score = max(0.0, min(1.0, score))
        logger.info("[AdGenerator] 휴리스틱 후보 평가 점수: %.3f metrics=%s", score, metrics)
        return score, metrics

    def _estimate_request_match(self, original_prompt: str) -> float:
        prompt = (original_prompt or "").lower()
        score = 0.45
        if "table" in prompt or "surface" in prompt or "tabletop" in prompt:
            score += 0.15
        if "cafe" in prompt or "interior" in prompt:
            score += 0.15
        if "natural light" in prompt or "daylight" in prompt:
            score += 0.05
        return max(0.0, min(1.0, score))

    def _estimate_background_change(
        self,
        original_image: Optional[Image.Image],
        candidate_image: Image.Image,
    ) -> float:
        if original_image is None:
            return 0.6

        try:
            original = original_image.convert("RGB").resize(candidate_image.size, Image.Resampling.LANCZOS)
            original_np = np.asarray(original, dtype=np.float32)
            candidate_np = np.asarray(candidate_image.convert("RGB"), dtype=np.float32)
            diff = np.abs(original_np - candidate_np).mean() / 255.0
            # 배경은 바뀌되 제품 자체가 유지되는 게 이상적이므로, 아주 작은 변화는 강하게 감점
            return max(0.0, min(1.0, diff * 2.2))
        except Exception:
            return 0.5

    def _estimate_margin_text_cleanliness(self, image: Image.Image) -> float:
        try:
            import cv2  # type: ignore
        except Exception:
            return 0.7

        rgb = np.array(image.convert("RGB"))
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        h, w = gray.shape

        binary = cv2.threshold(gray, 135, 255, cv2.THRESH_BINARY_INV)[1]
        dark_binary = cv2.threshold(gray, 90, 255, cv2.THRESH_BINARY_INV)[1]
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=1)

        margin_mask = np.zeros((h, w), dtype=np.uint8)
        top_h = int(h * 0.22)
        bottom_h = int(h * 0.16)
        side_w = int(w * 0.18)
        margin_mask[:top_h, :] = 255
        margin_mask[h - bottom_h:, :] = 255
        margin_mask[:, :side_w] = 255
        margin_mask[:, w - side_w:] = 255

        protect_x1 = int(w * 0.2)
        protect_x2 = int(w * 0.8)
        protect_y1 = int(h * 0.18)
        protect_y2 = int(h * 0.92)
        margin_mask[protect_y1:protect_y2, protect_x1:protect_x2] = 0

        candidates = cv2.bitwise_and(binary, margin_mask)
        contours, _ = cv2.findContours(candidates, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        suspicious_count = 0
        suspicious_area = 0
        for contour in contours:
            x, y, cw, ch = cv2.boundingRect(contour)
            area = cw * ch
            if area < 20 or area > 12000:
                continue
            if ch < 6 or cw < 6:
                continue
            if ch > int(h * 0.09):
                continue
            aspect = cw / max(ch, 1)
            if aspect < 0.4 or aspect > 18:
                continue
            suspicious_count += 1
            suspicious_area += area

        edge_only_mask = np.zeros((h, w), dtype=np.uint8)
        edge_only_mask[:, :side_w] = 255
        edge_only_mask[:, w - side_w:] = 255
        edge_only_mask[protect_y1:protect_y2, protect_x1:protect_x2] = 0
        edge_candidates = cv2.bitwise_and(dark_binary, edge_only_mask)
        edge_contours, _ = cv2.findContours(edge_candidates, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        large_banner_hits = 0
        for contour in edge_contours:
            x, y, cw, ch = cv2.boundingRect(contour)
            area = cw * ch
            touches_side = x <= side_w or (x + cw) >= (w - side_w)
            if area >= 2500 and touches_side and cw <= int(w * 0.22) and ch >= int(h * 0.14):
                large_banner_hits += 1

        score = 1.0
        score -= min(0.65, suspicious_count * 0.08)
        score -= min(0.45, suspicious_area / float(h * w) * 30.0)
        score -= min(0.6, large_banner_hits * 0.35)
        return max(0.0, min(1.0, score))

    def _repair_edge_artifacts(
        self,
        image: Image.Image,
        *,
        background_prompt: str,
    ) -> Tuple[Image.Image, float]:
        from src.generation.image_generation.flux_client import FluxClient

        width, height = image.size
        border = max(36, int(min(width, height) * 0.07))
        repair_mask = np.zeros((height, width), dtype=np.uint8)
        repair_mask[:border, :] = 255
        repair_mask[-border:, :] = 255
        repair_mask[:, :border] = 255
        repair_mask[:, -border:] = 255
        repair_mask_image = Image.fromarray(repair_mask, mode="L").filter(ImageFilter.GaussianBlur(radius=1))

        repair_prompt = (
            f"{background_prompt}, clean continuous background extending naturally to all frame edges, "
            "smooth tonal transitions, consistent lighting and color palette matching the central scene, "
            "sharp details throughout, professional studio-quality finish"
        )

        flux_client = FluxClient(model="flux-pro-1.1")
        result = flux_client.inpaint_image(
            prompt=repair_prompt,
            image=image.convert("RGB"),
            mask=repair_mask_image,
            width=width,
            height=height,
        )
        if not result.success or result.image is None:
            return image, result.cost
        repaired = self._cleanup_margin_text_artifacts(result.image.convert("RGB"))
        return repaired, result.cost

    def _repair_text_artifacts(
        self,
        image: Image.Image,
        *,
        background_prompt: str,
    ) -> Tuple[Image.Image, float]:
        from src.generation.image_generation.flux_client import FluxClient

        width, height = image.size
        repair_mask = np.zeros((height, width), dtype=np.uint8)
        top_h = int(height * 0.24)
        bottom_h = int(height * 0.18)
        side_w = int(width * 0.20)
        repair_mask[:top_h, :] = 255
        repair_mask[height - bottom_h:, :] = 255
        repair_mask[:, :side_w] = 255
        repair_mask[:, width - side_w:] = 255

        protect_x1 = int(width * 0.22)
        protect_x2 = int(width * 0.78)
        protect_y1 = int(height * 0.14)
        protect_y2 = int(height * 0.94)
        repair_mask[protect_y1:protect_y2, protect_x1:protect_x2] = 0
        repair_mask_image = Image.fromarray(repair_mask, mode="L").filter(ImageFilter.GaussianBlur(radius=1))

        repair_prompt = (
            f"{background_prompt}, clean natural background in the margin regions, "
            "smooth uniform surface texture matching the surrounding scene, "
            "consistent color palette, sharp focus, professional product photography finish"
        )

        flux_client = FluxClient(model="flux-pro-1.1")
        result = flux_client.inpaint_image(
            prompt=repair_prompt,
            image=image.convert("RGB"),
            mask=repair_mask_image,
            width=width,
            height=height,
        )
        if not result.success or result.image is None:
            return image, result.cost
        repaired = self._cleanup_margin_text_artifacts(result.image.convert("RGB"))
        return repaired, result.cost

    def _cleanup_margin_text_artifacts(self, image: Image.Image) -> Image.Image:
        """
        생성형 모델이 가장자리 여백에 그리는 가짜 문자/워터마크 형태를 약하게 제거한다.

        제품 중앙 로고는 건드리지 않기 위해 상단/하단/좌우 여백만 검사한다.
        OCR이 없는 환경을 고려해 보수적인 contour 기반 휴리스틱을 사용한다.
        """
        try:
            import cv2  # type: ignore
        except Exception:
            return image

        rgb = np.array(image.convert("RGB"))
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        h, w = gray.shape

        # 어두운 문자류를 우선 찾는다.
        binary = cv2.threshold(gray, 135, 255, cv2.THRESH_BINARY_INV)[1]
        dark_binary = cv2.threshold(gray, 90, 255, cv2.THRESH_BINARY_INV)[1]

        # 얇은 문자 획을 조금 묶는다.
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=1)

        margin_mask = np.zeros((h, w), dtype=np.uint8)
        top_h = int(h * 0.22)
        bottom_h = int(h * 0.16)
        side_w = int(w * 0.18)
        margin_mask[:top_h, :] = 255
        margin_mask[h - bottom_h:, :] = 255
        margin_mask[:, :side_w] = 255
        margin_mask[:, w - side_w:] = 255

        # 제품 중앙 영역은 보호한다.
        protect_x1 = int(w * 0.2)
        protect_x2 = int(w * 0.8)
        protect_y1 = int(h * 0.18)
        protect_y2 = int(h * 0.92)
        margin_mask[protect_y1:protect_y2, protect_x1:protect_x2] = 0

        candidates = cv2.bitwise_and(binary, margin_mask)
        contours, _ = cv2.findContours(candidates, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        cleanup_mask = np.zeros((h, w), dtype=np.uint8)
        for contour in contours:
            x, y, cw, ch = cv2.boundingRect(contour)
            area = cw * ch

            # 텍스트/워터마크류에 가까운 작은-중간 크기 컴포넌트만 선택
            if area < 20 or area > 12000:
                continue
            if ch < 6 or cw < 6:
                continue
            if ch > int(h * 0.09):
                continue

            aspect = cw / max(ch, 1)
            if aspect < 0.4 or aspect > 18:
                continue

            pad = 6
            x1 = max(0, x - pad)
            y1 = max(0, y - pad)
            x2 = min(w, x + cw + pad)
            y2 = min(h, y + ch + pad)
            cleanup_mask[y1:y2, x1:x2] = 255

        # 좌우 가장자리에 붙는 큰 배너형 아티팩트만 추가 제거한다.
        # 상하 모서리는 과도하게 지우면 기하학적 얼룩이 생기기 쉬워서 제외한다.
        edge_only_mask = np.zeros((h, w), dtype=np.uint8)
        edge_only_mask[:, :side_w] = 255
        edge_only_mask[:, w - side_w:] = 255
        edge_only_mask[protect_y1:protect_y2, protect_x1:protect_x2] = 0

        edge_candidates = cv2.bitwise_and(dark_binary, edge_only_mask)
        edge_contours, _ = cv2.findContours(edge_candidates, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in edge_contours:
            x, y, cw, ch = cv2.boundingRect(contour)
            area = cw * ch
            touches_side = x <= side_w or (x + cw) >= (w - side_w)
            if area < 2500:
                continue
            if touches_side and cw <= int(w * 0.22) and ch >= int(h * 0.14):
                pad = 18
            else:
                continue

            x1 = max(0, x - pad)
            y1 = max(0, y - pad)
            x2 = min(w, x + cw + pad)
            y2 = min(h, y + ch + pad)
            cleanup_mask[y1:y2, x1:x2] = 255

        if cleanup_mask.sum() == 0:
            return image

        inpainted = cv2.inpaint(rgb, cleanup_mask, 5, cv2.INPAINT_TELEA)
        logger.info("[AdGenerator] 여백 텍스트 아티팩트 후처리 적용")
        return Image.fromarray(inpainted)

    def generate_ad(
        self,
        product_image: Image.Image,
        menu_name: str,
        price: Optional[int] = None,
        tagline: Optional[str] = None,
        template_style: Literal["simple", "discount", "new_menu", "seasonal"] = "simple",
        aspect_ratio: Literal["1:1", "4:3", "16:9", "9:16"] = "1:1",
        background_color: Optional[Tuple[int, int, int]] = None,
        background_mode: str = "solid",
        background_description: Optional[str] = None,
        text_overlay: bool = True,
        storage_dir: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """
        광고 이미지 생성

        Args:
            product_image: 제품 이미지 (메뉴 사진)
            menu_name: 메뉴명 (예: "딸기라떼")
            price: 가격 (예: 6500)
            tagline: 부가 문구 (예: "신메뉴 출시")
            template_style: 템플릿 스타일
                - "simple": 깔끔한 배경 + 제품 강조
                - "discount": 할인/프로모션 강조
                - "new_menu": 신메뉴 출시
                - "seasonal": 계절 한정
            aspect_ratio: 종횡비
                - "1:1": Instagram Feed, Naver Place
                - "4:3": Naver Place 세부
                - "16:9": 배달 앱, YouTube
                - "9:16": Instagram Story
            background_color: 배경색 (RGB), None이면 자동 생성
            storage_dir: 저장 디렉토리

        Returns:
            {
                "success": bool,
                "image_path": str,
                "filename": str,
                "width": int,
                "height": int,
                "generation_time": float,
                "cost": float,
                "error": str | None
            }
        """
        start_time = time.time()
        storage_dir = storage_dir or DEFAULT_STORAGE_DIR

        try:
            # Step 1: 배경 제거 (rembg 우선, Stability fallback)
            logger.info("[AdGenerator] Step 1/4: 배경 제거 중...")
            product_nobg, cost = self._remove_background(product_image)

            # Step 2: 이미지 보정 (PIL)
            logger.info("[AdGenerator] Step 2/4: 이미지 보정 중...")
            product_enhanced = self._enhance_product(product_nobg)

            # Step 3: 템플릿 합성 (PIL or Flux Inpainting)
            logger.info("[AdGenerator] Step 3/4: 템플릿 합성 중...")
            composed, bg_cost = self._compose_template(
                product=product_enhanced,
                original_image=product_image,  # Inpainting용 원본 이미지
                template_style=template_style,
                aspect_ratio=aspect_ratio,
                background_color=background_color,
                background_mode=background_mode,
                background_description=background_description,
            )
            cost += bg_cost

            if background_mode == "ai" and not text_overlay:
                composed = self._cleanup_margin_text_artifacts(composed)

            # Step 4: 텍스트 오버레이 (GPT-4o-mini + PIL)
            logger.info("[AdGenerator] Step 4/4: 텍스트 오버레이 중...")
            if text_overlay and (menu_name or price or tagline):
                text_data = {}
                if menu_name:
                    text_data["menu_name"] = menu_name
                if price:
                    text_data["price"] = f"{price:,}원"
                if tagline:
                    text_data["tagline"] = tagline

                final_image, caption_cost = self._add_text_overlay(
                    image=composed,
                    text_data=text_data,
                    template_style=template_style,
                )
                cost += caption_cost
            else:
                logger.info("[AdGenerator] 텍스트 오버레이 건너뛰기")
                final_image = composed

            # 저장
            logger.info("[AdGenerator] 이미지 저장 중...")
            image_path, filename = self._save_image(
                image=final_image,
                storage_dir=storage_dir,
                menu_name=menu_name,
            )

            generation_time = time.time() - start_time

            logger.info(
                f"[AdGenerator] ✅ 광고 이미지 생성 완료 "
                f"(비용: ${cost:.4f}, 시간: {generation_time:.1f}초)"
            )

            return {
                "success": True,
                "image_path": str(image_path),
                "filename": filename,
                "width": final_image.width,
                "height": final_image.height,
                "generation_time": generation_time,
                "cost": cost,
                "error": None,
            }

        except Exception as e:
            logger.error(f"[AdGenerator] 이미지 생성 실패: {e}", exc_info=True)
            return {
                "success": False,
                "image_path": None,
                "filename": None,
                "width": None,
                "height": None,
                "generation_time": time.time() - start_time,
                "cost": 0.0,
                "error": str(e),
            }

    def _enhance_product(self, image: Image.Image) -> Image.Image:
        """
        제품 이미지 보정 (PIL)

        - 색상 향상 (채도 +20%)
        - 선명도 향상
        - 대비 조정

        Free (local processing)
        """
        # RGB로 변환 (보정을 위해)
        rgb = image.convert("RGB")

        # 색상 향상 (채도 +20%)
        enhancer = ImageEnhance.Color(rgb)
        rgb = enhancer.enhance(1.2)

        # 선명도 향상
        enhancer = ImageEnhance.Sharpness(rgb)
        rgb = enhancer.enhance(1.15)

        # 대비 조정
        enhancer = ImageEnhance.Contrast(rgb)
        rgb = enhancer.enhance(1.05)

        # RGBA로 다시 변환 (알파 채널 유지)
        enhanced = rgb.convert("RGBA")
        if image.mode == "RGBA":
            enhanced.putalpha(image.split()[3])

        return enhanced

    def _compose_template(
        self,
        product: Image.Image,
        original_image: Image.Image,
        template_style: str,
        aspect_ratio: str,
        background_color: Optional[Tuple[int, int, int]] = None,
        background_mode: str = "solid",
        background_description: Optional[str] = None,
    ) -> Tuple[Image.Image, float]:
        """
        템플릿 합성 (PIL or Flux Inpainting)

        Args:
            product: 배경 제거 + 보정된 제품 이미지 (알파 채널 있음)
            original_image: 원본 제품 이미지 (Inpainting용)
            template_style: 템플릿 스타일
            aspect_ratio: 종횡비
            background_color: 배경색 (solid 모드용)
            background_mode: "solid" 또는 "ai"
            background_description: 배경 설명 (ai 모드용)

        Returns:
            (composed_image, cost)
        """
        # 종횡비별 크기 계산
        sizes = {
            "1:1": (1024, 1024),
            "4:3": (1152, 896),
            "16:9": (1344, 768),
            "9:16": (768, 1344),
        }
        canvas_width, canvas_height = sizes.get(aspect_ratio, (1024, 1024))
        bg_cost = 0.0

        # 배경 생성 (AI or 단색)
        if background_mode == "ai":
            # 1차: Flux 2 Pro (프롬프트 기반 이미지 편집 — Kontext Pro 대체)
            try:
                logger.info("[AdGenerator] Flux 2 Pro로 배경 편집 시도 중...")
                composed, bg_cost = self._flux2_background(
                    original_image=original_image,
                    template_style=template_style,
                    canvas_width=canvas_width,
                    canvas_height=canvas_height,
                    background_description=background_description,
                )
                return composed, bg_cost
            except Exception as e:
                logger.warning("[AdGenerator] Flux 2 Pro 실패, Fill Pro fallback: %s", e)

            # 2차 fallback: Fill Pro 인페인팅 (마스크 기반)
            try:
                logger.info("[AdGenerator] Flux Fill Pro Inpainting fallback...")
                composed, bg_cost = self._inpaint_background(
                    original_image=original_image,
                    product_nobg=product,
                    template_style=template_style,
                    canvas_width=canvas_width,
                    canvas_height=canvas_height,
                    background_description=background_description,
                )
                return composed, bg_cost
            except Exception as e:
                logger.warning("[AdGenerator] Fill Pro도 실패, t2i fallback: %s", e)

            # 3차 fallback: t2i + paste
            logger.warning("[AdGenerator] 최종 Fallback: AI 배경 생성 후 제품 합성")
            background, bg_cost = self._generate_ai_background(
                width=canvas_width,
                height=canvas_height,
                description=background_description or "clean studio background",
            )
            composed = self._compose_product_on_background(
                background=background,
                product=product,
                template_style=template_style,
            )
            return composed, bg_cost
        else:
            # 단색/그라데이션 배경 생성
            if background_color is None:
                # 스타일별 기본 배경색
                default_colors = {
                    "simple": (245, 245, 247),  # 밝은 회색
                    "discount": (255, 235, 235),  # 연한 빨강
                    "new_menu": (235, 245, 255),  # 연한 파랑
                    "seasonal": (255, 248, 235),  # 연한 노랑
                }
                background_color = default_colors.get(template_style, (245, 245, 247))

            # 그라데이션 배경 생성
            canvas = self._create_gradient_background(
                width=canvas_width,
                height=canvas_height,
                color=background_color,
                template_style=template_style,
            )

        return (
            self._compose_product_on_background(
                background=canvas,
                product=product,
                template_style=template_style,
            ),
            bg_cost,
        )

    @staticmethod
    def _resize_with_letterbox(
        image: Image.Image,
        target_w: int,
        target_h: int,
    ) -> Tuple[Image.Image, Tuple[int, int]]:
        """비율을 유지하며 letterbox padding으로 캔버스에 맞춘다.

        Returns:
            (letterboxed_image, (offset_x, offset_y))
        """
        img = image.copy()
        img.thumbnail((target_w, target_h), Image.Resampling.LANCZOS)

        # 패딩 색상: 이미지 실제 가장자리(테두리 5%) 평균색 사용
        # 전체 평균이 아니라 가장자리 픽셀을 써야 letterbox 경계가 원본 배경과 자연스럽게 이어짐
        rgb_img = image.convert("RGB")
        w_orig, h_orig = rgb_img.size
        border_w = max(1, int(w_orig * 0.05))
        border_h = max(1, int(h_orig * 0.05))
        import numpy as _np
        arr = _np.array(rgb_img, dtype=_np.float32)
        edge_pixels = _np.concatenate([
            arr[:border_h, :].reshape(-1, 3),
            arr[-border_h:, :].reshape(-1, 3),
            arr[:, :border_w].reshape(-1, 3),
            arr[:, -border_w:].reshape(-1, 3),
        ], axis=0)
        mean_color = edge_pixels.mean(axis=0)
        bg_color = (int(mean_color[0]), int(mean_color[1]), int(mean_color[2]))

        canvas = Image.new("RGB", (target_w, target_h), bg_color)
        offset_x = (target_w - img.width) // 2
        offset_y = (target_h - img.height) // 2
        canvas.paste(img, (offset_x, offset_y))
        return canvas, (offset_x, offset_y)

    @staticmethod
    def _resize_mask_with_letterbox(
        mask: Image.Image,
        target_w: int,
        target_h: int,
        pad_offset: Tuple[int, int],
        *,
        original_size: Tuple[int, int],
    ) -> Image.Image:
        """마스크를 원본 이미지와 동일한 letterbox 변환으로 정렬한다.

        padding 영역은 흰색(255, 편집 가능)으로 채운다.
        """
        # 원본→letterbox 내부 영역 크기 계산
        inner_w = target_w - 2 * pad_offset[0]
        inner_h = target_h - 2 * pad_offset[1]
        # inner 영역이 0 이하이면 단순 resize fallback
        if inner_w <= 0 or inner_h <= 0:
            return mask.convert("L").resize((target_w, target_h), Image.Resampling.LANCZOS)

        mask_resized = mask.convert("L").resize((inner_w, inner_h), Image.Resampling.LANCZOS)
        # 배경(padding) 영역은 편집 가능 = 흰색(255)
        canvas = Image.new("L", (target_w, target_h), 255)
        canvas.paste(mask_resized, pad_offset)
        return canvas

    def _flux2_background(
        self,
        original_image: Image.Image,
        template_style: str,
        canvas_width: int,
        canvas_height: int,
        background_description: Optional[str] = None,
    ) -> Tuple[Image.Image, float]:
        """Flux 2 Pro를 사용한 프롬프트 기반 배경 편집.

        Kontext Pro 대체. 마스크 없이 프롬프트만으로 배경 변경.
        최신 모델로 더 나은 프롬프트 이해력과 제품 보존 기대.
        """
        from src.generation.image_generation.flux_client import FluxClient

        flux_client = FluxClient(model="flux-pro-1.1")
        base_prompt = self._generate_background_prompt(
            template_style=template_style,
            background_description=background_description,
        )

        prompts = [
            (
                f"Change only the background to: {base_prompt}. "
                "Keep the product exactly as it is, do not modify the product at all. "
                "Product naturally placed on a table surface with a realistic contact shadow. "
                "Sharp focus on everything, professional product photography."
            ),
            (
                f"Replace the background with: {base_prompt}. "
                "Preserve the product completely unchanged. "
                "Product grounded on the surface with a natural shadow. "
                "Even lighting, sharp details throughout the entire image."
            ),
        ]

        best_image: Optional[Image.Image] = None
        best_score = float("-inf")
        best_metrics: Dict[str, float] = {}
        total_cost = 0.0

        for index, prompt in enumerate(prompts, start=1):
            logger.info(
                "[AdGenerator] Flux 2 Pro 편집 시작 (후보 %s/%s)",
                index, len(prompts),
            )
            result = flux_client.edit_image_v2(
                prompt=prompt,
                input_image=original_image,
                width=canvas_width,
                height=canvas_height,
            )
            total_cost += result.cost

            if not result.success or result.image is None:
                logger.warning("[AdGenerator] Flux 2 Pro 후보 %s 실패: %s", index, result.error)
                continue

            candidate = result.image.convert("RGB")
            candidate = self._cleanup_margin_text_artifacts(candidate)
            score, metrics = self._score_kontext_candidate(
                candidate,
                original_prompt=prompt,
                original_image=original_image,
            )

            if score > best_score:
                best_score = score
                best_image = candidate
                best_metrics = metrics

            if score >= _INPAINT_EARLY_ACCEPT_SCORE:
                logger.info("[AdGenerator] Flux 2 Pro 고품질 후보 확보(%.3f), 조기 종료", score)
                break

        if best_image is None or best_score < _INPAINT_REJECT_SCORE:
            error_msg = f"Flux 2 Pro 품질 기준 미달(best_score={best_score:.3f})"
            logger.warning("[AdGenerator] %s", error_msg)
            raise RuntimeError(error_msg)

        if best_score < _INPAINT_ACCEPT_SCORE:
            logger.warning(
                "[AdGenerator] Flux 2 Pro 중간 품질 조건부 채택: %.3f", best_score,
            )

        logger.info(
            "[AdGenerator] ✅ Flux 2 Pro 완료 (최고점: %.3f, 비용: $%.4f)",
            best_score, total_cost,
        )
        return best_image, total_cost

    def _kontext_background(
        self,
        original_image: Image.Image,
        template_style: str,
        aspect_ratio: str,
        background_description: Optional[str] = None,
    ) -> Tuple[Image.Image, float]:
        """
        Flux Kontext Pro를 사용한 배경 편집

        마스크 없이 원본 이미지 전체를 편집하여 배경만 변경.
        Fill Pro 대비 장점: 마스크 불필요, 높은 배경 일관성, 텍스트 환각 적음.

        Args:
            original_image: 원본 제품 이미지
            template_style: 템플릿 스타일
            aspect_ratio: 종횡비
            background_description: 사용자 지정 배경 설명

        Returns:
            (edited_image, cost)
        """
        from src.generation.image_generation.flux_client import FluxClient

        flux_client = FluxClient(model="flux-pro-1.1")
        base_prompt = self._generate_background_prompt(
            template_style=template_style,
            background_description=background_description,
        )

        kontext_prompts = self._build_kontext_prompts(base_prompt)
        best_image: Optional[Image.Image] = None
        best_score = float("-inf")
        best_metrics: Dict[str, float] = {}
        total_cost = 0.0

        for index, prompt in enumerate(kontext_prompts, start=1):
            logger.info(
                "[AdGenerator] Kontext Pro 편집 시작 (후보 %s/%s, 프롬프트: %s)",
                index, len(kontext_prompts), prompt,
            )
            result = flux_client.edit_image(
                prompt=prompt,
                input_image=original_image,
                aspect_ratio=aspect_ratio,
            )
            total_cost += result.cost

            if not result.success or result.image is None:
                logger.warning("[AdGenerator] Kontext Pro 후보 %s 실패: %s", index, result.error)
                continue

            candidate = result.image.convert("RGB")
            candidate = self._cleanup_margin_text_artifacts(candidate)
            score, metrics = self._score_kontext_candidate(
                candidate,
                original_prompt=prompt,
                original_image=original_image,
            )

            if score > best_score:
                best_score = score
                best_image = candidate
                best_metrics = metrics

            if score >= _INPAINT_EARLY_ACCEPT_SCORE:
                logger.info("[AdGenerator] Kontext Pro 고품질 후보 확보(%.3f), 조기 종료", score)
                break

        if best_image is None or best_score < _INPAINT_REJECT_SCORE:
            error_msg = f"Kontext Pro 품질 기준 미달(best_score={best_score:.3f})"
            logger.warning("[AdGenerator] %s", error_msg)
            raise RuntimeError(error_msg)

        if best_score < _INPAINT_ACCEPT_SCORE:
            logger.warning(
                "[AdGenerator] Kontext Pro 중간 품질 조건부 채택: %.3f", best_score,
            )

        logger.info(
            "[AdGenerator] ✅ Kontext Pro 완료 (최고점: %.3f, 비용: $%.4f)",
            best_score, total_cost,
        )
        return best_image, total_cost

    def _build_kontext_prompts(self, base_prompt: str) -> list[str]:
        """Kontext Pro용 프롬프트 변형 생성.

        Kontext Pro는 이미지 편집 모델이므로 "배경을 변경하라"는 지시를 명확히 하고,
        제품은 그대로 유지하라는 지시를 포함한다.
        """
        variants = [
            (
                f"Change only the background to: {base_prompt}. "
                "Keep the product exactly as it is. "
                "Product naturally placed on a table surface with a realistic contact shadow. "
                "Sharp focus on everything, professional product photography."
            ),
            (
                f"Replace the background with: {base_prompt}. "
                "Preserve the product completely unchanged. "
                "Product grounded on the surface with a natural shadow. "
                "Even lighting, sharp details throughout the entire image."
            ),
        ]
        return variants

    def _score_kontext_candidate(
        self,
        image: Image.Image,
        *,
        original_prompt: str,
        original_image: Optional[Image.Image] = None,
    ) -> Tuple[float, Dict[str, float]]:
        """Kontext Pro 후보를 평가한다.

        기존 _score_inpaint_candidate에 product_preservation 메트릭을 추가하여
        제품 변형이 심한 결과를 거부한다.
        """
        # Kontext Pro는 휴리스틱 사전 게이트를 적용하지 않는다.
        # 제품 브랜드 텍스트와 카페 인테리어 요소가 오탐되는 문제가 있으므로
        # GPT-4o-mini 평가만으로 텍스트 오염 여부를 판단한다.
        heuristic_text_cleanliness = self._estimate_margin_text_cleanliness(image)
        logger.info(
            "[AdGenerator] Kontext 휴리스틱 text_cleanliness=%.3f (참고용, 게이트 미적용)",
            heuristic_text_cleanliness,
        )

        if not self.openai:
            score, metrics = self._fallback_heuristic_candidate_score(
                heuristic_text_cleanliness,
                original_prompt=original_prompt,
                original_image=original_image,
                candidate_image=image,
            )
            metrics["product_preservation"] = 0.7
            return score, metrics

        try:
            reduced = image.convert("RGB").copy()
            reduced.thumbnail((512, 512), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            reduced.save(buffer, format="PNG")
            encoded_candidate = base64.b64encode(buffer.getvalue()).decode("utf-8")

            # 원본 이미지도 인코딩하여 비교 평가
            orig_reduced = original_image.convert("RGB").copy() if original_image else None
            encoded_original = ""
            if orig_reduced:
                orig_reduced.thumbnail((512, 512), Image.Resampling.LANCZOS)
                orig_buf = io.BytesIO()
                orig_reduced.save(orig_buf, format="PNG")
                encoded_original = base64.b64encode(orig_buf.getvalue()).decode("utf-8")

            messages = [
                {
                    "role": "system",
                    "content": (
                        "You evaluate AI-edited product advertisement images. "
                        "The original product image was edited to change the background. "
                        "Return JSON with numeric keys (0.0-1.0): "
                        "product_preservation, support_surface, grounding, text_cleanliness, "
                        "background_coherence, edge_cleanliness, request_match, background_change, ad_quality. "
                        "product_preservation: does the product look IDENTICAL to the original? "
                        "Check shape, color, label, logo, transparency — any visible alteration scores low. "
                        "support_surface: clear support surface under the product. "
                        "grounding: product naturally placed on the surface. "
                        "text_cleanliness: no hallucinated text/letters/signs in the background. "
                        "Ignore text that belongs to the original product itself (brand labels on cup/package). "
                        "background_coherence: background is spatially natural and consistent. "
                        "edge_cleanliness: no blur bands, smeared edges, or artifacts at product-background boundary. "
                        "request_match: background matches the requested scene. "
                        "background_change: background changed enough from the original. "
                        "ad_quality: overall commercial quality."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"Original product image:"},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{encoded_original}",
                                "detail": "low",
                            },
                        },
                        {"type": "text", "text": f"Edited result (prompt: {original_prompt}):"},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{encoded_candidate}",
                                "detail": "low",
                            },
                        },
                    ] if encoded_original else [
                        {"type": "text", "text": f"Edited result (prompt: {original_prompt}):"},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{encoded_candidate}",
                                "detail": "low",
                            },
                        },
                    ],
                },
            ]

            response = self.openai.chat.completions.create(
                model="gpt-4o-mini",
                response_format={"type": "json_object"},
                messages=messages,
                max_tokens=220,
                temperature=0.0,
            )
            payload = json.loads(response.choices[0].message.content)

            product_preservation = float(payload.get("product_preservation", 0.0) or 0.0)
            support_surface = float(payload.get("support_surface", 0.0) or 0.0)
            grounding = float(payload.get("grounding", 0.0) or 0.0)
            # Kontext Pro는 GPT 판단만 신뢰 (휴리스틱 오버라이드 없음)
            text_cleanliness = float(payload.get("text_cleanliness", 0.0) or 0.0)
            background_coherence = float(payload.get("background_coherence", 0.0) or 0.0)
            edge_cleanliness = float(payload.get("edge_cleanliness", 0.0) or 0.0)
            request_match = float(payload.get("request_match", 0.0) or 0.0)
            background_change = float(payload.get("background_change", 0.0) or 0.0)
            ad_quality = float(payload.get("ad_quality", 0.0) or 0.0)

            heuristic_change = self._estimate_background_change(original_image, image)
            background_change = max(background_change, heuristic_change)

            score = (
                product_preservation * 0.18
                + support_surface * 0.10
                + grounding * 0.12
                + text_cleanliness * 0.10
                + background_coherence * 0.14
                + edge_cleanliness * 0.10
                + request_match * 0.12
                + background_change * 0.08
                + ad_quality * 0.06
            )

            # 제품 변형이 심하면 무조건 거부
            if product_preservation < 0.4:
                score = 0.0
                logger.warning(
                    "[AdGenerator] Kontext 제품 변형 심각 (product_preservation=%.3f) → 거부",
                    product_preservation,
                )
            # Kontext Pro는 카페 등 실내 배경의 자연스러운 텍스트 요소를 허용
            # text_cleanliness 게이트: 0.55 → 0.3 (완화)
            _KONTEXT_TEXT_GATE = 0.30
            if text_cleanliness < _KONTEXT_TEXT_GATE:
                score = 0.0
                logger.warning(
                    "[AdGenerator] Kontext 텍스트 오염 (text_cleanliness=%.3f < %.2f) → 거부",
                    text_cleanliness, _KONTEXT_TEXT_GATE,
                )
            if request_match < 0.45:
                score -= 0.15
            if background_change < 0.35:
                score -= 0.18
            score = max(0.0, min(1.0, score))

            metrics = {
                "product_preservation": product_preservation,
                "support_surface": support_surface,
                "grounding": grounding,
                "text_cleanliness": text_cleanliness,
                "background_coherence": background_coherence,
                "edge_cleanliness": edge_cleanliness,
                "request_match": request_match,
                "background_change": background_change,
                "ad_quality": ad_quality,
            }
            logger.info("[AdGenerator] Kontext 후보 평가 점수: %.3f metrics=%s", score, metrics)
            return score, metrics

        except Exception as exc:
            logger.warning("[AdGenerator] Kontext 후보 평가 실패: %s", exc)
            score, metrics = self._fallback_heuristic_candidate_score(
                heuristic_text_cleanliness,
                original_prompt=original_prompt,
                original_image=original_image,
                candidate_image=image,
            )
            metrics["product_preservation"] = 0.7
            return score, metrics

    def _inpaint_background(
        self,
        original_image: Image.Image,
        product_nobg: Image.Image,
        template_style: str,
        canvas_width: int,
        canvas_height: int,
        background_description: Optional[str] = None,
    ) -> Tuple[Image.Image, float]:
        """
        Flux Inpainting을 사용한 배경 생성

        제품은 100% 원본 유지, 배경만 AI로 자연스럽게 생성

        Args:
            original_image: 원본 제품 이미지
            product_nobg: 배경 제거된 제품 이미지 (마스크 생성용)
            template_style: 템플릿 스타일
            canvas_width: 출력 이미지 너비
            canvas_height: 출력 이미지 높이
            background_description: 사용자 지정 배경 설명

        Returns:
            (inpainted_image, cost)
        """
        from src.generation.image_generation.flux_client import FluxClient

        try:
            # Step 1: 원본 이미지를 letterbox 리사이즈 (채점용 픽셀 비교에만 사용)
            original_resized, pad_offset = self._resize_with_letterbox(
                original_image.convert("RGB"), canvas_width, canvas_height,
            )
            logger.info(
                "[AdGenerator] 원본 이미지 letterbox 리사이즈: %sx%s (offset %s)",
                canvas_width, canvas_height, pad_offset,
            )

            # Step 2: 마스크 생성 (배경 제거된 이미지로부터)
            mask = self._create_mask_from_nobg(product_nobg)

            # Step 3: 마스크도 동일한 letterbox 변환으로 정렬 (배경 padding 영역은 편집 가능=흰색)
            mask_resized = self._resize_mask_with_letterbox(
                mask, canvas_width, canvas_height, pad_offset,
                original_size=original_image.size,
            )
            logger.info("[AdGenerator] 마스크 letterbox 리사이즈 완료")

            # Step 3b: 중립 캔버스 생성 — Flux 입력에 원본 배경 문맥을 제거
            # 원본 이미지(스튜디오 회색 등) 그대로 넣으면 Flux가 그 배경을 따라 만들어버림
            # → rembg 결과를 밝은 중립 배경 위에 올려서 Flux가 프롬프트를 적극적으로 따르게 함
            neutral_canvas = Image.new("RGB", (canvas_width, canvas_height), (240, 240, 240))
            prod_rgba = product_nobg.convert("RGBA").copy()
            prod_rgba.thumbnail((canvas_width, canvas_height), Image.Resampling.LANCZOS)
            prod_offset_x = (canvas_width - prod_rgba.width) // 2
            # 제품을 프레임 하단 쪽에 배치하여 테이블 위에 놓인 느낌을 암시
            # 수직 중앙 대신 하단 60% 지점에 제품 하단이 오도록 조정
            bottom_target = int(canvas_height * 0.75)
            prod_offset_y = max(0, bottom_target - prod_rgba.height)
            neutral_canvas.paste(prod_rgba, (prod_offset_x, prod_offset_y), prod_rgba)
            flux_input = neutral_canvas
            logger.info("[AdGenerator] 중립 캔버스 생성 완료 (제품 하단 배치로 테이블 그라운딩 암시)")

            # Step 4: 배경 프롬프트 생성
            base_prompt = self._generate_background_prompt(
                template_style=template_style,
                background_description=background_description,
            )

            prompt_variants = self._build_inpaint_prompt_variants(base_prompt)
            flux_client = FluxClient(model="flux-pro-1.1")
            best_image: Optional[Image.Image] = None
            best_score = float("-inf")
            best_metrics: Dict[str, float] = {}

            _indoor_kw = {"cafe", "카페", "restaurant", "레스토랑", "kitchen", "주방",
                          "interior", "인테리어", "bar", "바", "shop", "매장", "실내",
                          "cozy", "wooden", "marble", "countertop", "table"}
            desc_lower = (background_description or "").lower() + " " + base_prompt.lower()
            is_indoor_scene = any(kw in desc_lower for kw in _indoor_kw)
            if is_indoor_scene:
                logger.info("[AdGenerator] 실내 배경 감지 → 텍스트 게이트 완화 적용")
            total_cost = 0.0
            last_error: Optional[str] = None

            for index, prompt in enumerate(prompt_variants, start=1):
                logger.info(
                    "[AdGenerator] Flux Inpainting 시작 (후보 %s/%s, 프롬프트: %s)",
                    index,
                    len(prompt_variants),
                    prompt,
                )
                result = flux_client.inpaint_image(
                    prompt=prompt,
                    image=flux_input,
                    mask=mask_resized,
                    width=canvas_width,
                    height=canvas_height,
                )
                total_cost += result.cost

                if not result.success or result.image is None:
                    last_error = result.error or "Inpainting 실패"
                    logger.warning("[AdGenerator] Inpainting 후보 %s 실패: %s", index, last_error)
                    continue

                candidate_image = result.image.convert("RGB")
                candidate_image = self._cleanup_margin_text_artifacts(candidate_image)
                score, metrics = self._score_inpaint_candidate(
                    candidate_image,
                    original_prompt=prompt,
                    original_image=original_resized,
                    relaxed_text_gate=is_indoor_scene,
                )
                if score > best_score:
                    best_score = score
                    best_image = candidate_image
                    best_metrics = metrics

                if index == 1 and score >= _INPAINT_EARLY_ACCEPT_SCORE:
                    logger.info("[AdGenerator] 1차 후보 품질 충분(%.3f), 추가 후보 생성을 건너뜁니다", score)
                    break
                if index == 2 and best_score >= _INPAINT_ACCEPT_SCORE:
                    logger.info("[AdGenerator] 2차 후보까지로 품질 기준 충족(%.3f), 3차 후보 생성을 건너뜁니다", best_score)
                    break
                if score >= 0.9:
                    logger.info("[AdGenerator] 높은 점수 후보 확보(%.3f), 조기 종료", score)
                    break

            if best_image is None:
                error_msg = last_error or "Inpainting 후보가 모두 실패했습니다."
                logger.error(f"[AdGenerator] Inpainting 실패: {error_msg}")
                raise RuntimeError(f"Flux Inpainting 실패: {error_msg}")

            if best_image is not None and best_metrics.get("text_cleanliness", 1.0) < _TEXT_CLEAN_GATE_SCORE:
                logger.info(
                    "[AdGenerator] 문자/가짜 문구 제거 2차 패스 실행 text_cleanliness=%.3f",
                    best_metrics.get("text_cleanliness", -1.0),
                )
                repaired_image, repair_cost = self._repair_text_artifacts(
                    best_image,
                    background_prompt=base_prompt,
                )
                total_cost += repair_cost
                repaired_score, repaired_metrics = self._score_inpaint_candidate(
                    repaired_image,
                    original_prompt=f"{base_prompt} text artifact repair pass",
                    original_image=original_resized,
                    relaxed_text_gate=is_indoor_scene,
                )
                effective_repair_gate = 0.0 if is_indoor_scene else _TEXT_CLEAN_GATE_SCORE
                if (
                    repaired_metrics.get("text_cleanliness", 0.0) >= effective_repair_gate
                    and repaired_score >= best_score
                ):
                    logger.info(
                        "[AdGenerator] 문자 제거 2차 패스 채택 %.3f -> %.3f",
                        best_score,
                        repaired_score,
                    )
                    best_image = repaired_image
                    best_score = repaired_score
                    best_metrics = repaired_metrics

            if best_score < _INPAINT_REJECT_SCORE:
                logger.warning(
                    "[AdGenerator] 최고 후보 점수가 낮아 inpaint 결과를 폐기하고 fallback으로 전환합니다: %.3f",
                    best_score,
                )
                raise RuntimeError(
                    f"Flux Inpainting 품질 기준 미달(best_score={best_score:.3f})"
                )
            if best_score < _INPAINT_ACCEPT_SCORE:
                logger.warning(
                    "[AdGenerator] 중간 품질 인페인팅 후보를 조건부 채택합니다: %.3f",
                    best_score,
                )

            if best_image is not None and (
                best_metrics.get("edge_cleanliness", 1.0) < 0.58
                or best_metrics.get("background_coherence", 1.0) < 0.58
            ):
                logger.info(
                    "[AdGenerator] 가장자리/배경 안정성 보정 2차 패스 실행 edge=%.3f coherence=%.3f",
                    best_metrics.get("edge_cleanliness", -1.0),
                    best_metrics.get("background_coherence", -1.0),
                )
                repaired_image, repair_cost = self._repair_edge_artifacts(
                    best_image,
                    background_prompt=base_prompt,
                )
                total_cost += repair_cost
                repaired_score, repaired_metrics = self._score_inpaint_candidate(
                    repaired_image,
                    original_prompt=f"{base_prompt} edge repair pass",
                    original_image=original_resized,
                    relaxed_text_gate=is_indoor_scene,
                )
                # edge repair 결과도 text_cleanliness 체크 — 텍스트 오염 이미지가 높은 점수로 통과하는 것 방지
                repaired_text_clean = repaired_metrics.get("text_cleanliness", 1.0)
                if repaired_text_clean <= 0.1:
                    logger.warning(
                        "[AdGenerator] 2차 가장자리 보정 결과 텍스트 오염 감지 (text_cleanliness=%.3f) → 보정 결과 폐기",
                        repaired_text_clean,
                    )
                elif repaired_score >= best_score:
                    logger.info(
                        "[AdGenerator] 2차 가장자리 보정 채택 %.3f -> %.3f",
                        best_score,
                        repaired_score,
                    )
                    best_image = repaired_image
                    best_score = repaired_score
                    best_metrics = repaired_metrics

            # Post-composite: 인페인팅 결과 위에 원본 제품을 다시 paste
            # → white halo 완전 제거 + 제품 100% 원본 보존
            best_image = best_image.convert("RGB")
            composite_canvas = best_image.copy()
            composite_canvas.paste(prod_rgba, (prod_offset_x, prod_offset_y), prod_rgba)
            best_image = composite_canvas
            logger.info("[AdGenerator] Post-composite 완료 (원본 제품 재합성, halo 제거)")

            logger.info(
                f"[AdGenerator] ✅ Inpainting 완료 "
                f"(후보 최고점: {best_score:.3f}, 비용: ${total_cost:.4f})"
            )

            return best_image, total_cost

        except Exception as e:
            logger.error(f"[AdGenerator] Inpainting 오류: {e}", exc_info=True)
            # Fallback: 배경만 반환하지 말고 제품을 다시 합성해야 한다.
            logger.warning("[AdGenerator] Fallback: AI 배경 생성 후 제품 합성 방식 사용")
            background, bg_cost = self._generate_ai_background(
                width=canvas_width,
                height=canvas_height,
                description=background_description or "clean studio background",
            )
            composed = self._compose_product_on_background(
                background=background,
                product=product_nobg,
                template_style=template_style,
            )
            return composed, bg_cost

    def _generate_ai_background(
        self,
        width: int,
        height: int,
        description: str,
    ) -> Tuple[Image.Image, float]:
        """
        Flux를 사용한 AI 배경 생성

        Args:
            width: 배경 너비
            height: 배경 높이
            description: 배경 설명 (사용자 입력)

        Returns:
            (background_image, cost)
        """
        from src.generation.image_generation.flux_client import FluxClient

        # 배경 프롬프트 생성
        # 사용자 입력에서 배경 관련 키워드 추출
        prompt = self._build_background_prompt(description)

        logger.info(f"[AdGenerator] Flux 배경 프롬프트: {prompt}")

        # Flux로 배경 생성
        flux = FluxClient(model="flux-dev")  # FLUX.1 [dev] - 중간 품질, 안정적
        result = flux.generate_image(
            prompt=prompt,
            width=width,
            height=height,
        )

        if not result.success or result.image is None:
            logger.warning(f"[AdGenerator] Flux 배경 생성 실패, 단색 배경으로 대체: {result.error}")
            # Fallback: 흰색 배경
            bg = Image.new("RGB", (width, height), (255, 255, 255))
            return bg, 0.0

        logger.info(f"[AdGenerator] ✅ Flux 배경 생성 완료 (비용: ${result.cost:.4f})")
        return result.image, result.cost

    def _build_background_prompt(self, user_input: str) -> str:
        """
        사용자 입력에서 배경 프롬프트 생성

        예:
        "배경은 카페 테이블 위" → "Top-down view of wooden cafe table surface..."
        "배경은 나무 위" → "Natural wooden surface texture, top-down view..."
        """
        cleaned_input = " ".join((user_input or "").split()).strip()

        # 키워드 매핑 (표면/텍스처 중심)
        keywords = {
            "카페": "cozy cafe interior with a clear tabletop surface",
            "테이블": "clean tabletop surface",
            "나무": "natural wooden tabletop texture",
            "하늘": "clean sky backdrop",
            "잔디": "natural grass surface",
            "벽": "clean wall background",
            "대리석": "white marble tabletop surface",
            "흰색": "clean white surface",
            "유리": "clear glass tabletop surface",
        }

        prompt_parts = []

        # 키워드 추출
        found_keywords = []
        for kr, en in keywords.items():
            if kr in cleaned_input:
                found_keywords.append(en)

        if cleaned_input:
            prompt_parts.append(cleaned_input)
        if found_keywords:
            prompt_parts.append(", ".join(found_keywords))
        else:
            prompt_parts.append("clean natural support surface and simple background")

        prompt_parts.append(
            "professional product photography, soft natural lighting, "
            "continuous natural background, clear support surface under the product, "
            "stable perspective, clean corners, clean borders, "
            "no text, no signage, no posters, no labels, no watermark, "
            "no signs, no menu board, no writing, no letters, no numbers, no typography, "
            "no blur bands, no smeared edges, no stretched edge artifacts, "
            "natural commercial image quality"
        )

        return ", ".join(part for part in prompt_parts if part)

    def _create_gradient_background(
        self,
        width: int,
        height: int,
        color: Tuple[int, int, int],
        template_style: str,
    ) -> Image.Image:
        """
        그라데이션 배경 생성
        """
        # 단색 배경부터 시작
        bg = Image.new("RGB", (width, height), color)

        # 스타일별 그라데이션 효과
        if template_style in ["discount", "new_menu"]:
            # 상단에서 하단으로 밝아지는 그라데이션
            gradient = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(gradient)

            for y in range(height):
                alpha = int(30 * (1 - y / height))  # 상단 어두움 → 하단 밝음
                draw.rectangle(
                    [(0, y), (width, y + 1)],
                    fill=(0, 0, 0, alpha)
                )

            bg.paste(gradient, (0, 0), gradient)

        return bg

    def _scale_and_position_product(
        self,
        product: Image.Image,
        canvas_size: Tuple[int, int],
        template_style: str,
    ) -> Image.Image:
        """
        제품 스케일링 및 위치 조정
        """
        canvas_width, canvas_height = canvas_size

        # 제품 크기 조정 (캔버스의 50-60%)
        target_size_ratio = 0.55 if template_style == "simple" else 0.50
        target_width = int(canvas_width * target_size_ratio)

        # 비율 유지하면서 리사이즈
        aspect_ratio = product.height / product.width
        target_height = int(target_width * aspect_ratio)

        # 높이 제한 (캔버스의 65% 이하)
        max_height = int(canvas_height * 0.65)
        if target_height > max_height:
            target_height = max_height
            target_width = int(target_height / aspect_ratio)

        scaled = product.resize(
            (target_width, target_height),
            Image.Resampling.LANCZOS
        )

        return scaled

    def _add_drop_shadow(
        self,
        canvas: Image.Image,
        product: Image.Image,
    ) -> Image.Image:
        """
        제품에 그림자 추가
        """
        # 캔버스를 RGBA로 변환
        canvas_rgba = canvas.convert("RGBA")

        # 제품 위치 계산 (중앙 상단)
        product_x = (canvas.width - product.width) // 2
        product_y = int(canvas.height * 0.15)

        # 그림자 레이어 생성
        shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))

        # 제품의 알파 채널 추출
        if product.mode == "RGBA":
            alpha = product.split()[3]

            # 그림자 위치 (약간 아래/오른쪽)
            shadow_offset_x = 10
            shadow_offset_y = 15

            # 그림자 붙이기
            shadow.paste(
                (20, 20, 20, 80),  # 어두운 회색, 투명도 80
                (product_x + shadow_offset_x, product_y + shadow_offset_y),
                alpha
            )

            # 그림자 블러
            shadow = shadow.filter(ImageFilter.GaussianBlur(radius=15))

            # 캔버스에 그림자 합성
            canvas_rgba = Image.alpha_composite(canvas_rgba, shadow)

        return canvas_rgba

    def _compose_product_on_background(
        self,
        background: Image.Image,
        product: Image.Image,
        template_style: str,
    ) -> Image.Image:
        """
        생성된 배경 위에 제품을 중앙 상단 레이아웃으로 다시 합성한다.

        Inpainting 실패 시에도 제품이 사라지지 않도록 공통 합성 경로로 사용한다.
        """
        product_scaled = self._scale_and_position_product(
            product=product,
            canvas_size=(background.width, background.height),
            template_style=template_style,
        )

        canvas_with_shadow = self._add_drop_shadow(
            canvas=background,
            product=product_scaled,
        )

        product_x = (background.width - product_scaled.width) // 2
        product_y = int(background.height * 0.15)

        canvas_with_shadow.paste(
            product_scaled,
            (product_x, product_y),
            product_scaled.split()[3] if product_scaled.mode == "RGBA" else None
        )

        return canvas_with_shadow.convert("RGB")

    def _add_text_overlay(
        self,
        image: Image.Image,
        text_data: Dict[str, str],
        template_style: str,
    ) -> Tuple[Image.Image, float]:
        """
        텍스트 오버레이 (GPT-4o-mini + PIL)

        Returns:
            (final_image, cost)
        """
        # GPT-4o-mini로 레이아웃 분석 (선택)
        if self.openai:
            # TODO: GPT-4o-mini로 최적 레이아웃 계산
            # 현재는 간단한 기본 레이아웃 사용
            cost = 0.0001
        else:
            cost = 0.0

        # 기본 텍스트 레이아웃 (하단 중앙)
        draw = ImageDraw.Draw(image)

        # 폰트 로드 (한글 지원)
        from PIL import ImageFont
        try:
            # AppleSDGothicNeo는 한글을 완벽하게 지원
            font_large = ImageFont.truetype("/System/Library/Fonts/AppleSDGothicNeo.ttc", 70)
            font_medium = ImageFont.truetype("/System/Library/Fonts/AppleSDGothicNeo.ttc", 50)
        except Exception:
            font_large = ImageFont.load_default()
            font_medium = ImageFont.load_default()

        # 텍스트 위치 (하단 중앙)
        y_base = int(image.height * 0.75)

        # 메뉴명
        if "menu_name" in text_data:
            menu_name = text_data["menu_name"]
            bbox = draw.textbbox((0, 0), menu_name, font=font_large)
            text_width = bbox[2] - bbox[0]
            text_x = (image.width - text_width) // 2
            text_y = y_base

            # 텍스트 그림자 (연한 회색)
            draw.text(
                (text_x + 3, text_y + 3),
                menu_name,
                font=font_large,
                fill=(150, 150, 150, 100)
            )

            # 텍스트 (검은색)
            draw.text(
                (text_x, text_y),
                menu_name,
                font=font_large,
                fill=(0, 0, 0)
            )

            y_base += 80

        # 가격
        if "price" in text_data:
            price = text_data["price"]
            bbox = draw.textbbox((0, 0), price, font=font_medium)
            text_width = bbox[2] - bbox[0]
            text_x = (image.width - text_width) // 2
            text_y = y_base

            # 텍스트 (검은색)
            draw.text(
                (text_x, text_y),
                price,
                font=font_medium,
                fill=(0, 0, 0)
            )

        return image, cost

    def _save_image(
        self,
        image: Image.Image,
        storage_dir: Path,
        menu_name: str,
    ) -> Tuple[Path, str]:
        """
        이미지 저장
        """
        storage_dir.mkdir(parents=True, exist_ok=True)

        # 파일명 생성
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        filename = f"ad_{menu_name}_{timestamp}.png"
        image_path = storage_dir / filename

        # 저장
        image.save(image_path, format="PNG", quality=95)

        return image_path, filename
