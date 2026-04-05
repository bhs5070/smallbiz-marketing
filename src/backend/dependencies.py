"""
FastAPI 의존성 함수 모음

재사용 가능한 의존성 함수들을 정의합니다.
"""

from fastapi import Depends, HTTPException, Cookie
from sqlalchemy.orm import Session
from jose import JWTError
from typing import Optional

from src.backend import process_db, models
from src.utils.security import decode_token
from src.utils.constants import ErrorMessages
from src.utils.logging import get_logger

logger = get_logger(__name__)


def require_auth(
    access_token: Optional[str] = Cookie(default=None),
    db: Session = Depends(process_db.get_db),
) -> models.User:
    """
    인증 필수 의존성

    - JWT 토큰을 검증하고 사용자 정보를 반환
    - 토큰이 없거나 유효하지 않으면 401 에러 발생

    사용 예:
        @router.get("/protected")
        def protected_endpoint(user: models.User = Depends(require_auth)):
            return {"user_id": user.user_id}
    """
    if not access_token:
        raise HTTPException(status_code=401, detail=ErrorMessages.AUTH_REQUIRED)

    try:
        payload = decode_token(access_token)
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail=ErrorMessages.TOKEN_EXPIRED)

    user = process_db.get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=401, detail=ErrorMessages.AUTH_REQUIRED)

    return user


def optional_auth(
    access_token: Optional[str] = Cookie(default=None),
    db: Session = Depends(process_db.get_db),
) -> Optional[models.User]:
    """
    인증 선택적 의존성

    - JWT 토큰이 있으면 검증하고 사용자 정보 반환
    - 토큰이 없거나 유효하지 않으면 None 반환 (에러 없음)
    - 게스트 접근을 허용하는 엔드포인트에서 사용

    사용 예:
        @router.get("/public")
        def public_endpoint(user: Optional[models.User] = Depends(optional_auth)):
            if user:
                return {"user_id": user.user_id}
            return {"message": "Guest access"}
    """
    if not access_token:
        logger.debug("optional_auth: 토큰 없음, 게스트로 처리")
        return None

    try:
        payload = decode_token(access_token)
        user_id = int(payload.get("sub"))
        user = process_db.get_user_by_id(db, user_id)

        if not user:
            logger.info(f"optional_auth: 사용자 없음 user_id={user_id}, 게스트로 처리")
            return None

        return user

    except (JWTError, TypeError, ValueError) as e:
        logger.info(f"optional_auth: 토큰이 유효하지 않아 게스트로 처리 - {str(e)}")
        return None


def require_admin(
    user: models.User = Depends(require_auth),
) -> models.User:
    """
    관리자 권한 필수 의존성

    - require_auth에 추가로 관리자 권한 확인
    - 관리자가 아니면 403 에러 발생

    사용 예:
        @router.get("/admin/users")
        def admin_endpoint(admin: models.User = Depends(require_admin)):
            return {"admin_id": admin.user_id}
    """
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="관리자 권한이 필요합니다.")

    return user


