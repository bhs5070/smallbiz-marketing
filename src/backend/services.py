import asyncio
import logging, os, re
import io
from dataclasses import dataclass
from fastapi import Depends, HTTPException, Response, UploadFile
from PIL import Image
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from typing import List, Optional, Dict, AsyncIterator, Callable, Any

from src.backend import process_db, schemas, models
from src.backend.image_generation_service import (
    get_generator_function,
    get_text_overlay_node,
)
from src.generation.image_generation.preload import (
    get_model_load_error,
    is_model_ready,
    wait_for_model_ready,
)
from src.utils.security import verify_password, create_access_token
from src.utils.session import normalize_session_id, ensure_chat_session, normalize_chat_mode
from src.utils.image import save_uploaded_image, load_image_from_payload, image_payload, sha256_hex
from src.utils.constants import OverlayConfig, ImageConfig, ErrorMessages, SuccessMessages
from src.utils.config import settings
from src.utils.intent_keywords import (
    normalize_modification_typo,
    detect_dual_generation_request,
    normalize_industry_label,
    detect_generate_subroute,
    should_force_image_modification,
)
from src.utils.logging import get_logger

logger = get_logger(__name__)


def get_conversation_manager():
    from src.backend.chatbot import get_conversation_manager as _get_conversation_manager
    return _get_conversation_manager()


def get_llm_orchestrator():
    from src.backend.chatbot import get_llm_orchestrator as _get_llm_orchestrator
    return _get_llm_orchestrator()


def get_consulting_service():
    from src.backend.chatbot import get_consulting_service as _get_consulting_service
    return _get_consulting_service()


def get_text_generator_class():
    from src.generation.text_generation.text_generator import TextGenerator as _TextGenerator
    return _TextGenerator


def normalize_supported_industry_label(industry: Optional[str]) -> Optional[str]:
    from src.generation.image_generation.prompt import normalize_supported_industry as _normalize_supported_industry
    return _normalize_supported_industry(industry)

_TEXT_GENERATOR = None  # 싱글톤 인스턴스
_IMAGE_PROGRESS_HINTS = {
    "background_removal_start": {
        "percent": 5,
        "message": "배경을 분리하는 중입니다.",
    },
    "background_removal_done": {
        "percent": 15,
        "message": "배경 분리를 완료했습니다.",
    },
    "prompt_done": {
        "percent": 25,
        "message": "이미지 프롬프트를 준비했습니다.",
    },
    "image_generation_start": {
        "percent": 55,
        "message": "이미지를 생성중입니다.",
    },
    "background_generation_start": {
        "percent": 55,
        "message": "배경 이미지를 생성중입니다.",
    },
    "scene_regeneration_start": {
        "percent": 55,
        "message": "광고 장면을 다시 구성중입니다.",
    },
    "scene_candidate_start": {
        "percent": 64,
        "message": "장면 후보를 생성중입니다.",
    },
    "scene_candidate_done": {
        "percent": 74,
        "message": "가장 자연스러운 장면을 고르는 중입니다.",
    },
    "image_save_origin_start": {
        "percent": 70,
        "message": "원본 이미지를 저장중입니다.",
    },
    "layout_analysis_start": {
        "percent": 78,
        "message": "텍스트 배치를 분석중입니다.",
    },
    "layout_analysis_done": {
        "percent": 82,
        "message": "텍스트 배치 분석을 완료했습니다.",
    },
    "composite_start": {
        "percent": 86,
        "message": "이미지를 합성중입니다.",
    },
    "text_overlay_start": {
        "percent": 88,
        "message": "텍스트 오버레이를 적용중입니다.",
    },
    "image_save_start": {
        "percent": 95,
        "message": "최종 이미지를 저장중입니다.",
    },
}
_IMAGE_NODE_LABELS = {
    "PromptProcessorNode": "프롬프트 생성",
    "Text2ImageNode": "이미지 생성",
    "Image2ImageNode": "이미지 생성",
    "SaveImageNode": "이미지 저장",
    "GPTLayoutAnalyzerNode": "텍스트 배치 분석",
    "ProductLayoutAnalyzerNode": "텍스트 배치 분석",
    "TextOverlayNode": "텍스트 오버레이 적용",
    "BackgroundRemovalNode": "배경 제거",
    "BackgroundCompositeNode": "이미지 합성",
    "RenameKeyNode": "이미지 준비",
}
_TEXT_PROGRESS_HINTS = {
    "text_generation_start": {
        "percent": 12,
        "message": "문구 생성을 준비중입니다.",
    },
    "text_prompt_ready": {
        "percent": 32,
        "message": "프롬프트를 구성중입니다.",
    },
    "text_request_start": {
        "percent": 58,
        "message": "문구를 생성중입니다.",
    },
    "text_request_done": {
        "percent": 74,
        "message": "응답을 처리중입니다.",
    },
    "text_postprocess": {
        "percent": 86,
        "message": "결과를 다듬고 있습니다.",
    },
    "text_done": {
        "percent": 96,
        "message": "최종 문구를 정리중입니다.",
    },
}

_AGGRESSIVE_IMAGE_EDIT_KEYWORDS = (
    "배경",
    "바꿔",
    "변경",
    "교체",
    "숲",
    "화려",
    "강조",
    "빅사이즈",
    "크게",
    "확대",
)

_ROUTE_PROMPT_SUFFIX = {
    "image_enhancement_i2i": (
        "Keep the original product recognizable. Improve brightness, contrast, clarity, premium commercial lighting, "
        "and overall promotional appeal while preserving the composition."
    ),
    "background_replace_composite": (
        "Preserve the uploaded product as the main subject. Completely replace the current plain background with the requested scene. "
        "Do not keep the original studio backdrop. Add rich environmental detail, natural depth, seasonal atmosphere, "
        "and make it look like a polished advertising composite."
    ),
    "background_replace_with_text_overlay": (
        "Preserve the uploaded product as the main subject. Completely replace the current plain background with the requested scene. "
        "Do not keep the original studio backdrop. Create generous negative space on the upper-left side for headline text, "
        "add seasonal props and lively background detail, and make it feel like a finished promotional poster."
    ),
}

_OVERLAY_STYLE_BY_INDUSTRY = {
    "cafe": {
        "font_family": "NotoSansKRBold",
        "headline_color": {"r": 255, "g": 255, "b": 255, "a": 1.0},
        "stroke_color": {"r": 13, "g": 26, "b": 43, "a": 0.88},
        "box_color": {"r": 15, "g": 23, "b": 42, "a": 0.34},
        "badge_fill": {"r": 59, "g": 130, "b": 246, "a": 0.9},
    },
    "bakery": {
        "font_family": "NotoSerifKRBold",
        "headline_color": {"r": 255, "g": 250, "b": 245, "a": 1.0},
        "stroke_color": {"r": 68, "g": 38, "b": 21, "a": 0.84},
        "box_color": {"r": 92, "g": 51, "b": 23, "a": 0.28},
        "badge_fill": {"r": 217, "g": 119, "b": 6, "a": 0.92},
    },
    "restaurant": {
        "font_family": "NotoSansKRBold",
        "headline_color": {"r": 255, "g": 255, "b": 255, "a": 1.0},
        "stroke_color": {"r": 28, "g": 25, "b": 23, "a": 0.9},
        "box_color": {"r": 41, "g": 37, "b": 36, "a": 0.34},
        "badge_fill": {"r": 234, "g": 88, "b": 12, "a": 0.92},
    },
}


