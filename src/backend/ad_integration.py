"""
AdImageGenerator 통합 모듈

기존 SDXL 시스템에서 ClipDrop + PIL 시스템으로 자연스럽게 전환
- GPT-4o-mini로 자유 형식 텍스트 파싱
- AdImageGenerator 호출
- 기존 API 인터페이스 호환성 유지

작성일: 2026-03-19
작성자: 배현석
"""

import json
import re
from typing import Dict, Optional, Any
from PIL import Image

from src.utils.config import settings
from src.utils.logging import get_logger

logger = get_logger(__name__)

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    logger.warning("OpenAI not installed - ad parsing will use fallback")


def _has_no_text_request(text: str) -> bool:
    lowered = (text or "").lower()
    no_text_markers = [
        "텍스트 없이", "텍스트 없는", "문구 없이", "문구 없는",
        "글자 없이", "글씨 없이", "텍스트 빼", "문구 빼",
        "no text", "without text",
    ]
    return any(marker in lowered for marker in no_text_markers)


def _looks_like_background_edit_request(user_input: str) -> bool:
    text = _sanitize_background_description(user_input).lower()
    if not text:
        return False

    background_keywords = [
        "배경", "테이블", "카페", "벽", "바닥", "풍경", "실내", "야외",
        "바꿔", "변경", "교체", "자연스럽게",
        "background", "table", "replace", "change", "scene",
    ]
    ad_copy_keywords = ["할인", "신메뉴", "출시", "가격"]
    if not _has_no_text_request(text):
        ad_copy_keywords.extend(["문구", "텍스트"])
    has_price_pattern = re.search(r"\d[\d,]*\s*원\b", text) is not None

    return (
        any(keyword in text for keyword in background_keywords)
        and not any(keyword in text for keyword in ad_copy_keywords)
        and not has_price_pattern
    )


def _sanitize_background_description(user_input: str) -> str:
    """
    내부 라우팅용 영어 지시문을 제거하고, 사용자 배경 요구만 남긴다.
    """
    text = (user_input or "").strip()
    if not text:
        return ""

    # route suffix는 보통 빈 줄 뒤에 붙으므로 첫 문단만 우선 사용
    text = text.split("\n\n", 1)[0].strip()

    # 혹시 한 줄에 섞여 들어온 내부 영어 지시문도 제거
    internal_markers = [
        "Preserve the uploaded product as the main subject.",
        "Completely replace the current plain background with the requested scene.",
        "Do not keep the original studio backdrop.",
        "Add rich environmental detail, natural depth, seasonal atmosphere,",
        "and make it look like a polished advertising composite.",
        "Create generous negative space on the upper-left side for headline text,",
        "add seasonal props and lively background detail, and make it feel like a finished promotional poster.",
    ]
    for marker in internal_markers:
        text = text.replace(marker, " ")

    return " ".join(text.split()).strip()


def _build_scene_spec_prompt(user_input: str) -> str:
    text = _sanitize_background_description(user_input)
    if not text:
        return ""

    lower = text.lower()

    scene_parts = []

    if "카페" in text:
        scene_parts.append("bright cozy cafe interior")
    else:
        scene_parts.append("clean realistic commercial interior")

    if "원목" in text or "우드" in text or "나무" in text:
        surface = "a clearly visible centered wooden cafe table surface under the drink"
    elif "대리석" in text:
        surface = "a clearly visible centered light marble cafe table surface under the drink"
    elif "유리" in text:
        surface = "a clearly visible centered glass cafe table surface under the drink"
    elif "테이블" in text:
        surface = "a clearly visible centered cafe tabletop surface under the drink"
    else:
        surface = "a realistic support surface under the drink"
    scene_parts.append(surface)

    if "중앙" in text:
        scene_parts.append("the support surface should be centered in the frame")
    if "밝게" in text or "밝은" in text:
        scene_parts.append("bright soft natural daylight")
    elif "어둡" in text:
        scene_parts.append("moody low warm lighting")
    else:
        scene_parts.append("soft natural indoor lighting")

    if "우드 인테리어" in text or ("우드" in text and "인테리어" in text) or ("원목" in text and "인테리어" in text):
        scene_parts.append("warm wood interior accents in the background")
    elif "모던" in text:
        scene_parts.append("modern cafe interior details")

    if "창가" in text:
        scene_parts.append("subtle window light from the side")

    scene_parts.append("realistic cafe product photography")
    scene_parts.append("the drink must look naturally placed on the table")

    return ", ".join(scene_parts)


