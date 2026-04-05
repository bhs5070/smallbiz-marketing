from __future__ import annotations

import base64
import io
import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, Literal, Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from src.generation.image_generation.nodes import (
    BackgroundCompositeNode,
    BackgroundRemovalNode,
    ProductLayoutAnalyzerNode,
)
from src.generation.image_generation.config import aspect_ratio_templates
from src.generation.image_generation.flux_client import FluxClient
from src.generation.image_generation.prompt.config_loader import normalize_supported_industry
from src.generation.image_generation.stability_client import StabilityImageClient
from src.utils.config import settings
from src.utils.image import ext_from_content_type, sha256_hex
from src.utils.logging import get_logger

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - optional at runtime
    OpenAI = None

logger = get_logger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_STORAGE_DIR = _PROJECT_ROOT / "data" / "generated"
DEFAULT_STORAGE_DIR.mkdir(parents=True, exist_ok=True)


def _should_use_flux_backend(reference_image: Optional[Image.Image]) -> bool:
    return settings.IMAGE_BACKEND == "flux"


def generate_and_save_image(
    user_input: str,
    style: Literal["realistic", "ultra_realistic", "semi_realistic", "anime"] = "realistic",
    aspect_ratio: Literal["1:1", "3:4", "4:3", "16:9", "9:16"] = "1:1",
    industry: Optional[Literal["cafe", "bakery", "restaurant"]] = None,
    num_inference_steps: int = 30,
    seed: Optional[int] = None,
    filename: Optional[str] = None,
    storage_dir: Optional[Path] = None,
    reference_image: Optional[Image.Image] = None,
    strength: float = 0.6,
    control_type: Literal["canny", "depth", "pose"] = "canny",
    controlnet_conditioning_scale: float = 0.8,
    need_rmbg: bool = False,
    background_inpaint: bool = False,
    scene_regeneration: bool = False,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    start_time = time.time()
    normalized_industry = normalize_supported_industry(industry)
    storage_dir = storage_dir or DEFAULT_STORAGE_DIR

    _ = seed
    _ = filename
    _ = control_type
    _ = controlnet_conditioning_scale

    def emit_progress(event: str, payload: Optional[Dict[str, Any]] = None) -> None:
        if progress_callback:
            progress_callback({"event": event, **(payload or {})})

    try:
        emit_progress(
            "generation_pipeline_start",
            {"generation_type": "image"},
        )
        prompt_result = _build_generation_prompt(
            user_input=user_input,
            style=style,
            industry=normalized_industry,
        )
        prompt = prompt_result["prompt"]
        detected_style = prompt_result["detected_style"]
        result_seed = seed
        emit_progress("prompt_done", {"style": detected_style})

        if _should_use_flux_backend(reference_image):
            flux_client = FluxClient(model=settings.FLUX_MODEL)
            if reference_image is not None:
                emit_progress("image_generation_start", {"method": "flux_edit"})
                flux_prompt = _build_flux_edit_prompt(
                    prompt=prompt,
                    background_inpaint=background_inpaint,
                    need_rmbg=need_rmbg,
                    scene_regeneration=scene_regeneration,
                )
                flux_result = flux_client.edit_image(
                    prompt=flux_prompt,
                    input_image=reference_image,
                    aspect_ratio=aspect_ratio,
                )
                generation_method = "flux-kontext-pro"
            else:
                emit_progress("image_generation_start", {"method": "flux_t2i"})
                flux_result = flux_client.generate_image(
                    prompt=prompt,
                    width=aspect_ratio_templates.get_size(aspect_ratio)[0],
                    height=aspect_ratio_templates.get_size(aspect_ratio)[1],
                    steps=num_inference_steps,
                )
                generation_method = settings.FLUX_MODEL
            if not flux_result.success or flux_result.image is None:
                raise RuntimeError(flux_result.error or "Flux 이미지 생성에 실패했습니다.")
            # PIL Image를 PNG 바이트로 변환
            buffer = io.BytesIO()
            flux_result.image.save(buffer, format="PNG")
            saved_source_bytes = buffer.getvalue()
        else:
            client = StabilityImageClient()
            if reference_image is not None:
                if background_inpaint:
                    try:
                        emit_progress("background_removal_start")
                        api_result = _generate_background_inpaint(
                            client=client,
                            prompt=prompt,
                            style=detected_style,
                            reference_image=reference_image,
                            aspect_ratio=aspect_ratio,
                            steps=num_inference_steps,
                        )
                        generation_method = "inpaint_background"
                        saved_source_bytes = api_result.image_bytes
                        result_seed = api_result.seed
                    except Exception as exc:
                        logger.warning("배경 inpaint 실패, scene/composite로 폴백: %s", exc, exc_info=True)
                        if scene_regeneration:
                            emit_progress("scene_regeneration_start", {"method": "scene_i2i"})
                            api_result = _generate_scene_regeneration(
                                client=client,
                                prompt=prompt,
                                style=detected_style,
                                reference_image=reference_image,
                                aspect_ratio=aspect_ratio,
                                steps=num_inference_steps,
                                strength=strength,
                                emit_progress=emit_progress,
                            )
                            generation_method = "scene_regen_i2i"
                            saved_source_bytes = api_result.image_bytes
                            result_seed = api_result.seed
                        else:
                            emit_progress("background_generation_start", {"method": "t2i"})
                            emit_progress("background_removal_start")
                            composed_bytes = _generate_background_composite(
                                client=client,
                                prompt=prompt,
                                style=detected_style,
                                reference_image=reference_image,
                                aspect_ratio=aspect_ratio,
                                steps=num_inference_steps,
                                emit_progress=emit_progress,
                            )
                            generation_method = "composite"
                            saved_source_bytes = composed_bytes
                elif scene_regeneration:
                    emit_progress("scene_regeneration_start", {"method": "scene_i2i"})
                    api_result = _generate_scene_regeneration(
                        client=client,
                        prompt=prompt,
                        style=detected_style,
                        reference_image=reference_image,
                        aspect_ratio=aspect_ratio,
                        steps=num_inference_steps,
                        strength=strength,
                        emit_progress=emit_progress,
                    )
                    generation_method = "scene_regen_i2i"
                    saved_source_bytes = api_result.image_bytes
                    result_seed = api_result.seed
                elif need_rmbg:
                    try:
                        emit_progress("background_generation_start", {"method": "t2i"})
                        emit_progress("background_removal_start")
                        composed_bytes = _generate_background_composite(
                            client=client,
                            prompt=prompt,
                            style=detected_style,
                            reference_image=reference_image,
                            aspect_ratio=aspect_ratio,
                            steps=num_inference_steps,
                            emit_progress=emit_progress,
                        )
                        generation_method = "composite"
                        saved_source_bytes = composed_bytes
                    except Exception as exc:
                        logger.warning("배경 합성 경로 실패, i2i로 폴백: %s", exc, exc_info=True)
                        emit_progress("image_generation_start", {"method": "i2i_fallback"})
                        api_result = client.image_to_image(
                            prompt=prompt,
                            style=detected_style,
                            reference_image=reference_image,
                            aspect_ratio=aspect_ratio,
                            strength=strength,
                            steps=num_inference_steps,
                        )
                        generation_method = "i2i"
                        saved_source_bytes = api_result.image_bytes
                        result_seed = api_result.seed
                else:
                    emit_progress("image_generation_start", {"method": "i2i"})
                    api_result = client.image_to_image(
                        prompt=prompt,
                        style=detected_style,
                        reference_image=reference_image,
                        aspect_ratio=aspect_ratio,
                        strength=strength,
                        steps=num_inference_steps,
                    )
                    generation_method = "i2i"
                    saved_source_bytes = api_result.image_bytes
                    result_seed = api_result.seed
            else:
                emit_progress("image_generation_start", {"method": "t2i"})
                api_result = client.text_to_image(
                    prompt=prompt,
                    style=detected_style,
                    aspect_ratio=aspect_ratio,
                    steps=num_inference_steps,
                )
                generation_method = "t2i"
                saved_source_bytes = api_result.image_bytes
                result_seed = api_result.seed

        emit_progress("image_save_start")
        image_path, saved_filename, width, height = _save_generated_image(
            image_bytes=saved_source_bytes,
            storage_dir=storage_dir,
        )

        return {
            "success": True,
            "image_path": str(image_path),
            "filename": saved_filename,
            "width": width,
            "height": height,
            "style": detected_style,
            "aspect_ratio": aspect_ratio,
            "industry": normalized_industry,
            "seed": result_seed,
            "generation_time": time.time() - start_time,
            "prompt": prompt,
            "generation_method": generation_method,
            "error": None,
        }
    except Exception as exc:
        logger.error("이미지 생성 실패: %s", exc, exc_info=True)
        return {
            "success": False,
            "image_path": None,
            "filename": filename,
            "width": None,
            "height": None,
            "style": style,
            "aspect_ratio": aspect_ratio,
            "industry": normalized_industry,
            "seed": seed,
            "generation_time": time.time() - start_time,
            "prompt": None,
            "generation_method": "i2i" if reference_image is not None else "t2i",
            "error": str(exc),
        }


def generate_batch_images(
    prompts: list[str],
    style: Literal["realistic", "ultra_realistic", "semi_realistic", "anime"] = "realistic",
    aspect_ratio: Literal["1:1", "3:4", "4:3", "16:9", "9:16"] = "1:1",
    industry: Optional[Literal["cafe", "bakery", "restaurant"]] = None,
    num_inference_steps: int = 30,
    seeds: Optional[list[int]] = None,
    storage_dir: Optional[Path] = None,
) -> list[Dict[str, Any]]:
    if seeds is not None and len(seeds) != len(prompts):
        raise ValueError("seeds 길이와 prompts 길이가 다릅니다.")

    results = []
    for prompt in prompts:
        results.append(
            generate_and_save_image(
                user_input=prompt,
                style=style,
                aspect_ratio=aspect_ratio,
                industry=industry,
                num_inference_steps=num_inference_steps,
                storage_dir=storage_dir,
            )
        )
    return results


def generate_product_composite(
    product_image: Image.Image,
    background_prompt: str,
    style: Literal["realistic", "ultra_realistic", "semi_realistic", "anime"] = "realistic",
    aspect_ratio: Literal["1:1", "3:4", "4:3", "16:9", "9:16"] = "1:1",
    industry: Optional[Literal["cafe", "bakery", "restaurant"]] = None,
    context: Optional[str] = None,
    num_inference_steps: int = 30,
    seed: Optional[int] = None,
    storage_dir: Optional[Path] = None,
    auto_layout: bool = True,
    manual_scale: Optional[float] = None,
    manual_position: Optional[tuple] = None,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    _ = context
    _ = auto_layout
    _ = manual_scale
    _ = manual_position
    return generate_and_save_image(
        user_input=background_prompt,
        style=style,
        aspect_ratio=aspect_ratio,
        industry=industry,
        num_inference_steps=num_inference_steps,
        seed=seed,
        storage_dir=storage_dir,
        reference_image=product_image,
        strength=0.45,
        progress_callback=progress_callback,
    )


def _generate_background_composite(
    *,
    client: StabilityImageClient,
    prompt: str,
    style: str,
    reference_image: Image.Image,
    aspect_ratio: str,
    steps: int,
    emit_progress: Callable[[str, Optional[Dict[str, Any]]], None],
) -> bytes:
    background_prompt = _build_composite_background_prompt(prompt)
    removal_node = BackgroundRemovalNode()
    removed = removal_node.process({"image": reference_image.convert("RGB")})
    emit_progress("background_removal_done")

    foreground = _trim_transparent_bounds(removed["foreground"])
    background, scale, position = _select_background_and_layout(
        client=client,
        prompt=background_prompt,
        original_context=prompt,
        style=style,
        aspect_ratio=aspect_ratio,
        steps=steps,
        foreground=foreground,
    )

    emit_progress("composite_start")
    composite_node = BackgroundCompositeNode()
    composite = composite_node.process(
        {
            "foreground": foreground,
            "background": background,
            "position": position,
            "scale": scale,
        }
    )["image"]
    composite = _postprocess_composite(
        background=background,
        foreground=foreground,
        composite=composite,
        scale=scale,
        position=position,
    )

    out = io.BytesIO()
    composite.save(out, format="PNG")
    return out.getvalue()


def _generate_background_inpaint(
    *,
    client: StabilityImageClient,
    prompt: str,
    style: str,
    reference_image: Image.Image,
    aspect_ratio: str,
    steps: int,
):
    removal_node = BackgroundRemovalNode()
    removed = removal_node.process({"image": reference_image.convert("RGB")})
    product_mask = removed["mask"].convert("L")
    background_mask = Image.eval(product_mask, lambda px: 255 - px)
    background_mask = background_mask.filter(ImageFilter.MaxFilter(size=9))
    background_mask = background_mask.filter(ImageFilter.GaussianBlur(radius=5))
    inpaint_prompt = (
        f"{prompt}\n\n"
        "Realistic premium café advertising scene with a solid support surface directly under the drink. "
        "Warm ambient lighting, consistent tonal palette across the full frame, "
        "natural contact shadow, smooth background transitions, professional product photography quality."
    )
    return client.image_to_image_masking(
        prompt=inpaint_prompt,
        style=style if style != "semi_realistic" else "ultra_realistic",
        init_image=reference_image.convert("RGB"),
        mask_image=background_mask,
        aspect_ratio=aspect_ratio,
        steps=max(30, steps),
    )


def _generate_scene_regeneration(
    *,
    client: StabilityImageClient,
    prompt: str,
    style: str,
    reference_image: Image.Image,
    aspect_ratio: str,
    steps: int,
    strength: float,
    emit_progress: Callable[[str, Optional[Dict[str, Any]]], None],
):
    product_profile = _describe_reference_product(reference_image)
    prompt_variants = [
        (
            f"{prompt}\n\n"
            f"Featured product description: {product_profile}\n"
            "Create one cohesive premium cafe advertisement photo. "
            "Show the featured drink naturally placed on a real foreground table or counter. "
            "The result must look like one professionally photographed marketing image, not a collage or cut-out composite."
        ),
        (
            f"{prompt}\n\n"
            f"Featured product description: {product_profile}\n"
            "Generate a complete commercial scene around this product. "
            "Use a close foreground cafe table reserved for the hero drink. "
            "Preserve the product identity and mood, but regenerate the entire scene as one realistic photograph."
        ),
        (
            f"{prompt}\n\n"
            f"Featured product description: {product_profile}\n"
            "Create a polished marketing photo where this drink sits naturally on an empty hero table in the lower foreground. "
            "Keep the clear glass, dark iced coffee tone, ice cubes, and premium cafe mood. "
            "Do not recreate the original studio background."
        ),
    ]

    best_result = None
    best_score = float("-inf")

    for index, prompt_variant in enumerate(prompt_variants, start=1):
        emit_progress("scene_candidate_start", {"candidate": index})
        api_result = client.text_to_image(
            prompt=prompt_variant,
            style=style if style != "semi_realistic" else "ultra_realistic",
            aspect_ratio=aspect_ratio,
            steps=max(28, steps),
        )
        score = _score_scene_regeneration_candidate(
            image_bytes=api_result.image_bytes,
            original_prompt=prompt,
        )
        emit_progress("scene_candidate_done", {"candidate": index, "score": round(score, 2)})
        if score > best_score:
            best_result = api_result
            best_score = score

    assert best_result is not None
    return best_result


def _describe_reference_product(reference_image: Image.Image) -> str:
    fallback = (
        "a transparent glass of iced Americano with dark brown coffee, visible ice cubes, "
        "clean cafe product photography, premium and realistic"
    )
    if OpenAI is None or not settings.OPENAI_API_KEY:
        return fallback
    try:
        client = OpenAI(api_key=settings.OPENAI_API_KEY)
        reduced = reference_image.convert("RGB").copy()
        reduced.thumbnail((512, 512), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        reduced.save(buffer, format="PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Describe the uploaded product for image generation. "
                        "Return JSON with one key named product_profile. "
                        "Keep it short, visual, and concrete. Focus on beverage type, container, color, ice, label, and overall premium mood."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Describe this product for a realistic cafe advertising scene."},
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
            max_tokens=160,
            temperature=0.1,
        )
        payload = json.loads(response.choices[0].message.content)
        profile = str(payload.get("product_profile", "")).strip()
        return profile or fallback
    except Exception as exc:
        logger.warning("reference product description failed: %s", exc)
        return fallback


def _score_scene_regeneration_candidate(
    *,
    image_bytes: bytes,
    original_prompt: str,
) -> float:
    if OpenAI is None or not settings.OPENAI_API_KEY:
        return 0.0
    try:
        client = OpenAI(api_key=settings.OPENAI_API_KEY)
        encoded = base64.b64encode(image_bytes).decode("utf-8")
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You evaluate generated advertising images. "
                        "Score whether the main drink looks naturally integrated into the scene, "
                        "grounded on a real support surface, and suitable for portfolio-quality marketing output. "
                        "Return JSON with numeric keys integration, support_surface, ad_quality, and total_score."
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
            max_tokens=200,
            temperature=0.0,
        )
        payload = json.loads(response.choices[0].message.content)
        return float(payload.get("total_score", 0.0) or 0.0)
    except Exception as exc:
        logger.warning("scene regeneration candidate scoring failed: %s", exc)
        return 0.0


def _trim_transparent_bounds(image: Image.Image) -> Image.Image:
    rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A")
    bbox = alpha.getbbox()
    if not bbox:
        return rgba
    return rgba.crop(bbox)


def _compute_composite_layout(
    background_size: tuple[int, int],
    foreground_size: tuple[int, int],
) -> tuple[float, tuple[int, int]]:
    bg_width, bg_height = background_size
    fg_width, fg_height = foreground_size
    is_landscape = bg_width >= bg_height

    target_width_ratio = 0.25 if is_landscape else 0.27
    target_height_ratio = 0.46 if is_landscape else 0.44

    width_scale = (bg_width * target_width_ratio) / max(fg_width, 1)
    height_scale = (bg_height * target_height_ratio) / max(fg_height, 1)
    scale = min(width_scale, height_scale)
    scale = max(0.24, min(0.5, scale))

    scaled_width = int(fg_width * scale)
    scaled_height = int(fg_height * scale)

    center_x = bg_width * (0.60 if is_landscape else 0.58)
    top_y = bg_height * (0.64 if is_landscape else 0.66)

    x = int(center_x - (scaled_width / 2))
    y = int(top_y)

    x = max(16, min(bg_width - scaled_width - 16, x))
    y = max(16, min(bg_height - scaled_height - 16, y))
    return scale, (x, y)


def _resolve_composite_layout(
    *,
    background: Image.Image,
    foreground: Image.Image,
    context: str,
) -> tuple[float, tuple[int, int]]:
    try:
        analyzer = ProductLayoutAnalyzerNode()
        result = analyzer.process(
            {
                "background": background,
                "foreground": foreground,
                "context": context,
            }
        )
        scale = float(result.get("scale", 0.0) or 0.0)
        position = result.get("position")
        if (
            isinstance(position, tuple)
            and len(position) == 2
            and 0.2 <= scale <= 0.9
        ):
            scale = max(0.24, min(0.48, scale))
            x = int(position[0])
            y = int(position[1])
            min_support_y = int(background.height * 0.46)
            y = max(min_support_y, y)
            return scale, (x, y)
    except Exception as exc:
        logger.warning("배치 분석 실패, 기본 레이아웃 사용: %s", exc)

    return _compute_composite_layout(background.size, foreground.size)


def _select_background_and_layout(
    *,
    client: StabilityImageClient,
    prompt: str,
    original_context: str,
    style: str,
    aspect_ratio: str,
    steps: int,
    foreground: Image.Image,
) -> tuple[Image.Image, float, tuple[int, int]]:
    best_candidate: tuple[float, Image.Image, float, tuple[int, int]] | None = None
    minimum_acceptable_score = 1.95
    prompt_variants = [
        prompt,
        (
            f"{prompt}\n\n"
            "Show a clearly visible empty foreground cafe table surface reserved for the hero drink. "
            "The table must be large, unobstructed, and placed in the lower center or lower right."
        ),
        (
            f"{prompt}\n\n"
            "Create a single hero table in the foreground with clean tabletop space and no cups, plates, flowers, or props on it. "
            "This empty table surface must be visually obvious."
        ),
        (
            f"{prompt}\n\n"
            "Prioritize an empty support surface over decorative props. "
            "The composition should include one obvious tabletop staging area for a featured drink product."
        ),
        (
            f"{prompt}\n\n"
            "Design this as a product advertising scene. "
            "A clean hero cafe table must appear in the front lower-right or lower-center area, with enough empty space for one drink. "
            "Do not place any cups, desserts, vases, plates, flowers, or decorations on that hero table."
        ),
        (
            f"{prompt}\n\n"
            "The scene must include one dominant foreground support surface for the featured drink, such as a cafe table or counter. "
            "That support surface should be clearly visible, physically grounded, and intentionally empty."
        ),
        (
            f"{prompt}\n\n"
            "Avoid compositions that only show empty pavement or distant seating. "
            "Instead show a large close foreground table reserved for the hero drink placement."
        ),
        (
            f"{prompt}\n\n"
            "Reject wide empty street compositions. Show a close product staging area in the foreground. "
            "A real cafe table or counter must be visible and ready for a hero drink."
        ),
        (
            f"{prompt}\n\n"
            "This is for commercial compositing. Include a clean foreground tabletop with visible front edge and depth, "
            "sized for one featured iced coffee. Keep that table empty."
        ),
        (
            f"{prompt}\n\n"
            "Create a hero advertising composition with one close foreground table occupying the lower third of the frame. "
            "The center of that table must stay empty for one featured iced coffee. "
            "Do not place flowers, menus, chairs, cups, plates, or decorations in that reserved central placement area."
        ),
        (
            f"{prompt}\n\n"
            "Show a wide empty cafe tabletop in the foreground from a realistic seated eye-level angle. "
            "Leave the center-lower area clean and unobstructed for product compositing. "
            "Keep decorative props in the far background only."
        ),
    ]

    for attempt, prompt_variant in enumerate(prompt_variants, start=1):
        bg_result = client.text_to_image(
            prompt=prompt_variant,
            style=style,
            aspect_ratio=aspect_ratio,
            steps=steps,
        )
        with Image.open(io.BytesIO(bg_result.image_bytes)) as bg_image:
            background = bg_image.convert("RGB")

        scale, position, score = _resolve_composite_layout_with_score(
            background=background,
            foreground=foreground,
            context=original_context,
        )

        if best_candidate is None or score > best_candidate[0]:
            best_candidate = (score, background.copy(), scale, position)

        if score >= 2.45:
            break

        logger.info("배경 후보 %s 점수 %.2f - 더 적합한 받침면 후보 재생성", attempt, score)

    assert best_candidate is not None
    best_score, chosen_background, chosen_scale, chosen_position = best_candidate
    if best_score < minimum_acceptable_score:
        logger.warning(
            "적합한 받침면 배경을 찾지 못함(score=%.2f). 가장 나은 후보를 사용하지만 품질은 낮을 수 있음.",
            best_score,
        )
    return chosen_background, chosen_scale, chosen_position


def _resolve_composite_layout_with_score(
    *,
    background: Image.Image,
    foreground: Image.Image,
    context: str,
) -> tuple[float, tuple[int, int], float]:
    try:
        analyzer = ProductLayoutAnalyzerNode()
        result = analyzer.process(
            {
                "background": background,
                "foreground": foreground,
                "context": context,
            }
        )
        scale = float(result.get("scale", 0.0) or 0.0)
        position = result.get("position")
        if (
            isinstance(position, tuple)
            and len(position) == 2
            and 0.2 <= scale <= 0.9
        ):
            scale = max(0.24, min(0.48, scale))
            x = int(position[0])
            y = int(position[1])
            min_support_y = int(background.height * 0.52)
            y = max(min_support_y, y)
            surface_bonus = 1.0 if result.get("surface_detected") else 0.0
            confidence = float(result.get("support_confidence", 0.0) or 0.0)
            lower_half_bonus = 0.35 if y >= int(background.height * 0.58) else 0.0
            surface_type = str(result.get("surface_type", "none"))
            preferred_surface_bonus = 0.35 if surface_type in {"table", "counter", "tray"} else 0.0
            support_surface_presence_bonus = 0.25 if surface_type in {"table", "counter", "tray", "shelf", "ledge"} else 0.0
            pavement_penalty = 0.45 if not result.get("surface_detected") else 0.0
            weak_surface_penalty = 0.35 if confidence < 0.55 else 0.0
            high_position_penalty = 0.35 if y < int(background.height * 0.6) else 0.0
            weak_surface_type_penalty = 0.2 if surface_type not in {"table", "counter", "tray", "shelf", "ledge"} else 0.0
            oversized_subject_penalty = 0.15 if scale > 0.5 else 0.0
            edge_penalty = 0.25 if x < int(background.width * 0.2) or x > int(background.width * 0.68) else 0.0
            score = (
                surface_bonus
                + confidence
                + lower_half_bonus
                + preferred_surface_bonus
                + support_surface_presence_bonus
                - pavement_penalty
                - weak_surface_penalty
                - high_position_penalty
                - weak_surface_type_penalty
                - oversized_subject_penalty
                - edge_penalty
            )
            return scale, (x, y), score
    except Exception as exc:
        logger.warning("배치 분석 실패, 기본 레이아웃 사용: %s", exc)

    scale, position = _compute_composite_layout(background.size, foreground.size)
    return scale, position, 0.35


def _build_composite_background_prompt(prompt: str) -> str:
    placement_guard = (
        "This scene must be composed like a cafe advertising background for one hero drink product. "
        "It must include one clear physical support surface in the foreground, preferably a large cafe table or counter in the lower-right or lower-center area. "
        "That hero support surface must be visibly empty, with enough depth and edge to place one featured drink naturally. "
        "Reserve that support surface for the main product only. "
        "Do not place any cups, glasses, plates, bowls, desserts, flowers, menus, cutlery, or large props on that reserved hero surface. "
        "Never leave the hero product floating in open air, standing on empty pavement, or blocking the walkway. "
        "If the scene is a terrace or outdoor cafe, still show one close foreground tabletop or counter surface dedicated to the featured drink."
    )
    if placement_guard.lower() in prompt.lower():
        return prompt
    return f"{prompt}\n\n{placement_guard}"


def _postprocess_composite(
    *,
    background: Image.Image,
    foreground: Image.Image,
    composite: Image.Image,
    scale: float,
    position: tuple[int, int],
) -> Image.Image:
    bg_rgba = background.convert("RGBA")
    fg_rgba = foreground.convert("RGBA")
    if scale != 1.0:
        fg_rgba = fg_rgba.resize(
            (max(1, int(fg_rgba.width * scale)), max(1, int(fg_rgba.height * scale))),
            Image.Resampling.LANCZOS,
        )

    toned_foreground = _match_foreground_to_background(fg_rgba, bg_rgba, position)

    shadowed_background = _apply_drop_shadow(
        bg_rgba,
        toned_foreground,
        position,
    )

    shadowed_background.paste(toned_foreground, position, toned_foreground.split()[3])
    return shadowed_background.convert("RGB")


def _match_foreground_to_background(
    foreground: Image.Image,
    background: Image.Image,
    position: tuple[int, int],
) -> Image.Image:
    fg = foreground.convert("RGBA")
    bg = background.convert("RGB")

    sample_left = max(0, position[0] - 40)
    sample_top = max(0, position[1] - 40)
    sample_right = min(bg.width, position[0] + fg.width + 40)
    sample_bottom = min(bg.height, position[1] + fg.height + 40)
    bg_region = bg.crop((sample_left, sample_top, sample_right, sample_bottom))

    bg_r, bg_g, bg_b = bg_region.resize((1, 1), Image.Resampling.BILINEAR).getpixel((0, 0))
    brightness = (bg_r + bg_g + bg_b) / (255 * 3)
    contrast = 0.96 if brightness > 0.58 else 1.04
    saturation = 0.94 if brightness > 0.58 else 1.02

    rgb = fg.convert("RGB")
    rgb = ImageEnhance.Contrast(rgb).enhance(contrast)
    rgb = ImageEnhance.Color(rgb).enhance(saturation)
    rgb = ImageEnhance.Brightness(rgb).enhance(0.98 if brightness > 0.58 else 1.02)
    rgb = rgb.filter(ImageFilter.GaussianBlur(radius=0.35))

    matched = rgb.convert("RGBA")
    softened_alpha = fg.getchannel("A").filter(ImageFilter.GaussianBlur(radius=0.8))
    matched.putalpha(softened_alpha)
    return matched


def _apply_drop_shadow(
    background: Image.Image,
    foreground: Image.Image,
    position: tuple[int, int],
) -> Image.Image:
    bg = background.convert("RGBA")
    alpha = foreground.getchannel("A")

    # Soft global shadow behind the product.
    product_shadow = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    global_shadow = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    global_shadow.paste(alpha, (position[0] + 12, position[1] + 18))
    global_shadow = global_shadow.filter(ImageFilter.GaussianBlur(radius=18))
    product_shadow.paste((18, 14, 12, 80), (0, 0), global_shadow.split()[3])

    # Ground contact shadow under the cup.
    contact_layer = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    shadow_width = max(80, int(foreground.width * 0.78))
    shadow_height = max(20, int(foreground.width * 0.13))
    ellipse = Image.new("RGBA", (shadow_width, shadow_height), (0, 0, 0, 0))
    ellipse_draw = ImageDraw.Draw(ellipse)
    ellipse_draw.ellipse(
        (0, shadow_height * 0.15, shadow_width, shadow_height * 0.95),
        fill=(28, 20, 16, 120),
    )
    ellipse = ellipse.filter(ImageFilter.GaussianBlur(radius=max(8, shadow_height // 3)))
    shadow_x = position[0] + max(0, (foreground.width - shadow_width) // 2)
    shadow_y = position[1] + foreground.height - max(8, shadow_height // 3)
    contact_layer.alpha_composite(ellipse, (shadow_x, shadow_y))

    bg = Image.alpha_composite(bg, product_shadow)
    bg = Image.alpha_composite(bg, contact_layer)
    return bg


def _build_generation_prompt(
    *,
    user_input: str,
    style: str,
    industry: Optional[str],
) -> Dict[str, str]:
    enriched_input = user_input.strip()
    if industry:
        enriched_input = f"[업종: {industry}] {enriched_input}"

    try:
        if OpenAI is None or not settings.OPENAI_API_KEY:
            raise RuntimeError("OpenAI prompt helper unavailable")
        client = OpenAI(api_key=settings.OPENAI_API_KEY)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You convert Korean small-business marketing requests into concise English prompts "
                        "for promotional image generation. Return JSON with keys prompt and style."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Industry: {industry or 'general'}\n"
                        f"Preferred style: {style}\n"
                        f"User request: {enriched_input}\n"
                        "Make it suitable for an ad image or image enhancement request."
                    ),
                },
            ],
        )
        result = json.loads(response.choices[0].message.content)
        prompt = result.get("prompt")
        if prompt:
            return {"prompt": prompt, "detected_style": result.get("style", style)}
    except Exception as exc:
        logger.warning("프롬프트 생성기 fallback 사용: %s", exc)

    return {
        "prompt": _fallback_prompt(enriched_input, style, industry),
        "detected_style": style,
    }


def _fallback_prompt(user_input: str, style: str, industry: Optional[str]) -> str:
    style_hints = {
        "realistic": "professional commercial photography, clean composition, realistic details",
        "ultra_realistic": "ultra realistic commercial photography, premium lighting, crisp textures",
        "semi_realistic": "polished campaign visual, cinematic mood, refined composition",
        "anime": "anime-inspired promotional illustration, vivid colors, clear focal point",
    }
    industry_hints = {
        "cafe": "coffee shop promotion, cozy interior, beverage-focused composition",
        "bakery": "bakery promotion, fresh bread and pastry display, warm artisan mood",
        "restaurant": "restaurant promotion, appetizing plated food, inviting dining atmosphere",
    }
    parts = [
        style_hints.get(style, style_hints["realistic"]),
        industry_hints.get(industry, "small business advertising campaign visual"),
        user_input,
    ]
    return ", ".join(part for part in parts if part)


def _build_flux_edit_prompt(
    *,
    prompt: str,
    background_inpaint: bool,
    need_rmbg: bool,
    scene_regeneration: bool,
) -> str:
    instructions = [
        "Preserve the main uploaded product as the hero subject.",
        "Keep the product shape, material, label, and overall identity consistent with the uploaded image.",
    ]

    if background_inpaint or need_rmbg:
        instructions.append(
            "Replace or redesign the background while keeping the uploaded product realistic, centered, and commercially polished."
        )
    if scene_regeneration:
        instructions.append(
            "Rebuild the surrounding scene creatively, but do not change the core product itself."
        )

    instructions.append(
        "Do not invent unrelated extra products, duplicate the item, or distort the cup/container."
    )
    instructions.append(
        "This should look like a premium marketing image suitable for a small business advertisement."
    )

    return f"{prompt}\n\n" + " ".join(instructions)


def _save_generated_image(
    *,
    image_bytes: bytes,
    storage_dir: Path,
) -> tuple[Path, str, int, int]:
    storage_dir.mkdir(parents=True, exist_ok=True)
    file_hash = sha256_hex(image_bytes)
    subdir = storage_dir / file_hash[:2]
    subdir.mkdir(parents=True, exist_ok=True)

    with Image.open(io.BytesIO(image_bytes)) as image:
        image.load()
        content_type = Image.MIME.get(image.format or "PNG", "image/png")
        extension = ext_from_content_type(content_type)
        filename = f"{file_hash}{extension}"
        image_path = subdir / filename
        if not image_path.exists():
            image.save(image_path)
        width, height = image.size

    return image_path, file_hash, width, height