def _build_generation_progress_payload(event: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if event.get("event") == "workflow_step":
        step = event.get("step")
        total = event.get("total")
        node = event.get("node")
        if isinstance(step, int) and isinstance(total, int) and total > 0:
            percent = int(round((step / total) * 100))
            label = _IMAGE_NODE_LABELS.get(node, "작업 진행")
            return {
                "type": "progress",
                "stage": "generation_update",
                "message": label,
                "percent": percent,
            }
    if event.get("event") == "generation_pipeline_start":
        gen_type = event.get("generation_type")
        message = "이미지 생성 시작" if gen_type == "image" else "텍스트 생성 시작"
        return {
            "type": "progress",
            "stage": "generation_update",
            "message": message,
            "percent": 0,
        }
    hint = _IMAGE_PROGRESS_HINTS.get(event.get("event"))
    if not hint:
        hint = _TEXT_PROGRESS_HINTS.get(event.get("event"))
    if not hint:
        return None
    return {
        "type": "progress",
        "stage": "generation_update",
        "message": hint["message"],
        "percent": hint["percent"],
    }


def _should_use_aggressive_image_edit_strength(message: str) -> bool:
    normalized = (message or "").strip()
    if not normalized:
        return False
    return any(keyword in normalized for keyword in _AGGRESSIVE_IMAGE_EDIT_KEYWORDS)


def _enhance_image_route_prompt(route: Optional[str], generation_input: str) -> str:
    if not route:
        return generation_input
    suffix = _ROUTE_PROMPT_SUFFIX.get(route)
    if not suffix:
        return generation_input
    if suffix.lower() in generation_input.lower():
        return generation_input
    return f"{generation_input}\n\n{suffix}"


def _build_overlay_copy(user_input: str, industry: Optional[str]) -> str:
    text_gen = get_text_generator()
    raw_copy = text_gen.generate_ad_copy(
        user_input=(
            f"{user_input} 광고 이미지에 들어갈 아주 짧은 한국어 헤드라인 문구 1개. "
            "자연스러운 제목형 카피로 만들고, '~에서 만나요'처럼 어색한 문장형 표현은 피해주세요."
        ),
        tone="bright",
        max_length=18,
        industry=industry,
    ).strip()
    return _sanitize_overlay_text(raw_copy)


def _sanitize_overlay_text(text: str) -> str:
    normalized = re.sub(r"\s+", " ", (text or "").strip())
    normalized = normalized.strip("\"'` ")
    normalized = re.sub(r"[!?.~]+$", "", normalized)
    normalized = normalized.replace("여기서 만나요", "").replace("만나요", "").strip(" ,")
    return normalized[:24].strip()


def _wrap_overlay_text(
    text: str,
    max_chars_per_line: int = OverlayConfig.MAX_CHARS_PER_LINE,
    max_lines: int = OverlayConfig.MAX_LINES
) -> str:
    normalized = _sanitize_overlay_text(text)
    if not normalized:
        return ""

    words = normalized.split(" ")
    lines: list[str] = []
    current = ""

    if len(words) > 1:
        index = 0
        while index < len(words) and len(lines) < max_lines:
            word = words[index]
            candidate = f"{current} {word}".strip()
            if len(candidate) <= max_chars_per_line or not current:
                current = candidate
                index += 1
                continue
            lines.append(current)
            current = ""
        if current and len(lines) < max_lines:
            lines.append(current)
        if index < len(words) and lines:
            remaining = " ".join(words[index:]).strip()
            lines[-1] = f"{lines[-1]} {remaining}".strip()
    else:
        remaining = normalized
        while remaining and len(lines) < max_lines:
            lines.append(remaining[:max_chars_per_line])
            remaining = remaining[max_chars_per_line:]

    if not lines:
        lines = [normalized]

    if len(lines) > max_lines:
        lines = lines[:max_lines]

    if len(lines[-1]) > max_chars_per_line + 2:
        lines[-1] = f"{lines[-1][:max_chars_per_line].rstrip()}…"

    return "\n".join(line.strip() for line in lines if line.strip())


def _build_overlay_badge(industry: Optional[str]) -> str:
    labels = {
        "cafe": "카페 추천",
        "bakery": "베이커리 추천",
        "restaurant": "음식점 추천",
    }
    return labels.get(industry or "", "Shoppie 추천")


def _build_simple_overlay_layout(text: str, image_size: tuple[int, int], industry: Optional[str] = None) -> dict:
    width, height = image_size
    style = _OVERLAY_STYLE_BY_INDUSTRY.get(industry or "", _OVERLAY_STYLE_BY_INDUSTRY["cafe"])
    is_landscape = width >= height
    max_chars = 13 if is_landscape else 10
    wrapped_text = _wrap_overlay_text(text, max_chars_per_line=max_chars, max_lines=2)
    line_count = max(1, wrapped_text.count("\n") + 1)
    base_font_size = width // 12 if is_landscape else width // 10
    font_size = max(30, min(72, base_font_size - ((line_count - 1) * 6)))
    badge_size = max(14, min(20, font_size // 2))
    stroke_width = max(2, font_size // 16)
    box_padding = max(10, font_size // 5)
    badge_text = _build_overlay_badge(industry)
    base_x = 0.055 if is_landscape else 0.045
    badge_y = 0.055 if is_landscape else 0.05
    headline_y = 0.13 if is_landscape else 0.12

    return {
        "layers": [
            {
                "text": badge_text,
                "position": {
                    "x": base_x,
                    "y": badge_y,
                    "anchor": "top_left",
                },
                "font": {
                    "family": "NotoSansKRBold",
                    "size": badge_size,
                },
                "color": {
                    "r": 255,
                    "g": 255,
                    "b": 255,
                    "a": 1.0,
                },
                "effects": {
                    "background_box": {
                        "enabled": True,
                        "padding": max(8, badge_size // 2),
                        "border_radius": max(10, badge_size),
                        "color": style["badge_fill"],
                    },
                },
            },
            {
                "text": wrapped_text,
                "position": {
                    "x": base_x,
                    "y": headline_y,
                    "anchor": "top_left",
                },
                "font": {
                    "family": style["font_family"],
                    "size": font_size,
                },
                "color": style["headline_color"],
                "effects": {
                    "stroke": {
                        "enabled": True,
                        "width": stroke_width,
                        "color": style["stroke_color"],
                    },
                    "shadow": {
                        "enabled": True,
                        "offset_x": 0,
                        "offset_y": max(4, font_size // 11),
                        "blur": max(6, font_size // 10),
                        "color": {"r": 0, "g": 0, "b": 0, "a": 0.35},
                    },
                    "background_box": {
                        "enabled": True,
                        "padding": box_padding,
                        "border_radius": max(14, font_size // 4),
                        "color": style["box_color"],
                    },
                },
            }
        ]
    }


def _apply_text_overlay_to_output_image(
    output_image: dict,
    overlay_text: str,
    industry: Optional[str] = None,
) -> Optional[dict]:
    if not output_image or not overlay_text:
        return output_image
    source_path = output_image.get("file_directory")
    if not source_path or not os.path.exists(source_path):
        return output_image

    with Image.open(source_path) as base_image:
        TextOverlayNode = get_text_overlay_node()
        overlay_node = TextOverlayNode()
        layout_spec = _build_simple_overlay_layout(overlay_text, base_image.size, industry)
        result = overlay_node.process({
            "image": base_image.convert("RGBA"),
            "layout_spec": layout_spec,
        })
        overlaid = result["image"].convert("RGB")

    image_buffer = io.BytesIO()
    overlaid.save(image_buffer, format="PNG")
    image_bytes = image_buffer.getvalue()
    file_hash = sha256_hex(image_bytes)
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    output_dir = os.path.join(project_root, "data", "generated", file_hash[:2])
    os.makedirs(output_dir, exist_ok=True)
    file_path = os.path.join(output_dir, f"{file_hash}.png")
    with open(file_path, "wb") as file_obj:
        file_obj.write(image_bytes)

    return {
        "file_hash": file_hash,
        "file_directory": file_path,
    }

def get_text_generator():
    """TextGenerator 싱글톤 인스턴스 반환"""
    global _TEXT_GENERATOR
    if _TEXT_GENERATOR is None:
        _TEXT_GENERATOR = get_text_generator_class()()
    return _TEXT_GENERATOR

def register_user(db, signup: schemas.SignupRequest):
    """
    회원가입 서비스
    - 중복 아이디 체크
    - 비밀번호 해싱 및 저장
    - 사용자 정보 반환
    """
    if process_db.check_duplicate_id(db, signup.login_id):
        raise HTTPException(400, "이미 사용 중인 아이디입니다")

    user = process_db.create_user(
        db=db,
        login_id=signup.login_id,
        login_pw=signup.login_pw,
        name=signup.name,
        industry=signup.industry,
        region=signup.region,
        store_name=signup.store_name,
        phone=signup.phone,
    )
    return user


def authenticate_user(db, login_id: str, login_pw: str, response: Response) -> models.User:
    """
    사용자 인증(로그인) 서비스
    - 아이디 존재 여부 확인, 비밀번호 검증
    - JWT access 토큰을 HttpOnly 쿠키로 설정
    """
    user = process_db.get_user_by_login_id(db, login_id)
    if not user or not verify_password(login_pw, user.login_pw):
        raise HTTPException(400, ErrorMessages.AUTH_FAILED)

    token = create_access_token(user.user_id)
    logger.info(f"authenticate_user: 로그인 성공 user_id={user.user_id}, login_id={user.login_id}")
    secure_cookie = settings.COOKIE_SECURE
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
        path="/",
    )

    return user


def update_user(db: Session, current_user, update: schemas.UpdateUserRequest):
    """
    회원 정보 수정 서비스
    - 이름, 업종, 지역, 가게명, 전화번호 변경
    - 비밀번호 변경
    - 모든 수정에 현재 비밀번호 검증 필요
    """
    # 현재 비밀번호 검증 (모든 수정에 필수)
    if not verify_password(update.current_password, current_user.login_pw):
        raise HTTPException(400, "현재 비밀번호가 올바르지 않습니다.")

    try:
        updated = process_db.update_user(
            db=db,
            user=current_user,
            name=update.name,
            industry=update.industry,
            region=update.region,
            store_name=update.store_name,
            phone=update.phone,
            new_login_pw=update.new_password if update.new_password else None,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return updated


def delete_user(db: Session, current_user, login_pw: str):
    """
    회원 삭제 서비스
    - 현재 비밀번호 검증 후 삭제
    """
    if not verify_password(login_pw, current_user.login_pw):
        raise HTTPException(400, "비밀번호가 올바르지 않습니다.")
    process_db.delete_user(db, current_user)


async def _save_uploaded_image_payload(
    *,
    db: Session,
    image: Optional[UploadFile],
) -> tuple[Optional[int], Optional[dict]]:
    """
    업로드 이미지를 저장하고 
    DB 레코드 ID와 메타데이터(file_hash, file_directory)를 반환.
    """
    if not image:
        return None, None

    logger.info("save_uploaded_image_payload: 업로드 이미지 디스크 + DB 저장 시작")

    # 프로젝트 루트의 data/uploads 사용
    PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    base_dir = os.path.join(PROJECT_ROOT, "data", "uploads")

    image_data = await save_uploaded_image(image=image, base_dir=base_dir)
    if not image_data:
        logger.warning("save_uploaded_image_payload: save_uploaded_image가 None 반환")
        return None, None

    image_row = process_db.save_image_from_hash(
        db=db,
        file_hash=image_data["file_hash"],
        file_directory=image_data["file_directory"],
    )
    logger.info(f"save_uploaded_image_payload: 이미지 저장 완료 id={image_row.id}")
    return image_row.id, image_data


def _resolve_target_generation(
    *,
    db: Session,
    session_id: str,
    target_generation_id: Optional[int],
) -> Optional[models.GenerationHistory]:
    """
    세션 내 생성 이력을 조회해 타깃 생성물(또는 최신)을 반환.
    """
    def _snippet(text: Optional[str], limit: int = 80) -> str:
        """로그용으로 긴 텍스트를 축약."""
        compact = " ".join((text or "").split())
        if len(compact) <= limit:
            return compact
        return f"{compact[:limit]}..."

    if target_generation_id:
        candidate = process_db.get_generation_by_session_and_id(
            db=db,
            session_id=session_id,
            generation_id=target_generation_id,
        )
        if candidate:
            logger.info(
                "resolve_target_generation: target_generation_id=%s 사용, input=%s",
                candidate.id,
                _snippet(candidate.input_text),
            )
            return candidate
        logger.warning(
            "resolve_target_generation: target_generation_id 없음, 최신 이력으로 대체"
        )

    latest = process_db.get_latest_generation(db, session_id)
    if latest:
        logger.info(
            "resolve_target_generation: latest_generation_id=%s 사용, input=%s",
            latest.id,
            _snippet(latest.input_text),
        )
    return latest


def _convert_to_origin_path(file_path: str) -> Optional[str]:
    if not file_path:
        return None
    normalized = os.path.normpath(file_path)
    parts = normalized.split(os.sep)
    if "origin" in parts:
        return normalized
    directory = os.path.dirname(normalized)
    filename = os.path.basename(normalized)
    return os.path.join(directory, "origin", filename)


def _get_origin_payload_for_image_id(
    *,
    db: Session,
    image_id: Optional[int],
    source: str,
) -> Optional[dict]:
    if not image_id:
        return None

    image_row = (
        db.query(models.ImageMatching)
        .filter(models.ImageMatching.id == image_id)
        .first()
    )
    if not image_row or not image_row.file_directory:
        logger.warning(
            "origin lookup failed: source=%s image_id=%s missing file_directory",
            source,
            image_id,
        )
        return None

    origin_path = _convert_to_origin_path(image_row.file_directory)
    if not origin_path or not os.path.exists(origin_path):
        logger.warning(
            "origin file missing: source=%s image_id=%s origin_path=%s",
            source,
            image_id,
            origin_path,
        )
        return None

    return {
        "file_hash": image_row.file_hash,
        "file_directory": origin_path,
    }


def _infer_industry_from_history(
    chat_history: Optional[List[Dict]],
    generation_history: Optional[List[Dict]],
) -> Optional[str]:
    for msg in reversed(chat_history or []):
        if msg.get("role") != "user":
            continue
        content = (msg.get("content") or "").strip()
        if not content:
            continue
        match = re.search(r"업종\s*[:：]\s*([^\n,]+)", content)
        if match:
            inferred = normalize_industry_label(match.group(1))
            if inferred:
                return inferred

    for gen in generation_history or []:
        inferred = normalize_industry_label(gen.get("industry"))
        if inferred:
            return inferred

    return None

def _resolve_industry_for_revision(
    *,
    db: Session,
    session_id: str,
    target_generation: Optional[models.GenerationHistory],
    override_industry: Optional[str],
) -> Optional[str]:
    def _normalize(value: Optional[str]) -> Optional[str]:
        if not isinstance(value, str):
            return value
        value = value.strip()
        return value or None

    normalized = _normalize(override_industry)
    if normalized:
        return normalized

    if target_generation:
        normalized = _normalize(target_generation.industry)
        if normalized:
            return normalized

    for gen in process_db.get_generation_history_by_session(db, session_id, limit=20):
        normalized = _normalize(gen.industry)
        if normalized:
            return normalized

    return None

@dataclass
class IngestResult:
    session_id: str
    chat_history_id: int
    input_image: Optional[dict]
    
async def ingest_user_message(
    *,
    db,
    input_text: str,
    session_id: Optional[str],
    user_id: Optional[int],
    image: Optional[UploadFile] = None,
    mode: Optional[str] = None,
) -> IngestResult:
    """
    입력 수집/저장 레이어
    - 세션 확보/생성/유저귀속
    - 유저 텍스트 저장
    - 업로드 이미지 디스크 저장 + DB 연결
    - 반환: session_key, chat_row_id(또는 chat_row), saved_payload(필요하면)
    """
    normalized_mode = normalize_chat_mode(mode)
    session_id = normalize_session_id(session_id, normalized_mode) # 프론트에서 받아온 값 정규화
    logger.info(
        "ingest_user_message: start session_id=%s, user_id=%s, has_image=%s",
        session_id,
        user_id,
        image is not None,
    )

    # 1) 세션 확보/생성/귀속
    logger.info("ingest_user_message: ensure_chat_session 시작")
    session_key = ensure_chat_session(db, session_id, user_id, normalized_mode)
    logger.info("ingest_user_message: ensure_chat_session 완료 session_key=%s", session_key)

    # 2) 이미지 디스크 저장 + image_maching DB 저장
    logger.info("ingest_user_message: 업로드 이미지 저장 단계 시작")
    image_id, input_image = await _save_uploaded_image_payload(db=db, image=image)
    logger.info(
        "ingest_user_message: 업로드 이미지 저장 단계 완료 image_id=%s has_input_image=%s",
        image_id,
        input_image is not None,
    )

    # 3) chat_history DB 저장 (image_id 포함)
    logger.info("ingest_user_message: chat_history 저장 시작")
    conv_manager = get_conversation_manager()
    chat_history_id = conv_manager.add_message(
        db,
        session_key,
        "user",
        input_text,
        image_id,
    )
    result = IngestResult(
        session_id=session_key,
        chat_history_id=chat_history_id,
        input_image=input_image,
    )
    logger.info(
        "ingest_user_message: 완료 session_id=%s, user_id=%s, has_image=%s, chat_id=%s",
        session_key,
        user_id,
        input_image is not None,
        chat_history_id,
    )
    return result

@dataclass
class GeneratedContent:
    content_type: str
    input_text: str
    input_image: Optional[dict]
    output_text: Optional[str] = None
    output_image: Optional[dict] = None
    prompt: Optional[str] = None  # 이미지 생성용 프롬프트
    generation_method: Optional[str] = None  # t2i or i2i
    style: Optional[str] = None
    industry: Optional[str] = None
    seed: Optional[int] = None
    aspect_ratio: Optional[str] = None
    strength: Optional[float] = None
    used_new_ad_system: bool = False  # 새 광고 시스템 사용 여부

    def to_public_dict(self) -> dict:
        """클라이언트 응답용 최소 필드를 딕셔너리로 변환."""
        image = None
        if self.output_image:
            if "file_hash" in self.output_image:
                image = self.output_image["file_hash"]
            elif "file_directory" in self.output_image:
                image = self.output_image["file_directory"]
        return {
            "content_type": self.content_type,
            "output_text": self.output_text,
            "image": image,
        }



async def generate_contents(
    *,
    input_text: str,
    input_image: Optional[dict] = None,
    generation_type: str,
    style: Optional[str] = None,
    aspect_ratio: Optional[str] = None,
    industry: Optional[str] = None,
    need_rmbg: Optional[bool] = None,
    is_text_modification: Optional[bool] = None,
    strength: Optional[float] = None,
    work_mode: str = "ad",
    background_mode: str = "solid",
    text_overlay: bool = True,
    chat_history: Optional[List[Dict]] = None,
    generation_history: Optional[List[Dict]] = None,
    background_inpaint: bool = False,
    scene_regeneration: bool = False,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> GeneratedContent:
    """
    콘텐츠 생성

    Args:
        input_text: 사용자 입력 텍스트
        input_image: 사용자 업로드 이미지(단일)
        generation_type: 생성 타입 (text, image)
        style: 이미지 스타일 (ultra_realistic, semi_realistic, anime)
        aspect_ratio: 이미지 비율 (1:1, 16:9, 9:16, 4:3)
        industry: 업종 (cafe, restaurant 등)
        need_rmbg: 배경 제거 요청 여부 (이미지 생성용)
        is_text_modification: 텍스트만 수정 요청 여부 (참조용)
        strength: 수정 강도 (0.0~1.0)
        chat_history: 대화 히스토리 (텍스트 생성 참고용)
        generation_history: 생성 히스토리 (텍스트 생성 참고용)
    Returns:
        GeneratedContent: 생성된 광고 콘텐츠
    """

    logger.info(
        f"generate_contents: generation_type={generation_type}, has_input_image={input_image is not None}"
    )

    output_text = ""
    output_image = None
    gen_prompt = None
    gen_method = None
    gen_seed = None
    reference_image = None
    effective_strength = strength
    resolved_industry = industry.strip() if isinstance(industry, str) else industry
    used_new_ad_system = False  # 새 광고 시스템 사용 여부
    if resolved_industry == "":
        resolved_industry = None

    # input_image 로드
    if input_image:
        logger.info(f"generate_contents: 참조 이미지 로딩 시작 {input_image}")
        reference_image = load_image_from_payload(input_image)
        if reference_image:
            logger.info(f"generate_contents: 참조 이미지 로드 완료 size={reference_image.size}")
        else:
            logger.warning("generate_contents: 입력 데이터에서 참조 이미지 로드 실패")

    try:
        if generation_type == "text":
            # 텍스트 생성만 (text_generation 모듈 사용)
            logger.info("generate_contents: 텍스트 생성 시작")
            text_gen = get_text_generator()

            ad_copy = text_gen.generate_ad_copy(
                user_input=input_text,
                chat_history=chat_history,
                generation_history=generation_history,
                industry=resolved_industry,
                progress_callback=progress_callback,
            )

            output_text = ad_copy
            logger.info(f"generate_contents: 텍스트 생성 완료 - {ad_copy}")

        elif generation_type == "image":
            # 이미지 생성 (프롬프트 생성 + 이미지 생성 모두 image_generation 모듈에서 처리)
            logger.info("generate_contents: 이미지 생성 시작")
            resolved_industry = normalize_supported_industry_label(resolved_industry)

            # 새 시스템 사용 여부 확인
            from src.backend.ad_integration import should_use_new_system, generate_ad_with_new_system

            used_style = style or "ultra_realistic"
            used_ratio = aspect_ratio or "1:1"

            if should_use_new_system() and reference_image is not None:
                # 새 시스템: ClipDrop + PIL (AdImageGenerator)
                logger.info(f"generate_contents: 새 시스템 사용 (work_mode={work_mode})")
                used_new_ad_system = True  # 플래그 설정
                img_result = await run_in_threadpool(
                    generate_ad_with_new_system,
                    user_input=input_text,
                    product_image=reference_image,
                    aspect_ratio=used_ratio,
                    industry=resolved_industry,
                    work_mode=work_mode,
                    background_mode=background_mode,
                    text_overlay=text_overlay,
                )
            else:
                # 기존 시스템: SDXL
                logger.info("generate_contents: 기존 시스템 (SDXL) 사용")
                generate_and_save_image = get_generator_function()

                # generate_and_save_image가 내부적으로 PromptTemplateManager를 사용하여
                # user_input으로부터 프롬프트를 자동 생성함
                if reference_image is not None and effective_strength is None:
                    effective_strength = 0.6
                effective_need_rmbg = True if need_rmbg is True else False
                if effective_need_rmbg and reference_image is None:
                    logger.warning(
                        "generate_contents: need_rmbg=True but reference_image is None; forcing need_rmbg=False"
                    )
                    effective_need_rmbg = False

                img_result = await run_in_threadpool(
                    generate_and_save_image,
                    user_input=input_text,
                    style=used_style,
                    aspect_ratio=used_ratio,
                    industry=resolved_industry,
                    reference_image=reference_image,
                    strength=effective_strength,
                    need_rmbg=effective_need_rmbg,
                    background_inpaint=background_inpaint,
                    scene_regeneration=scene_regeneration,
                    progress_callback=progress_callback,
                )

            gen_method = img_result.get("generation_method")
            if not gen_method:
                gen_method = "i2i" if reference_image is not None else "t2i"

            actual_style = img_result.get("style") or used_style
            actual_ratio = img_result.get("aspect_ratio") or used_ratio

            if img_result["success"]:
                output_image = {
                    "file_hash": img_result["filename"],
                    "file_directory": img_result["image_path"],
                }
                gen_prompt = img_result.get("prompt")
                gen_seed = img_result.get("seed")

                logger.info("generate_contents: 이미지 생성 성공")
            else:
                output_text = f"이미지 생성 실패: {img_result.get('error', '알 수 없는 오류')}"
                logger.error(f"generate_contents: 이미지 생성 실패 - {output_text}")

    except Exception as exc:
        output_text = f"생성 실패: {exc}"
        logger.error(f"생성 실패: {exc}", exc_info=True)

    return GeneratedContent(
        content_type=generation_type,
        input_text=input_text,
        input_image=input_image,
        output_text=output_text,
        output_image=output_image,
        prompt=gen_prompt,
        generation_method=gen_method,
        style=actual_style if generation_type == "image" else None,
        industry=resolved_industry,
        strength=effective_strength if generation_type == "image" else None,
        seed=gen_seed,
        aspect_ratio=actual_ratio if generation_type == "image" else None,
        used_new_ad_system=used_new_ad_system,
    )


def persist_generation_result(
    *,
    db: Session,
    session_id: str,
    gen: GeneratedContent,
):
    """생성 결과를 DB에 저장"""

    output_image_id = None
    if gen.output_image:
        output_row = process_db.save_image_from_hash(
            db=db,
            file_hash=gen.output_image["file_hash"],
            file_directory=gen.output_image["file_directory"],
        )
        output_image_id = output_row.id

    # Chat History에 결과 저장
    conv_manager = get_conversation_manager()
    conv_manager.add_message(
        db,
        session_id,
        "assistant",
        gen.output_text,
        output_image_id,
    )

    input_image_id = None
    if gen.input_image:
        input_row = process_db.save_image_from_hash(
            db=db,
            file_hash=gen.input_image["file_hash"],
            file_directory=gen.input_image["file_directory"],
        )
        input_image_id = input_row.id

    # Generation History 이력 저장
    gen_history = process_db.save_generation_history(
        db=db,
        data={
            "session_id": session_id,
            "content_type": gen.content_type,
            "input_text": gen.input_text,
            "output_text": gen.output_text,
            "prompt": gen.prompt,
            "input_image_id": input_image_id,
            "output_image_id": output_image_id,
            "generation_method": gen.generation_method,
            "style": gen.style,
            "industry": gen.industry,
            "seed": gen.seed,
            "strength": gen.strength,
            "aspect_ratio": gen.aspect_ratio,
        }
    )
    return gen_history


# =====================================================
# RAG 챗봇 서비스
# =====================================================
async def handle_chat_message_stream(
    *,
    db: Session,
    session_id: Optional[str],
    user_id: Optional[int],
    message: str,
    mode: Optional[str] = None,
    image: Optional[UploadFile] = None,
    user_industry: Optional[str] = None,
    user_region: Optional[str] = None,
    work_mode: str = "ad",
    aspect_ratio: str = "1:1",
    background_mode: str = "solid",
    text_overlay: bool = True,
) -> AsyncIterator[Dict]:
    """RAG 챗봇 메시지 처리 스트리밍

    Args:
        user_industry: 로그인 사용자의 업종 (프로필에서 추출)
        user_region: 로그인 사용자의 지역 (프로필에서 추출)
        work_mode: 작업 모드 (ad, enhance)
        aspect_ratio: 이미지 비율 (1:1, 4:3, 16:9, 9:16)
        background_mode: 배경 모드 (solid, ai)
        text_overlay: 텍스트 오버레이 활성화 여부
    """

    conv_manager = get_conversation_manager()
    llm = None
    consulting = None
    normalized_mode = mode.strip().lower() if isinstance(mode, str) else None
    if normalized_mode not in {"generate", "consult"}:
        normalized_mode = None

    logger.info(
        "handle_chat_message_stream: 시작 mode=%s user_id=%s has_image=%s",
        normalized_mode,
        user_id,
        image is not None,
    )

    yield {
        "type": "progress",
        "stage": "preparing",
        "message": "요청을 준비하고 있어요",
    }

    # 1. 입력 수집
    logger.info("handle_chat_message_stream: ingest_user_message 호출 시작")
    ingest = await ingest_user_message(
        db=db,
        input_text=message,
        session_id=session_id,
        user_id=user_id,
        image=image,
        mode=normalized_mode,
    )
    logger.info("handle_chat_message_stream: ingest_user_message 호출 완료")
    session_key = ingest.session_id
    analysis_message = normalize_modification_typo(message)
    dual_request = detect_dual_generation_request(message)
    if normalized_mode == "generate":
        analyzing_message = "우리 가게에 어울리게 다듬고 있어요"
    elif normalized_mode == "consult":
        analyzing_message = "어떤 답이 좋을지 생각해보고 있어요"
    else:
        analyzing_message = "조금만 기다려주세요"

    yield {
        "type": "progress",
        "stage": "analyzing",
        "message": analyzing_message,
    }

    # 2. Intent 분석 (플랫폼/스타일 자동 결정 - generation_history 불필요)
    if normalized_mode == "generate":
        logger.info("handle_chat_message_stream: generate 모드 fast-path 사용, intent 분석 생략")
        intent_result = {
            "intent": "generation",
            "generation_type": "image" if image is not None else "text",
            "aspect_ratio": aspect_ratio,
            "style": "semi_realistic" if image is not None else None,
            "industry": user_industry,
            "need_rmbg": image is not None,
            "strength": 0.75 if image is not None else None,
        }
        intent = "generation"
        recent_conversations = []
    else:
        llm = get_llm_orchestrator()
        recent_conversations = conv_manager.get_recent_messages(db, session_key, limit=20)
        intent_result = await llm.analyze_intent(
            user_message=analysis_message,
            recent_conversations=recent_conversations
        )
        intent = intent_result.get("intent", "consulting")

        if normalized_mode == "consult":
            intent = "consulting"
            intent_result["generation_type"] = None
        elif normalized_mode == "generate" and intent == "consulting":
            intent = "generation"
            intent_result["generation_type"] = "image" if image is not None else "text"
    
    # Intent 분석 결과에서 생성 파라미터 추출
    generation_type = intent_result.get("generation_type")
    if intent != "consulting":
        generation_type = generation_type or "image"
    if dual_request and intent == "generation":
        generation_type = "image"
    aspect_ratio = intent_result.get("aspect_ratio")
    style = intent_result.get("style")
    industry = intent_result.get("industry")
    need_rmbg = intent_result.get("need_rmbg")
    strength = intent_result.get("strength")
    latest_session_generation = None
    generate_route = detect_generate_subroute(message, image is not None) if normalized_mode == "generate" else None
    if normalized_mode == "generate" and image is None:
        latest_session_generation = process_db.get_latest_generation(db, session_key)
        explicit_text_only_request = (
            generate_route == "ad_copy" and not should_force_image_modification(message)
        )
        if (
            latest_session_generation is not None
            and latest_session_generation.content_type == "image"
            and not explicit_text_only_request
        ):
            logger.info(
                "handle_chat_message_stream: 후속 입력을 기존 이미지 수정으로 강제합니다 generation_id=%s",
                latest_session_generation.id,
            )
            intent = "modification"
            generation_type = "image"
            generate_route = detect_generate_subroute(message, True)
    if normalized_mode == "generate":
        if generate_route == "ad_copy" and intent != "modification":
            intent = "generation"
            generation_type = "text"
        elif intent != "modification":
            intent = "generation"
            generation_type = "image"
    if generation_type == "text":
        aspect_ratio = None
        style = None
    elif generation_type == "image" and image is not None and _should_use_aggressive_image_edit_strength(message):
        strength = max(strength or 0.0, 0.9)
    if generate_route in ("background_replace_composite", "background_replace_with_text_overlay"):
        need_rmbg = True
        strength = max(strength or 0.0, 0.95)
        if style in (None, "", "realistic", "ultra_realistic"):
            style = "semi_realistic"

    if normalized_mode == "generate":
        logger.info("handle_chat_message_stream: generate 모드 fast-path, 전체 히스토리 조회 생략")
        chat_history = []
        generation_history = []
    else:
        chat_history = conv_manager.get_full_messages(db, session_key)
        generation_history = conv_manager.get_full_generation_history(db, session_key)

    # 사용자 프로필 정보 우선 적용 (로그인 유저의 경우)
    # 1) industry: 프로필 > intent 분석 > 히스토리 추론
    # 2) location: 프로필에서만 추출
    if user_industry:
        industry = user_industry
        logger.info(f"Using user profile industry: {user_industry}")
    elif industry is None and intent != "modification":
        industry = _infer_industry_from_history(chat_history, generation_history)

    location = user_region  # 프로필의 지역 정보 사용
    if location:
        logger.info(f"Using user profile region: {location}")

    if intent == "modification":
        industry = None

    yield {
        "type": "meta",
        "session_id": session_key,
        "mode": normalized_mode,
        "intent": intent,
        "generate_route": generate_route,
        "generation_type": generation_type,
        "aspect_ratio": aspect_ratio,
        "style": style,
        "industry": industry,
        "strength": strength,
    }

    # 3. Consulting 분기
    if intent == "consulting":
        if consulting is None:
            logger.info("handle_chat_message_stream: consulting service 초기화")
            consulting = get_consulting_service()
        async for payload in consulting.stream_response(
            db, session_key, message,
            industry_hint=industry,
            location_hint=location,
        ):
            yield payload
        return

    if generate_route in (
        "image_enhancement_i2i",
        "background_replace_composite",
        "background_replace_with_text_overlay",
    ) and image is None and intent != "modification":
        yield {
            "type": "error",
            "message": "이 요청은 이미지를 업로드한 뒤에 사용할 수 있습니다.",
        }
        return

    if generation_type == "image":
        if not is_model_ready():
            yield {
                "type": "progress",
                "stage": "preloading",
                "message": "이미지 생성 모델을 로드 중입니다. 잠시만 기다려주세요.",
                "session_id": session_key,
            }
            if not await wait_for_model_ready():
                error_detail = get_model_load_error()
                if error_detail:
                    logger.error(f"Image model preload failed: {error_detail}")
                yield {
                    "type": "error",
                    "message": "이미지 생성 모델 로드에 실패했습니다. 잠시 후 다시 시도해주세요.",
                }
                return

    # 4. Generation/Modification 분기
    # 배경 편집 요청은 사용자의 장면 조건이 가장 중요하므로 refinement가 원문을
    # 재작성하지 않도록 우회한다.
    if generate_route in ("background_replace_composite", "background_replace_with_text_overlay"):
        logger.info("handle_chat_message_stream: 배경 편집 요청은 refinement를 우회하고 원문을 사용")
        refinement_result = {
            "refined_input": message,
            "target_generation_id": None,
            "is_text_modification": False,
        }
    else:
        if llm is None:
            llm = get_llm_orchestrator()
        # Refinement (텍스트 정제 + 수정 대상 ID 찾기)
        refinement_result = await llm.refine_generation_input(
            intent=intent,
            generation_type=generation_type,
            chat_history=chat_history,
            generation_history=generation_history,
            industry_hint=industry,
        )

    generation_input = refinement_result.get("refined_input") or message
    if generation_type == "image" and generate_route not in (
        "background_replace_composite",
        "background_replace_with_text_overlay",
    ):
        generation_input = _enhance_image_route_prompt(generate_route, generation_input)
    target_generation_id = refinement_result.get("target_generation_id")  # Refinement에서 찾음
    is_text_modification = refinement_result.get("is_text_modification")

    if target_generation_id and intent != "modification":
        matched = None
        for gen in generation_history or []:
            if gen.get("id") == target_generation_id:
                matched = gen
                break
        if matched:
            target_type = matched.get("content_type")
            if target_type in ("image", "text"):
                logger.info(
                    "override intent to modification based on target_generation_id=%s content_type=%s",
                    target_generation_id,
                    target_type,
                )
                intent = "modification"
                generation_type = target_type

    if (
        intent == "modification"
        and generation_type == "image"
        and not target_generation_id
        and ingest.input_image is not None
    ):
        latest_generation = _resolve_target_generation(
            db=db,
            session_id=session_key,
            target_generation_id=None,
        )
        if latest_generation is None:
            logger.info(
                "fallback modification to generation: no prior image generation in session=%s, using uploaded image as reference",
                session_key,
            )
            intent = "generation"

    progress_queue: Optional[asyncio.Queue] = None
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None
    if generation_type in ("image", "text"):
        loop = asyncio.get_running_loop()
        progress_queue = asyncio.Queue()

        def progress_callback(event: Dict[str, Any]) -> None:
            payload = _build_generation_progress_payload(event)
            if payload:
                loop.call_soon_threadsafe(progress_queue.put_nowait, payload)

    try:
        if intent == "modification":
            yield {
                "type": "progress",
                "stage": "generating",
                "message": "광고를 수정하고 있습니다.",
                "generation_type": generation_type,
            }

            task = asyncio.create_task(
                handle_chat_revise(
                    db=db,
                    session_id=session_key,
                    target_generation_id=target_generation_id,
                    generation_input=generation_input,
                    uploaded_image=ingest.input_image,
                    generate_route=generate_route,
                    style=style,  # Intent에서 결정된 스타일 전달
                    aspect_ratio=aspect_ratio,  # Intent에서 결정된 비율 전달
                    industry=None,
                    need_rmbg=need_rmbg,
                    is_text_modification=is_text_modification,
                    strength=strength,  # Intent에서 결정된 강도 전달
                    background_mode=background_mode,
                    text_overlay=text_overlay,
                    chat_history=chat_history,
                    generation_history=generation_history,
                    progress_callback=progress_callback,
                )
            )
            if progress_queue is not None:
                while True:
                    if task.done() and progress_queue.empty():
                        break
                    try:
                        payload = await asyncio.wait_for(progress_queue.get(), timeout=0.2)
                    except asyncio.TimeoutError:
                        continue
                    yield payload
            result = await task
            if progress_queue is not None:
                while not progress_queue.empty():
                    yield progress_queue.get_nowait()
            output = result.get("output", {})

            yield {
                "type": "done",
                "intent": intent,
                "generate_route": generate_route,
                "output": output,
                "generation_id": result.get("generation_id"),
            }
            return

        # Generation
        if generation_type == "image":
            generation_message = "광고 이미지를 생성하고 있습니다."
        else:
            generation_message = "광고 문구를 생성하고 있습니다."
        yield {
            "type": "progress",
            "stage": "generating",
            "message": generation_message,
            "generation_type": generation_type,
        }

        notice_text = None
        if dual_request and intent == "generation":
            notice_text = "현재 생성은 이미지 또는 텍스트 중 한 가지씩만 지원하고 있습니다. 이번 요청에서는 이미지를 먼저 생성했습니다."

        task = asyncio.create_task(
            _execute_generation_pipeline(
                db=db,
                generation_input=generation_input,
                generation_type=generation_type,
                aspect_ratio=aspect_ratio,
                style=style,
                industry=industry,
                need_rmbg=need_rmbg,
                is_text_modification=is_text_modification,
                strength=strength,
                work_mode=work_mode,
                background_mode=background_mode,
                text_overlay=text_overlay,
                chat_history=chat_history,
                generation_history=generation_history,
                ingest=ingest,
                assistant_notice=notice_text,
                generate_route=generate_route,
                overlay_copy=(
                    _build_overlay_copy(message, industry)
                    if generate_route == "background_replace_with_text_overlay"
                    else None
                ),
                progress_callback=progress_callback,
            )
        )
        if progress_queue is not None:
            while True:
                if task.done() and progress_queue.empty():
                    break
                try:
                    payload = await asyncio.wait_for(progress_queue.get(), timeout=0.2)
                except asyncio.TimeoutError:
                    continue
                yield payload
        result = await task
        if progress_queue is not None:
            while not progress_queue.empty():
                yield progress_queue.get_nowait()
        output = result.get("output", {})

        yield {
            "type": "done",
            "intent": intent,
            "generate_route": generate_route,
            "output": output,
        }

    except HTTPException as exc:
        logger.warning("Stream failed with HTTPException: %s", exc.detail)
        message = exc.detail if isinstance(exc.detail, str) else "요청 처리 중 오류가 발생했습니다."
        yield {"type": "error", "message": message}
    except Exception as exc:
        logger.error(f"Stream failed: {exc}", exc_info=True)
        yield {"type": "error", "message": "요청 처리 중 오류가 발생했습니다."}


async def _execute_generation_pipeline(
    *,
    db: Session,
    generation_input: str,
    generation_type: str,
    aspect_ratio: Optional[str] = None,
    style: Optional[str] = None,
    industry: Optional[str] = None,
    need_rmbg: Optional[bool] = None,
    is_text_modification: Optional[bool] = None,
    strength: Optional[float] = None,
    work_mode: str = "ad",
    background_mode: str = "solid",
    text_overlay: bool = True,
    chat_history: Optional[List[Dict]] = None,
    generation_history: Optional[List[Dict]] = None,
    ingest: Optional[IngestResult] = None,
    assistant_notice: Optional[str] = None,
    generate_route: Optional[str] = None,
    overlay_copy: Optional[str] = None,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Dict:
    """
    생성 파이프라인 실행
    
    파라미터 우선순위:
    1. 명시적으로 전달된 값 (aspect_ratio, style)
    2. Intent 분석에서 자동 결정된 값
    3. 기본값
    """
    effective_aspect_ratio = aspect_ratio
    effective_style = style
    if generation_type == "image":
        effective_aspect_ratio = aspect_ratio or "1:1"
        effective_style = style or "ultra_realistic"

    logger.info(
        f"Generation pipeline: type={generation_type}, "
        f"ratio={effective_aspect_ratio}, style={effective_style}, industry={industry}"
    )
    if progress_callback:
        try:
            progress_callback({
                "event": "generation_pipeline_start",
                "generation_type": generation_type,
            })
        except Exception:
            pass

    # 콘텐츠 생성
    background_inpaint = generate_route in (
        "background_replace_composite",
        "background_replace_with_text_overlay",
    )
    scene_regeneration = False
    gen_result = await generate_contents(
        input_text=generation_input,
        input_image=ingest.input_image,
        generation_type=generation_type,
        style=style,
        aspect_ratio=aspect_ratio,
        industry=industry,  # 업종 정보도 전달 (프롬프트 생성 시 활용 가능)
        need_rmbg=need_rmbg,
        is_text_modification=is_text_modification,
        strength=strength,
        work_mode=work_mode,
        background_mode=background_mode,
        text_overlay=text_overlay,
        chat_history=chat_history,
        generation_history=generation_history,
        background_inpaint=background_inpaint,
        scene_regeneration=scene_regeneration,
        progress_callback=progress_callback,
    )

    # 새 광고 시스템을 사용했다면 이미 텍스트 오버레이가 적용되었으므로 건너뛰기
    if (generate_route == "background_replace_with_text_overlay" and overlay_copy and gen_result.output_image
        and not gen_result.used_new_ad_system):
        try:
            gen_result.output_image = _apply_text_overlay_to_output_image(
                gen_result.output_image,
                overlay_copy,
                industry,
            )
        except Exception as exc:
            logger.error("text overlay apply failed: %s", exc, exc_info=True)

    notices = [text for text in (overlay_copy, assistant_notice) if text]
    if notices:
        appended_notice = "\n\n".join(notices)
        if gen_result.output_text:
            gen_result.output_text = f"{gen_result.output_text}\n\n{appended_notice}"
        else:
            gen_result.output_text = appended_notice

    # 결과 저장
    persist_generation_result(
        db=db,
        session_id=ingest.session_id,
        gen=gen_result,
    )

    return {
        "session_id": ingest.session_id,
        "generate_route": generate_route,
        "output": gen_result.to_public_dict(),
    }


async def handle_chat_revise(
    *,
    db: Session,
    session_id: str,
    target_generation_id: Optional[int] = None,
    generation_input: Optional[str] = None,
    uploaded_image: Optional[dict] = None,
    generate_route: Optional[str] = None,
    style: Optional[str] = None,  # Intent에서 전달받음
    aspect_ratio: Optional[str] = None,  # Intent에서 전달받음
    industry: Optional[str] = None,
    need_rmbg: Optional[bool] = None,
    is_text_modification: Optional[bool] = None,
    strength: Optional[float] = None,  # Intent에서 전달받음
    background_mode: str = "solid",
    text_overlay: bool = True,
    chat_history: Optional[List[Dict]] = None,
    generation_history: Optional[List[Dict]] = None,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
):
    """
    광고 수정 요청 처리 서비스
    - 수정 시에도 Intent 분석 결과의 스타일/비율 적용 가능
    """

    latest_generation = None
    if uploaded_image is None:
        latest_generation = _resolve_target_generation(
            db=db,
            session_id=session_id,
            target_generation_id=target_generation_id,
        )

        if not latest_generation:
            raise HTTPException(404, "수정할 광고를 찾을 수 없습니다.")

    resolved_industry = _resolve_industry_for_revision(
        db=db,
        session_id=session_id,
        target_generation=latest_generation,
        override_industry=industry,
    )

    # 수정 파라미터 구성 (새 업로드가 있으면 그 이미지를 최우선 기준으로 사용)
    reference_payload = uploaded_image
    reference_source = "uploaded_image" if uploaded_image is not None else "target_output"
    if latest_generation is not None:
        reference_payload = (
            image_payload(latest_generation.output_image)
            or image_payload(latest_generation.input_image)
        )
        if not image_payload(latest_generation.output_image) and image_payload(latest_generation.input_image):
            reference_source = "target_input"
        if latest_generation.content_type == "image":
            origin_payload = _get_origin_payload_for_image_id(
                db=db,
                image_id=latest_generation.output_image_id,
                source="target_output_image_id",
            )
            if not origin_payload:
                origin_payload = _get_origin_payload_for_image_id(
                    db=db,
                    image_id=latest_generation.input_image_id,
                    source="target_input_image_id",
                )
            if origin_payload:
                reference_payload = origin_payload
                reference_source = "target_origin"
                logger.info(
                    "handle_chat_revise: selected origin as reference (generation_id=%s)",
                    latest_generation.id,
                )
            else:
                logger.warning(
                    "handle_chat_revise: no origin found; fallback to existing reference image"
                )
        if latest_generation.content_type == "image" and reference_payload is None:
            logger.error(
                "handle_chat_revise: reference_image_source=none (generation_id=%s)",
                latest_generation.id,
            )
            raise HTTPException(400, "참조 이미지가 없어 수정할 수 없습니다.")
    logger.info("reference_image_source=%s", reference_source)
    merged_input_text = generation_input or ""
    base_input_text = latest_generation.input_text or "" if latest_generation is not None else ""
    if uploaded_image is None and latest_generation is not None and latest_generation.content_type == "image" and base_input_text:
        if merged_input_text and merged_input_text.strip() != base_input_text.strip():
            merged_input_text = f"{base_input_text}\n수정 요청: {merged_input_text}"
        elif not merged_input_text:
            merged_input_text = base_input_text

    updated_params = {
        "input_text": merged_input_text,
        "generation_type": latest_generation.content_type if latest_generation is not None else "image",
        "style": style or (latest_generation.style if latest_generation is not None else None),  # Intent 결과 or 기존 스타일
        "aspect_ratio": aspect_ratio or (latest_generation.aspect_ratio if latest_generation is not None else None),  # Intent 결과 or 기존 비율
        "industry": resolved_industry,
        "reference_image": reference_payload,
        "strength": strength,  # Intent 결과 우선
    }
    if updated_params["generation_type"] == "image":
        updated_params["input_text"] = _enhance_image_route_prompt(
            generate_route,
            updated_params["input_text"],
        )


    # 콘텐츠 생성
    background_inpaint = generate_route in (
        "background_replace_composite",
        "background_replace_with_text_overlay",
    )
    scene_regeneration = False
    gen_result = await generate_contents(
        input_text=updated_params["input_text"],
        input_image=updated_params["reference_image"],  # 기존 생성물 또는 입력 이미지 사용
        generation_type=updated_params["generation_type"],
        style=updated_params["style"],
        aspect_ratio=updated_params["aspect_ratio"],
        industry=updated_params["industry"],
        need_rmbg=need_rmbg,
        is_text_modification=is_text_modification,
        strength=updated_params["strength"],
        background_mode=background_mode,
        text_overlay=text_overlay,
        chat_history=chat_history,
        generation_history=generation_history,
        background_inpaint=background_inpaint,
        scene_regeneration=scene_regeneration,
        progress_callback=progress_callback,
    )

    # 결과 저장
    gen_history = persist_generation_result(
        db=db,
        session_id=session_id,
        gen=gen_result,
    )

    return {
        "session_id": session_id,
        "generation_id": gen_history.id,
        "output": gen_result.to_public_dict(),
    }