def parse_ad_request(
    user_input: str,
    industry: Optional[str] = None,
) -> Dict[str, Any]:
    """
    GPT-4o-mini로 자유 형식 광고 요청 파싱

    Args:
        user_input: 사용자 입력 (예: "딸기라떼 신메뉴 출시! 6500원")
        industry: 업종 (cafe, bakery, restaurant)

    Returns:
        {
            "menu_name": "딸기라떼",
            "price": 6500,
            "tagline": "신메뉴 출시",
            "template_style": "new_menu"  # simple, discount, new_menu, seasonal
        }

    Cost: ~$0.0001/request (GPT-4o-mini)
    """
    if not OPENAI_AVAILABLE or not settings.OPENAI_API_KEY:
        logger.warning("OpenAI unavailable - using fallback parser")
        return _fallback_parse_ad_request(user_input)

    try:
        client = OpenAI(api_key=settings.OPENAI_API_KEY)

        system_prompt = """당신은 광고 문구를 분석하는 AI입니다.
사용자 입력에서 다음 정보를 추출하세요:

1. menu_name (필수): 제품명/메뉴명
   - 예: "딸기라떼", "치즈케이크", "떡볶이"
   - 가장 중요한 상품명을 추출

2. price (선택): 가격 (숫자만, 없으면 null)
   - 예: 6500, 12000
   - "원", "," 제거하고 숫자만

3. tagline (선택): 부가 문구
   - 예: "신메뉴 출시", "20% 할인", "한정 판매"
   - menu_name이 아닌 홍보 문구만

4. template_style (필수): 템플릿 스타일 선택
   - "simple": 일반 광고, 특별한 이벤트 없음
   - "discount": 할인, 프로모션, 특가
   - "new_menu": 신메뉴, 신제품, 새로 출시
   - "seasonal": 계절 한정, 시즌 메뉴 (봄, 여름, 가을, 겨울, 크리스마스 등)

JSON 형식으로만 반환하세요. 설명 불필요."""

        user_content = f"업종: {industry or '일반'}\n사용자 입력: {user_input}"

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content}
            ],
            max_tokens=200,
            temperature=0.1
        )

        result = json.loads(response.choices[0].message.content)

        # 검증 및 기본값 설정
        parsed = {
            "menu_name": result.get("menu_name") or "상품",
            "price": result.get("price"),  # None 가능
            "tagline": result.get("tagline"),  # None 가능
            "template_style": result.get("template_style") or "simple"
        }

        # template_style 검증
        valid_styles = ["simple", "discount", "new_menu", "seasonal"]
        if parsed["template_style"] not in valid_styles:
            parsed["template_style"] = "simple"

        logger.info(f"[AdParsing] 입력: '{user_input}' → {parsed}")

        return parsed

    except Exception as e:
        logger.error(f"[AdParsing] GPT 파싱 실패: {e}", exc_info=True)
        return _fallback_parse_ad_request(user_input)


