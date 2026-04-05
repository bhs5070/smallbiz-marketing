"""
애플리케이션 전역 상수 정의

모든 하드코딩된 값들을 여기서 중앙 관리합니다.
"""

from typing import Final


# ==================== 오버레이 설정 ====================
class OverlayConfig:
    """텍스트 오버레이 관련 설정"""

    # 텍스트 래핑
    MAX_CHARS_PER_LINE: Final[int] = 11
    MAX_LINES: Final[int] = 2

    # 폰트 설정
    DEFAULT_FONT_SIZE: Final[int] = 48
    SMALL_FONT_SIZE: Final[int] = 32

    # 여백 및 위치
    PADDING_TOP: Final[int] = 40
    PADDING_BOTTOM: Final[int] = 40
    PADDING_LEFT: Final[int] = 30
    PADDING_RIGHT: Final[int] = 30

    # 색상
    DEFAULT_TEXT_COLOR: Final[tuple] = (255, 255, 255)  # 흰색
    DEFAULT_SHADOW_COLOR: Final[tuple] = (0, 0, 0)  # 검은색

    # 배경
    BACKGROUND_OPACITY: Final[float] = 0.7


# ==================== 이미지 설정 ====================
class ImageConfig:
    """이미지 처리 관련 설정"""

    # 기본 이미지 크기
    DEFAULT_WIDTH: Final[int] = 1024
    DEFAULT_HEIGHT: Final[int] = 1024

    # 최대/최소 크기
    MAX_WIDTH: Final[int] = 2048
    MAX_HEIGHT: Final[int] = 2048
    MIN_WIDTH: Final[int] = 512
    MIN_HEIGHT: Final[int] = 512

    # 품질 설정
    JPEG_QUALITY: Final[int] = 90
    PNG_COMPRESSION: Final[int] = 6

    # 파일 크기 제한 (bytes)
    MAX_UPLOAD_SIZE: Final[int] = 10 * 1024 * 1024  # 10MB


# ==================== 텍스트 생성 설정 ====================
class TextGenerationConfig:
    """텍스트 생성 관련 설정"""

    # 길이 제한
    MAX_INPUT_LENGTH: Final[int] = 2000
    MAX_OUTPUT_LENGTH: Final[int] = 500
    MIN_OUTPUT_LENGTH: Final[int] = 10

    # Temperature 설정
    DEFAULT_TEMPERATURE: Final[float] = 0.7
    CREATIVE_TEMPERATURE: Final[float] = 0.9
    CONSERVATIVE_TEMPERATURE: Final[float] = 0.3


# ==================== 세션 및 히스토리 ====================
class SessionConfig:
    """세션 및 히스토리 관련 설정"""

    # 히스토리 페이지네이션
    DEFAULT_PAGE_SIZE: Final[int] = 15
    MAX_PAGE_SIZE: Final[int] = 100

    # 세션 유효기간 (초)
    SESSION_TIMEOUT: Final[int] = 3600 * 24  # 24시간

    # 대화 히스토리 최대 개수
    MAX_HISTORY_COUNT: Final[int] = 1000


# ==================== RAG 설정 ====================
class RAGConfig:
    """RAG (Retrieval-Augmented Generation) 설정"""

    # 검색 설정
    TOP_K_DOCUMENTS: Final[int] = 5
    SIMILARITY_THRESHOLD: Final[float] = 0.7

    # 청크 설정
    CHUNK_SIZE: Final[int] = 500
    CHUNK_OVERLAP: Final[int] = 50


# ==================== API 타임아웃 ====================
class TimeoutConfig:
    """API 호출 타임아웃 설정"""

    # OpenAI API
    OPENAI_TIMEOUT: Final[int] = 60
    OPENAI_STREAM_TIMEOUT: Final[int] = 120

    # Stability API
    STABILITY_TIMEOUT: Final[int] = 120
    STABILITY_UPLOAD_TIMEOUT: Final[int] = 180

    # 일반 HTTP 요청
    DEFAULT_HTTP_TIMEOUT: Final[int] = 30


# ==================== 파일 경로 ====================
class PathConfig:
    """파일 경로 관련 설정"""

    # 업로드 디렉토리
    UPLOAD_DIR: Final[str] = "uploads"
    TEMP_DIR: Final[str] = "temp"

    # 정적 파일
    STATIC_DIR: Final[str] = "static"
    IMAGES_DIR: Final[str] = "images"


# ==================== 에러 메시지 ====================
class ErrorMessages:
    """사용자 친화적인 에러 메시지"""

    # 인증 관련
    AUTH_FAILED: Final[str] = "아이디 또는 비밀번호가 일치하지 않습니다."
    AUTH_REQUIRED: Final[str] = "로그인이 필요합니다."
    TOKEN_EXPIRED: Final[str] = "세션이 만료되었습니다. 다시 로그인해주세요."

    # 생성 관련
    GENERATION_FAILED: Final[str] = "생성 중 오류가 발생했습니다. 다시 시도해주세요."
    IMAGE_TOO_LARGE: Final[str] = "이미지 파일이 너무 큽니다. 10MB 이하의 파일을 업로드해주세요."
    INVALID_IMAGE_FORMAT: Final[str] = "지원하지 않는 이미지 형식입니다."

    # 데이터베이스 관련
    DB_ERROR: Final[str] = "데이터베이스 오류가 발생했습니다."
    NOT_FOUND: Final[str] = "요청한 데이터를 찾을 수 없습니다."

    # 일반
    UNEXPECTED_ERROR: Final[str] = "예상치 못한 오류가 발생했습니다."
    INVALID_INPUT: Final[str] = "입력값이 올바르지 않습니다."


# ==================== 성공 메시지 ====================
class SuccessMessages:
    """사용자 친화적인 성공 메시지"""

    LOGIN_SUCCESS: Final[str] = "로그인되었습니다."
    LOGOUT_SUCCESS: Final[str] = "로그아웃되었습니다."
    SIGNUP_SUCCESS: Final[str] = "회원가입이 완료되었습니다."

    GENERATION_SUCCESS: Final[str] = "생성이 완료되었습니다."
    SAVE_SUCCESS: Final[str] = "저장되었습니다."
    DELETE_SUCCESS: Final[str] = "삭제되었습니다."
    UPDATE_SUCCESS: Final[str] = "수정되었습니다."
