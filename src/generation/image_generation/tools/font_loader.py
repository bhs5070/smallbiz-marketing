"""
Font Loader with Fallback Strategy
프로젝트 포함 폰트 우선 + 시스템 폴백

작성자: 이현석

프로젝트 폰트 현황:
✅ src/assets/fonts/ - 저장소에 포함되는 기본 폰트 위치

GCP 서버 폰트 현황:
✅ /usr/share/fonts/truetype/nanum/ - Nanum 폰트 패밀리
✅ /usr/share/fonts/opentype/noto/   - Noto CJK 폰트
✅ /usr/share/fonts/truetype/dejavu/ - DejaVu (폴백)
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Dict, List
from PIL import ImageFont

from src.utils.logging import get_logger

logger = get_logger(__name__)

PROJECT_FONT_DIR = Path(__file__).resolve().parents[3] / "assets" / "fonts"


@dataclass(frozen=True)
class FontEntry:
    path: Path
    index: int = 0

# ==============================================================================
# 폰트 경로 및 매핑
# ==============================================================================

# 프로젝트 포함 폰트 직접 경로 매핑
PROJECT_FONT_PATHS = {
    "NotoSansKR": FontEntry(PROJECT_FONT_DIR / "NotoSansCJK-Regular.ttc", index=1),
    "NotoSansKRBold": FontEntry(PROJECT_FONT_DIR / "NotoSansCJK-Bold.ttc", index=1),
    "NotoSerifKR": FontEntry(PROJECT_FONT_DIR / "NotoSerifCJK-Regular.ttc", index=1),
    "NotoSerifKRBold": FontEntry(PROJECT_FONT_DIR / "NotoSerifCJK-Bold.ttc", index=1),
    "AppleSDGothicNeo": FontEntry(PROJECT_FONT_DIR / "AppleSDGothicNeo.ttc", index=0),
    "AppleSDGothicNeoBold": FontEntry(PROJECT_FONT_DIR / "AppleSDGothicNeo.ttc", index=6),
    "PingFangSC": FontEntry(PROJECT_FONT_DIR / "PingFang.ttc", index=2),
    "PingFangSCBold": FontEntry(PROJECT_FONT_DIR / "PingFang.ttc", index=8),
    "HiraginoSansGB": FontEntry(PROJECT_FONT_DIR / "Hiragino Sans GB.ttc", index=0),
    "HiraginoSansGBBold": FontEntry(PROJECT_FONT_DIR / "Hiragino Sans GB.ttc", index=2),
}

# 시스템 폰트 직접 경로 매핑 (fallback)
SYSTEM_FONT_PATHS = {
    # Nanum 계열
    "NanumGothic": FontEntry(Path("/usr/share/fonts/truetype/nanum/NanumGothic.ttf")),
    "NanumGothicBold": FontEntry(Path("/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf")),
    "NanumBarunGothic": FontEntry(Path("/usr/share/fonts/truetype/nanum/NanumBarunGothic.ttf")),
    "NanumBarunGothicBold": FontEntry(Path("/usr/share/fonts/truetype/nanum/NanumBarunGothicBold.ttf")),
    "NanumMyeongjo": FontEntry(Path("/usr/share/fonts/truetype/nanum/NanumMyeongjo.ttf")),
    "NanumMyeongjoBold": FontEntry(Path("/usr/share/fonts/truetype/nanum/NanumMyeongjoBold.ttf")),

    # Noto CJK (TTC - TrueType Collection)
    "NotoSansKR": FontEntry(Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"), index=1),
    "NotoSansKRBold": FontEntry(Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"), index=1),
    "NotoSerifKR": FontEntry(Path("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"), index=1),
    "NotoSerifKRBold": FontEntry(Path("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"), index=1),

    # macOS CJK fallback
    "AppleSDGothicNeo": FontEntry(Path("/System/Library/Fonts/AppleSDGothicNeo.ttc"), index=0),
    "AppleSDGothicNeoBold": FontEntry(Path("/System/Library/Fonts/AppleSDGothicNeo.ttc"), index=6),
    "PingFangSC": FontEntry(Path("/System/Library/Fonts/PingFang.ttc"), index=2),
    "PingFangSCBold": FontEntry(Path("/System/Library/Fonts/PingFang.ttc"), index=8),
    "HiraginoSansGB": FontEntry(Path("/System/Library/Fonts/Hiragino Sans GB.ttc"), index=0),
    "HiraginoSansGBBold": FontEntry(Path("/System/Library/Fonts/Hiragino Sans GB.ttc"), index=2),

    # 폴백
    "DejaVu": FontEntry(Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")),
}

# 추가 커스텀 폰트 디렉토리 (선택)
CUSTOM_FONT_DIR = Path("/mnt/fonts")


class FontLoader:
    """
    폰트 로더: 프로젝트 폰트 우선 + 커스텀 폰트 + 시스템 폰트 폴백
    """

    def __init__(self):
        """초기화: 폰트 가용성 체크"""
        self._font_cache: Dict[str, FontEntry] = {}
        self._scan_fonts()

    def _scan_fonts(self):
        """프로젝트 폰트 및 커스텀/시스템 폰트 스캔"""
        logger.info("[FontLoader] Scanning fonts...")

        # 1. 시스템 폰트 먼저 로드 (최후 폴백)
        for family, entry in SYSTEM_FONT_PATHS.items():
            if entry.path.exists():
                self._font_cache[family] = entry
            else:
                logger.warning(f"Font not found: {family} at {entry.path}")

        # 2. 프로젝트 내 폰트로 덮어쓰기 (기본 우선순위)
        self._register_project_fonts()

        # 3. 커스텀 폰트로 덮어쓰기 (/mnt/fonts 우선)
        if CUSTOM_FONT_DIR.exists():
            logger.info(f"[FontLoader] Scanning custom fonts: {CUSTOM_FONT_DIR} (overrides system fonts)")
            self._scan_custom_fonts()

        # 4. 의미 기반 alias 보강
        self._register_aliases()

        # 로그 출력
        logger.info(f"[FontLoader] Loaded {len(self._font_cache)} fonts:")
        for family in sorted(self._font_cache.keys()):
            logger.info(f"  ✅ {family}")

    def _register_project_fonts(self):
        """저장소에 포함된 프로젝트 폰트를 우선 등록"""
        if not PROJECT_FONT_DIR.exists():
            logger.warning(f"Project font dir not found: {PROJECT_FONT_DIR}")
            return

        logger.info(f"[FontLoader] Scanning project fonts: {PROJECT_FONT_DIR}")
        for family, entry in PROJECT_FONT_PATHS.items():
            if entry.path.exists():
                if family in self._font_cache:
                    logger.info(f"  🔄 Override: {family} (project font overrides fallback)")
                else:
                    logger.info(f"  ✅ Project: {family}")
                self._font_cache[family] = entry
            else:
                logger.warning(f"Project font missing: {family} at {entry.path}")

    def _scan_custom_fonts(self):
        """커스텀 폰트 디렉토리 스캔 (TTF/OTF/TTC), 시스템 폰트 덮어쓰기"""
        for ext in ["*.ttf", "*.otf", "*.ttc"]:
            for font_file in CUSTOM_FONT_DIR.glob(ext):
                # 파일명을 family 이름으로 사용 (확장자 제거)
                family_name = font_file.stem

                # 덮어쓰기 여부 로그
                if family_name in self._font_cache:
                    logger.info(f"  🔄 Override: {family_name} (custom overrides system)")
                else:
                    logger.info(f"  ✅ Custom: {family_name}")

                # 무조건 커스텀 폰트로 덮어쓰기
                self._font_cache[family_name] = FontEntry(font_file)

    def _register_aliases(self):
        """정식 폰트가 없을 때 의미 기반 family alias 등록"""
        alias_candidates = {
            "NotoSansKR": ["AppleSDGothicNeo", "PingFangSC", "HiraginoSansGB", "NanumGothic"],
            "NotoSansKRBold": ["AppleSDGothicNeoBold", "PingFangSCBold", "HiraginoSansGBBold", "NanumGothicBold"],
            "NotoSerifKR": ["HiraginoSansGB", "PingFangSC", "AppleSDGothicNeo", "NanumMyeongjo"],
            "NotoSerifKRBold": ["HiraginoSansGBBold", "PingFangSCBold", "AppleSDGothicNeoBold", "NanumMyeongjoBold"],
        }

        for alias, candidates in alias_candidates.items():
            if alias in self._font_cache:
                continue

            for family in candidates:
                entry = self._font_cache.get(family)
                if entry is not None:
                    self._font_cache[alias] = entry
                    logger.info(f"  🔁 Alias: {alias} -> {family}")
                    break

    def get_font_entry(self, family: str) -> Optional[FontEntry]:
        """
        폰트 패밀리 이름으로 폰트 엔트리 반환

        Args:
            family: 폰트 패밀리 이름 (예: "NanumGothicBold")

        Returns:
            FontEntry: 폰트 파일 경로/인덱스 (없으면 None)
        """
        return self._font_cache.get(family)

    def get_font_path(self, family: str) -> Optional[Path]:
        entry = self.get_font_entry(family)
        return entry.path if entry else None

    def load_font(self, family: str, size: int, index: int = 0) -> ImageFont.FreeTypeFont:
        """
        PIL ImageFont 객체 생성

        Args:
            family: 폰트 패밀리 이름
            size: 폰트 크기 (픽셀)
            index: TTC 파일 내 폰트 인덱스 override
                   Noto CJK는 일반적으로 0=JP, 1=KR, 2=SC, 3=TC, 4=HK

        Returns:
            ImageFont.FreeTypeFont: PIL 폰트 객체
        """
        font_entry = self.get_font_entry(family)

        if font_entry is None:
            # Fallback 체인
            logger.warning(f"Font '{family}' not found, trying fallbacks")

            fallback_families = [
                "NotoSansKR",
                "AppleSDGothicNeo",
                "PingFangSC",
                "HiraginoSansGB",
                "NanumGothic",
                "NanumBarunGothic",
                "DejaVu",
            ]

            if "Bold" in family:
                fallback_families = [
                    "NotoSansKRBold",
                    "AppleSDGothicNeoBold",
                    "PingFangSCBold",
                    "HiraginoSansGBBold",
                    "NanumGothicBold",
                    "NanumBarunGothicBold",
                    "DejaVu",
                ]

            for fallback in fallback_families:
                font_entry = self.get_font_entry(fallback)
                if font_entry:
                    logger.info(f"   Using fallback: {fallback}")
                    break

            if font_entry is None:
                # 3. 최후의 수단: PIL 기본 폰트
                logger.warning(f"No fonts available, using PIL default")
                return ImageFont.load_default()

        try:
            # TTC 파일 처리 (Noto CJK)
            if font_entry.path.suffix == ".ttc":
                collection_index = font_entry.index if font_entry.index is not None else index
                return ImageFont.truetype(str(font_entry.path), size=size, index=collection_index)
            else:
                return ImageFont.truetype(str(font_entry.path), size=size)
        except Exception as e:
            logger.error(f"Failed to load font '{family}' from {font_entry.path}: {e}")
            return ImageFont.load_default()

    def get_available_fonts(self) -> List[str]:
        """사용 가능한 폰트 패밀리 목록 반환"""
        return sorted(self._font_cache.keys())

    def is_font_available(self, family: str) -> bool:
        """특정 폰트가 사용 가능한지 확인"""
        return family in self._font_cache


# ==============================================================================
# 전역 인스턴스 (싱글톤)
# ==============================================================================

_GLOBAL_FONT_LOADER: Optional[FontLoader] = None


def get_font_loader() -> FontLoader:
    """전역 FontLoader 인스턴스 반환 (Lazy Initialization)"""
    global _GLOBAL_FONT_LOADER

    if _GLOBAL_FONT_LOADER is None:
        _GLOBAL_FONT_LOADER = FontLoader()

    return _GLOBAL_FONT_LOADER


# ==============================================================================
# 편의 함수
# ==============================================================================

def load_font(family: str, size: int) -> ImageFont.FreeTypeFont:
    """
    폰트 로드 (전역 FontLoader 사용)

    Args:
        family: 폰트 패밀리 이름
        size: 폰트 크기 (픽셀)

    Returns:
        ImageFont.FreeTypeFont: PIL 폰트 객체
    """
    loader = get_font_loader()
    return loader.load_font(family, size)


def get_available_fonts() -> List[str]:
    """사용 가능한 폰트 목록 반환"""
    loader = get_font_loader()
    return loader.get_available_fonts()


def check_font_availability():
    """
    폰트 가용성 체크 및 리포트 출력 (디버깅용)
    """
    loader = get_font_loader()

    logger.info("\n" + "="*80)
    logger.info("FONT AVAILABILITY REPORT")
    logger.info("="*80)

    required_fonts = [
        "NotoSansKR",
        "NotoSansKRBold",
        "NotoSerifKR"
    ]

    for font_family in required_fonts:
        is_available = loader.is_font_available(font_family)
        status = "✅ Available" if is_available else "❌ Missing"

        if is_available:
            path = loader.get_font_path(font_family)
            logger.info(f"{status:20} {font_family:20} → {path.name}")
        else:
            logger.info(f"{status:20} {font_family:20}")

    logger.info("\n" + "="*80)
    logger.info("ALL AVAILABLE FONTS:")
    for font in loader.get_available_fonts():
        logger.info(f"  - {font}")
    logger.info("="*80 + "\n")


# ==============================================================================
# 메인 실행 (테스트)
# ==============================================================================

if __name__ == "__main__":
    # 폰트 가용성 체크
    check_font_availability()

    # 테스트: 폰트 로드
    logger.info("\nTesting font loading...")

    test_fonts = ["NotoSansKRBold", "NotoSerifKR", "NonExistentFont"]
    for font_name in test_fonts:
        try:
            font = load_font(font_name, 48)
            logger.info(f"✅ Loaded {font_name} at 48px")
        except Exception as e:
            logger.info(f"❌ Failed to load {font_name}: {e}")