def _fallback_parse_ad_request(user_input: str) -> Dict[str, Any]:
    """
    GPT 사용 불가 시 Fallback 파서 (간단한 규칙 기반)
    """
    import re

    # 기본값
    result = {
        "menu_name": "상품",
        "price": None,
        "tagline": None,
        "template_style": "simple"
    }

    # 가격 추출 (6500원, 6,500원 등)
    price_match = re.search(r'(\d{1,3}(?:,\d{3})*|\d+)\s*원', user_input)
    if price_match:
        price_str = price_match.group(1).replace(',', '')
        try:
            result["price"] = int(price_str)
        except ValueError:
            pass

    # 메뉴명 추출 (간단한 휴리스틱)
    # 첫 단어 또는 가격 앞 단어를 메뉴명으로 추정
    words = user_input.split()
    if words:
        # 가격 앞에 단어가 있으면 그것을 메뉴명으로
        if price_match:
            menu_candidates = user_input[:price_match.start()].strip().split()
            if menu_candidates:
                result["menu_name"] = menu_candidates[-1]
        else:
            # 첫 단어를 메뉴명으로
            result["menu_name"] = words[0]

    # 템플릿 스타일 추정 (키워드 기반)
    text_lower = user_input.lower()

    if any(kw in text_lower for kw in ["할인", "프로모션", "특가", "세일", "%"]):
        result["template_style"] = "discount"
    elif any(kw in text_lower for kw in ["신메뉴", "신제품", "새로", "출시"]):
        result["template_style"] = "new_menu"
    elif any(kw in text_lower for kw in ["봄", "여름", "가을", "겨울", "시즌", "계절", "한정"]):
        result["template_style"] = "seasonal"
    else:
        result["template_style"] = "simple"

    # 태그라인 추출 (메뉴명과 가격을 제외한 나머지)
    tagline_parts = []
    if "신메뉴" in user_input:
        tagline_parts.append("신메뉴 출시")
    if any(kw in user_input for kw in ["할인", "프로모션"]):
        tagline_parts.append("특별 할인")
    if tagline_parts:
        result["tagline"] = " ".join(tagline_parts)

    logger.info(f"[AdParsing] Fallback 파싱: '{user_input}' → {result}")

    return result


def _enhance_image(
    *,
    product_image: Image.Image,
    aspect_ratio: str,
    user_input: str,
) -> Dict[str, Any]:
    """
    이미지 품질 개선 (광고 생성 없이 보정만)

    - 해상도 조정
    - 선명도 향상
    - 색감 보정
    - 밝기/대비 최적화

    Args:
        product_image: 원본 이미지
        aspect_ratio: 목표 비율
        user_input: 사용자 요청 (로깅용)

    Returns:
        generate_ad_with_new_system()와 동일한 형식
    """
    import os
    import time
    import uuid
    from datetime import datetime
    from PIL import ImageEnhance, ImageFilter

    start_time = time.time()

    try:
        logger.info(f"[ImageEnhance] 이미지 보정 시작: ratio={aspect_ratio}")

        # Step 1: 비율에 맞게 리사이즈/크롭
        ratio_map = {
            "1:1": (1024, 1024),
            "4:3": (1024, 768),
            "16:9": (1024, 576),
            "9:16": (576, 1024),
        }
        target_size = ratio_map.get(aspect_ratio, (1024, 1024))

        # 비율 유지하며 크롭
        img = product_image.copy()
        img_ratio = img.width / img.height
        target_ratio = target_size[0] / target_size[1]

        if img_ratio > target_ratio:
            # 이미지가 더 넓음 - 좌우 크롭
            new_width = int(img.height * target_ratio)
            left = (img.width - new_width) // 2
            img = img.crop((left, 0, left + new_width, img.height))
        else:
            # 이미지가 더 높음 - 상하 크롭
            new_height = int(img.width / target_ratio)
            top = (img.height - new_height) // 2
            img = img.crop((0, top, img.width, top + new_height))

        # 목표 해상도로 리사이즈 (고품질)
        img = img.resize(target_size, Image.Resampling.LANCZOS)

        # Step 2: 이미지 품질 향상
        # 선명도 향상
        enhancer = ImageEnhance.Sharpness(img)
        img = enhancer.enhance(1.2)  # 20% 선명도 증가

        # 색상 채도 향상
        enhancer = ImageEnhance.Color(img)
        img = enhancer.enhance(1.1)  # 10% 채도 증가

        # 대비 향상
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(1.05)  # 5% 대비 증가

        # 밝기 최적화 (약간만)
        enhancer = ImageEnhance.Brightness(img)
        img = enhancer.enhance(1.02)  # 2% 밝기 증가

        # 노이즈 감소 (부드럽게)
        img = img.filter(ImageFilter.SMOOTH_MORE)

        # Step 3: 파일 저장
        output_dir = os.path.join(settings.IMAGE_STORAGE_PATH, datetime.now().strftime("%Y%m%d"))
        os.makedirs(output_dir, exist_ok=True)

        filename = f"enhanced_{uuid.uuid4().hex[:12]}.png"
        output_path = os.path.join(output_dir, filename)

        img.save(output_path, format="PNG", optimize=True, quality=95)

        elapsed = time.time() - start_time

        logger.info(
            f"[ImageEnhance] ✅ 이미지 보정 완료: {filename} "
            f"({img.width}x{img.height}, {elapsed:.1f}초)"
        )

        return {
            "success": True,
            "image_path": output_path,
            "filename": filename,
            "width": img.width,
            "height": img.height,
            "style": "enhanced",
            "aspect_ratio": aspect_ratio,
            "industry": None,
            "seed": None,
            "generation_time": elapsed,
            "prompt": f"Image enhancement: {user_input}",
            "generation_method": "pil_enhance",
            "error": None,
        }

    except Exception as e:
        elapsed = time.time() - start_time
        logger.error(f"[ImageEnhance] ❌ 이미지 보정 실패: {e}", exc_info=True)

        return {
            "success": False,
            "image_path": None,
            "filename": None,
            "width": None,
            "height": None,
            "style": "enhanced",
            "aspect_ratio": aspect_ratio,
            "industry": None,
            "seed": None,
            "generation_time": elapsed,
            "prompt": f"Image enhancement: {user_input}",
            "generation_method": "pil_enhance",
            "error": str(e),
        }


