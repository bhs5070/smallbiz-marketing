from typing import Optional
import uuid
from sqlalchemy.orm import Session

from src.backend import process_db

VALID_CHAT_MODES = {"generate", "consult"}


def normalize_chat_mode(mode: Optional[str]) -> Optional[str]:
    if not isinstance(mode, str):
        return None
    cleaned = mode.strip().lower()
    if cleaned in VALID_CHAT_MODES:
        return cleaned
    return None


def build_mode_session_id(mode: Optional[str]) -> str:
    normalized_mode = normalize_chat_mode(mode)
    if normalized_mode:
        return f"{normalized_mode}:{uuid.uuid4()}"
    return str(uuid.uuid4())


def session_matches_mode(session_id: Optional[str], mode: Optional[str]) -> bool:
    normalized_mode = normalize_chat_mode(mode)
    if not normalized_mode or not isinstance(session_id, str):
        return True
    return session_id.startswith(f"{normalized_mode}:")


def normalize_session_id(session_id: Optional[str], mode: Optional[str] = None) -> str:
    if not session_id or str(session_id) in ("undefined", "null", "Null", "None"):
        return build_mode_session_id(mode)
    if not session_matches_mode(session_id, mode):
        return build_mode_session_id(mode)
    return session_id


def resolve_session_id(
    db: Session,
    current_user,
    session_id: Optional[str],
    mode: Optional[str] = None,
) -> Optional[str]:
    """
    세션 귀속/조회
    - session_id가 있으면 로그인 유저에 귀속 시도
    - 없으면 최신 session_id 조회
    """
    normalized_mode = normalize_chat_mode(mode)

    if session_id and session_matches_mode(session_id, normalized_mode):
        existing = process_db.get_chat_session(db, session_id)
        if existing is None:
            created = process_db.create_chat_session(db, session_id=session_id, user_id=current_user.user_id)
            return created.session_id if created else None
        attached = process_db.attach_session_to_user(db, session_id, current_user.user_id)
        if attached:
            return attached.session_id

    latest = process_db.get_latest_session_by_user_id(
        db,
        current_user.user_id,
        mode=normalized_mode,
    )
    if latest:
        return latest.session_id

    new_session_id = build_mode_session_id(normalized_mode)
    created = process_db.create_chat_session(db, session_id=new_session_id, user_id=current_user.user_id)
    return created.session_id if created else None

def ensure_chat_session(
    db: Session,
    session_id: Optional[str],
    user_id: Optional[int],
    mode: Optional[str] = None,
) -> str:
    """
    - session_id 조회
    - 없으면 DB에 생성
        - user_id 있으면 귀속
    """
    session_id = normalize_session_id(session_id, mode)
    chat_session = process_db.get_chat_session(db, session_id)
    
    if not chat_session:
        chat_session = process_db.create_chat_session(db, session_id=session_id, user_id=user_id)
    elif user_id and chat_session.user_id is None:
        process_db.attach_session_to_user(db, session_id, user_id)

    return chat_session.session_id
