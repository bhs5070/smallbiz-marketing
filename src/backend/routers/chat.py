import asyncio
import json
import re
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session
from typing import Optional

import src.backend.process_db as process_db
import src.backend.services as services
import src.backend.schemas as schemas
from src.backend.dependencies import require_auth, optional_auth
from src.utils.logging import get_logger
from src.utils.session import resolve_session_id, normalize_chat_mode

logger = get_logger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


def _resolve_generation_options(
    *,
    message: str,
    background_mode: Optional[str],
    text_overlay: Optional[str],
) -> tuple[str, bool]:
    normalized_message = (message or "").lower()
    if background_mode is None:
        bg_keywords = ["배경", "테이블", "카페", "나무", "벽", "바닥", "풍경", "실내", "야외"]
        resolved_background_mode = "ai" if any(kw in message for kw in bg_keywords) else "solid"
    else:
        resolved_background_mode = background_mode

    if text_overlay is None:
        text_keywords = ["문구", "가격", "텍스트", "글자", "써", "넣어"]
        has_price_pattern = re.search(r"\d[\d,]*\s*원\b", message or "") is not None
        no_text_markers = [
            "텍스트 없이", "텍스트 없는", "문구 없이", "문구 없는",
            "글자 없이", "글씨 없이", "텍스트 빼고", "문구 빼고",
            "no text", "without text",
        ]
        explicitly_no_text = any(marker in normalized_message for marker in no_text_markers)
        text_overlay_bool = (any(kw in message for kw in text_keywords) or has_price_pattern) and not explicitly_no_text
    else:
        text_overlay_bool = text_overlay.lower() == "true"

    return resolved_background_mode, text_overlay_bool

@router.post("/message/stream")
async def chat_message_stream(
    message: str = Form(..., description="사용자 메시지"),
    session_id: Optional[str] = Form(None, description="세션 ID (선택)"),
    mode: Optional[str] = Form(None, description="서비스 모드 (generate|consult)"),
    image: Optional[UploadFile] = File(None, description="업로드 이미지 (선택)"),
    work_mode: str = Form("ad", description="작업 모드 (ad, enhance)"),
    aspect_ratio: str = Form("1:1", description="이미지 비율 (1:1, 3:4, 4:3, 9:16, 16:9)"),
    background_mode: Optional[str] = Form(None, description="배경 모드 (solid, ai) - None이면 자동 감지"),
    text_overlay: Optional[str] = Form(None, description="텍스트 오버레이 활성화 여부 - None이면 자동 감지"),
    db: Session = Depends(process_db.get_db),
    current_user=Depends(optional_auth),
):
    """
    챗봇에 메시지 전송 (스트리밍)
    - consulting 응답을 SSE로 스트리밍
    """
    user_id = current_user.user_id if current_user else None
    # 사용자 프로필에서 업종/지역 정보 추출 (RAG 필터링용)
    user_industry = getattr(current_user, 'industry', None) if current_user else None
    user_region = getattr(current_user, 'region', None) if current_user else None

    background_mode, text_overlay_bool = _resolve_generation_options(
        message=message,
        background_mode=background_mode,
        text_overlay=text_overlay,
    )

    # Debug logging
    logger.info(f"[ChatAPI] Received: work_mode={work_mode}, aspect_ratio={aspect_ratio}, background_mode={background_mode} (auto), text_overlay={text_overlay_bool} (auto)")

    async def event_stream():
        try:
            async for payload in services.handle_chat_message_stream(
                db=db,
                session_id=session_id,
                user_id=user_id,
                message=message,
                mode=mode,
                image=image,
                user_industry=user_industry,
                user_region=user_region,
                work_mode=work_mode,
                aspect_ratio=aspect_ratio,
                background_mode=background_mode,
                text_overlay=text_overlay_bool,
            ):
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        except (asyncio.CancelledError, GeneratorExit):
            logger.info("chat_message_stream: 클라이언트 연결 종료 (disconnect)")
            return
        except Exception as exc:
            logger.error(f"chat_message_stream failed: {exc}", exc_info=True)
            error_payload = {"type": "error", "message": "요청 처리 중 오류가 발생했습니다."}
            yield f"data: {json.dumps(error_payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/message/debug")