def generate_ad_with_new_system(
    *,
    user_input: str,
    product_image: Image.Image,
    aspect_ratio: str = "1:1",
    industry: Optional[str] = None,
    work_mode: str = "ad",
    background_mode: str = "solid",
    text_overlay: bool = True,
) -> Dict[str, Any]:
    """
    AdImageGenerator를 사용한 광고 이미지 생성 또는 이미지 보정

    Args:
        user_input: 사용자 입력 텍스트
        product_image: 제품 이미지 (PIL.Image)
        aspect_ratio: 종횡비 (1:1, 4:3, 16:9, 9:16)
        industry: 업종 (cafe, bakery, restaurant)
        work_mode: 작업 모드 ("ad" 광고 생성, "enhance" 이미지 보정)
        background_mode: 배경 모드 ("solid" 단색, "ai" AI 배경)
        text_overlay: 텍스트 오버레이 활성화 여부

    Returns:
        기존 generate_and_save_image()와 호환되는 결과 형식
        {
            "success": bool,
            "image_path": str,
            "filename": str,
            "width": int,
            "height": int,
            "generation_time": float,
            "cost": float,
            "error": str | None,
            # 추가 필드들 (기존 호환성 유지)
            "style": "ultra_realistic",
            "aspect_ratio": "1:1",
            "seed": None,
            "prompt": str,
            "generation_method": "clipdrop_pil"
        }

    Cost: ~$0.0051/image (GPT 파싱 $0.0001 + ClipDrop $0.005)
    Speed: 2-3 seconds
    """
    try:
        from src.generation.image_generation.ad_generator import AdImageGenerator

        # 작업 모드별 분기
        if work_mode == "enhance":
            # 이미지 보정 모드: 광고 생성 없이 이미지 품질만 개선
            logger.info(f"[AdIntegration] 이미지 보정 모드 시작")
            return _enhance_image(
                product_image=product_image,
                aspect_ratio=aspect_ratio,
                user_input=user_input
            )

        # Step 1: GPT로 광고 정보 파싱 (광고 생성 모드만)
        # 배경 교체 요청은 광고 문구 파싱 가치가 거의 없고, menu_name=None 같은
        # 부작용만 만들 수 있으므로 기본 템플릿 정보로 바로 처리한다.
        if _looks_like_background_edit_request(user_input):
            ad_info = {
                "menu_name": "상품",
                "price": None,
                "tagline": None,
                "template_style": "simple",
            }
            text_overlay = False
            logger.info(
                "[AdIntegration] 배경 편집 요청 감지: 광고 파싱 생략, 기본 템플릿 사용"
            )
        else:
            logger.info(f"[AdIntegration] 광고 요청 파싱 시작: '{user_input}'")
            ad_info = parse_ad_request(user_input, industry)

        # 텍스트 오버레이 옵션 확인
        if not text_overlay:
            logger.info(f"[AdIntegration] 텍스트 오버레이 비활성화 (파싱된 정보: menu={ad_info.get('menu_name')}, price={ad_info.get('price')})")

        # Step 2: AdImageGenerator로 이미지 생성
        logger.info(f"[AdIntegration] AdImageGenerator 초기화")
        generator = AdImageGenerator()

        logger.info(
            f"[AdIntegration] 광고 생성 시작: menu={ad_info.get('menu_name')}, "
            f"price={ad_info.get('price')}, template={ad_info['template_style']}, "
            f"text_overlay={text_overlay}, background_mode={background_mode}"
        )

        result = generator.generate_ad(
            product_image=product_image,
            menu_name=ad_info.get("menu_name"),
            price=ad_info.get("price"),
            tagline=ad_info.get("tagline"),
            template_style=ad_info["template_style"],
            aspect_ratio=aspect_ratio,
            background_mode=background_mode,
            background_description=_build_scene_spec_prompt(user_input) if background_mode == "ai" else None,
            text_overlay=text_overlay,
        )

        # Step 3: 기존 형식으로 변환 (호환성)
        if result["success"]:
            # 프롬프트 재구성 (로깅용)
            prompt_parts = [f"menu: {ad_info['menu_name']}"]
            if ad_info.get("price"):
                prompt_parts.append(f"price: {ad_info['price']}")
            if ad_info.get("tagline"):
                prompt_parts.append(f"tagline: {ad_info['tagline']}")
            prompt_parts.append(f"template: {ad_info['template_style']}")

            # 기존 generate_and_save_image() 호환 형식
            compatible_result = {
                "success": True,
                "image_path": result["image_path"],
                "filename": result["filename"],
                "width": result["width"],
                "height": result["height"],
                "style": "ultra_realistic",  # 기존 호환성
                "aspect_ratio": aspect_ratio,
                "industry": industry,
                "seed": None,  # ClipDrop는 seed 없음
                "generation_time": result["generation_time"],
                "prompt": ", ".join(prompt_parts),
                "generation_method": "clipdrop_pil",
                "error": None,
            }

            logger.info(
                f"[AdIntegration] ✅ 광고 생성 완료: {result['filename']} "
                f"(비용: ${result['cost']:.4f}, 시간: {result['generation_time']:.1f}초)"
            )

            return compatible_result

        else:
            # 실패
            logger.error(f"[AdIntegration] ❌ 광고 생성 실패: {result['error']}")
            return {
                "success": False,
                "image_path": None,
                "filename": None,
                "width": None,
                "height": None,
                "style": "ultra_realistic",
                "aspect_ratio": aspect_ratio,
                "industry": industry,
                "seed": None,
                "generation_time": result["generation_time"],
                "prompt": user_input,
                "generation_method": "clipdrop_pil",
                "error": result["error"],
            }

    except Exception as e:
        logger.error(f"[AdIntegration] 광고 생성 오류: {e}", exc_info=True)
        return {
            "success": False,
            "image_path": None,
            "filename": None,
            "width": None,
            "height": None,
            "style": "ultra_realistic",
            "aspect_ratio": aspect_ratio,
            "industry": industry,
            "seed": None,
            "generation_time": 0.0,
            "prompt": user_input,
            "generation_method": "clipdrop_pil",
            "error": str(e),
        }


def should_use_new_system() -> bool:
    """
    새 시스템 (AdImageGenerator) 사용 여부 결정

    환경 변수로 제어 가능:
    - USE_NEW_AD_SYSTEM=true → 새 시스템 사용
    - USE_NEW_AD_SYSTEM=false → 기존 SDXL 사용

    기본값: True (새 시스템 사용)
    """
    import os

    env_value = os.getenv("USE_NEW_AD_SYSTEM", "true").lower()
    use_new = env_value in ("true", "1", "yes")

    logger.info(f"[AdIntegration] 새 시스템 사용 여부: {use_new}")

    return use_new