async def chat_message_debug(
    message: str = Form(..., description="사용자 메시지"),
    session_id: Optional[str] = Form(None, description="세션 ID (선택)"),
    mode: Optional[str] = Form(None, description="서비스 모드 (generate|consult)"),
    image: Optional[UploadFile] = File(None, description="업로드 이미지 (선택)"),
    work_mode: str = Form("ad", description="작업 모드 (ad, enhance)"),
    aspect_ratio: str = Form("1:1", description="이미지 비율 (1:1, 3:4, 4:3, 9:16, 16:9)"),
    background_mode: Optional[str] = Form(None, description="배경 모드 (solid, ai) - None이면 자동 감지"),
    text_overlay: Optional[str] = Form(None, description="텍스트 오버레이 활성화 여부 - None이면 자동 감지"),
    db: Session = Depends(process_db.get_db),
    current_user=Depends(optional_auth),
):
    user_id = current_user.user_id if current_user else None
    user_industry = getattr(current_user, "industry", None) if current_user else None
    user_region = getattr(current_user, "region", None) if current_user else None
    background_mode, text_overlay_bool = _resolve_generation_options(
        message=message,
        background_mode=background_mode,
        text_overlay=text_overlay,
    )

    logger.info(
        "[ChatAPI][Debug] Received: work_mode=%s, aspect_ratio=%s, background_mode=%s, text_overlay=%s",
        work_mode,
        aspect_ratio,
        background_mode,
        text_overlay_bool,
    )

    payloads = []
    try:
        generator = services.handle_chat_message_stream(
            db=db,
            session_id=session_id,
            user_id=user_id,
            message=message,
            mode=mode,
            image=image,
            user_industry=user_industry,
            user_region=user_region,
            work_mode=work_mode,
            aspect_ratio=aspect_ratio,
            background_mode=background_mode,
            text_overlay=text_overlay_bool,
        )

        for _ in range(4):
            payload = await asyncio.wait_for(anext(generator), timeout=12)
            payloads.append(payload)
            if payload.get("type") in {"done", "error"}:
                break

        return JSONResponse(
            {
                "ok": True,
                "payload_count": len(payloads),
                "payloads": payloads,
            }
        )
    except asyncio.TimeoutError:
        logger.error("[ChatAPI][Debug] Timeout while waiting for first payloads")
        return JSONResponse(
            {
                "ok": False,
                "error": "timeout",
                "payload_count": len(payloads),
                "payloads": payloads,
            },
            status_code=504,
        )
    except Exception as exc:
        logger.error("[ChatAPI][Debug] Failed: %s", exc, exc_info=True)
        return JSONResponse(
            {
                "ok": False,
                "error": str(exc),
                "payload_count": len(payloads),
                "payloads": payloads,
            },
            status_code=500,
        )


@router.post("/session", response_model=schemas.SessionResponse)
def get_chat_session(
    payload: schemas.SessionRequest,
    current_user=Depends(require_auth),
    db: Session = Depends(process_db.get_db),
):
    mode = normalize_chat_mode(payload.mode)
    session_id = resolve_session_id(db, current_user, payload.session_id, mode=mode)
    return {"session_id": session_id, "mode": mode}


@router.get("/sessions", response_model=schemas.ConversationListResponse)
def get_user_sessions(
    favorites_only: bool = False,
    current_user=Depends(require_auth),
    db: Session = Depends(process_db.get_db),
):
    items = process_db.list_sessions_by_user_id(
        db,
        current_user.user_id,
        favorites_only=favorites_only,
    )
    return {"items": items}


@router.post("/sessions/{session_id:path}/favorite", response_model=schemas.ConversationActionResponse)
def toggle_session_favorite(
    session_id: str,
    current_user=Depends(require_auth),
    db: Session = Depends(process_db.get_db),
):
    session = process_db.toggle_session_favorite(db, current_user.user_id, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="대화를 찾을 수 없습니다.")
    return {"ok": True, "session_id": session.session_id, "is_favorite": bool(session.is_favorite)}


@router.delete("/sessions/{session_id:path}", response_model=schemas.ConversationActionResponse)
def delete_session(
    session_id: str,
    current_user=Depends(require_auth),
    db: Session = Depends(process_db.get_db),
):
    session = process_db.soft_delete_session(db, current_user.user_id, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="대화를 찾을 수 없습니다.")
    return {"ok": True, "session_id": session.session_id}


@router.patch("/sessions/{session_id:path}/title", response_model=schemas.ConversationActionResponse)
def update_session_title(
    session_id: str,
    payload: schemas.ConversationTitleUpdateRequest,
    current_user=Depends(require_auth),
    db: Session = Depends(process_db.get_db),
):
    session = process_db.update_session_title(db, current_user.user_id, session_id, payload.title)
    if not session:
        raise HTTPException(status_code=404, detail="대화를 찾을 수 없습니다.")
    return {"ok": True, "session_id": session.session_id, "title": session.custom_title}


@router.get("/history", response_model=schemas.HistoryPage)
def get_chat_history_page(
    limit: int = 15,
    cursor: Optional[int] = None,
    session_id: Optional[str] = None,
    mode: Optional[str] = None,
    current_user=Depends(optional_auth),
    db: Session = Depends(process_db.get_db),
):
    """
    유저의 대화 히스토리 페이지 조회
    - limit: 한 페이지에 불러올 아이템 수  
    - cursor: 다음 페이지를 불러오기 위한 커서 ID (없으면 첫 페이지)
    """
    normalized_mode = normalize_chat_mode(mode)
    if current_user:
        resolved_session_id = resolve_session_id(db, current_user, session_id, mode=normalized_mode)
    else:
        if not session_id:
            raise HTTPException(status_code=401, detail="유효하지 않은 사용자")
        resolved_session_id = session_id
    items, next_cursor = process_db.get_session_history_page(
        db=db,
        session_id=resolved_session_id,
        cursor_id=cursor,
        limit=limit,
    )
    return {"items": items, "next_cursor": next_cursor}
