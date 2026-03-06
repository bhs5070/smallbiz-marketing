"""
Image Generation Service
통합 이미지 생성 서비스 레이어

여러 백엔드를 통합 관리하고, 프롬프트 처리/저장까지 포함한
end-to-end 이미지 생성 서비스 제공.

Usage:
    service = ImageGenerationService(backend_type="dalle")
    result = service.generate(user_input="카페 신메뉴 홍보")
    print(result["image_path"])
"""

import time
from pathlib import Path
from typing import Optional, Dict, Any, Literal, Callable

from PIL import Image

from src.utils.logging import get_logger

from .backends import create_backend, ImageBackend, GenerationResult
from .backends import get_available_backends
from .nodes.prompt_processor import PromptProcessorNode
from .nodes.save_image import SaveImageNode
from .config import (
    backend_config,
    aspect_ratio_templates,
    BackendType,
)

logger = get_logger(__name__)

# 기본 저장 경로
DEFAULT_STORAGE_DIR = Path("/mnt/data/generated")


class ImageGenerationService:
    """
    통합 이미지 생성 서비스

    백엔드 선택, 프롬프트 처리, 이미지 저장까지
    end-to-end 이미지 생성 워크플로우 제공.

    Features:
        - 백엔드 교체 가능 (local, dalle, stability)
        - 한글 프롬프트 자동 변환
        - 이미지 자동 저장
        - 폴백 지원 (API 실패 시 다른 백엔드 사용)

    Usage:
        # 기본 사용
        service = ImageGenerationService()
        result = service.generate(user_input="카페 신메뉴 홍보")

        # 백엔드 지정
        service = ImageGenerationService(backend_type="dalle")
        result = service.generate(user_input="카페 신메뉴 홍보")

        # 폴백 활성화
        service = ImageGenerationService(
            backend_type="dalle",
            fallback_backends=["stability", "local"]
        )
    """

    def __init__(
        self,
        backend_type: Optional[BackendType] = None,
        backend: Optional[ImageBackend] = None,
        fallback_backends: Optional[list] = None,
        storage_dir: Optional[Path] = None,
    ):
        """
        Args:
            backend_type: 사용할 백엔드 타입
            backend: 직접 주입할 백엔드 인스턴스
            fallback_backends: 폴백 백엔드 목록 (순서대로 시도)
            storage_dir: 이미지 저장 디렉토리
        """
        # 백엔드 설정
        if backend is not None:
            self._backend = backend
        elif backend_type is not None:
            self._backend = create_backend(backend_type)
        else:
            self._backend = create_backend(backend_config.DEFAULT_BACKEND)

        # 폴백 백엔드
        self._fallback_backends = fallback_backends or []

        # 저장 디렉토리
        self._storage_dir = storage_dir or DEFAULT_STORAGE_DIR
        self._storage_dir.mkdir(parents=True, exist_ok=True)

        # 프롬프트 프로세서 (lazy init)
        self._prompt_processor = None

        # 저장 노드 (lazy init)
        self._save_node = None

    @property
    def backend(self) -> ImageBackend:
        """현재 사용 중인 백엔드"""
        return self._backend

    @property
    def backend_name(self) -> str:
        """현재 백엔드 이름"""
        return self._backend.name

    def set_backend(self, backend_type: BackendType) -> None:
        """백엔드 변경"""
        self._backend = create_backend(backend_type)
        logger.info(f"Backend changed to: {backend_type}")

    def _get_prompt_processor(self) -> PromptProcessorNode:
        """프롬프트 프로세서 lazy initialization"""
        if self._prompt_processor is None:
            self._prompt_processor = PromptProcessorNode()
        return self._prompt_processor

    def _get_save_node(self) -> SaveImageNode:
        """저장 노드 lazy initialization"""
        if self._save_node is None:
            self._save_node = SaveImageNode(storage_dir=self._storage_dir)
        return self._save_node

    def generate(
        self,
        user_input: str,
        style: Literal["realistic", "ultra_realistic", "semi_realistic", "anime"] = "realistic",
        aspect_ratio: Literal["1:1", "3:4", "4:3", "16:9", "9:16"] = "1:1",
        industry: Optional[Literal["cafe", "restaurant", "retail", "service"]] = None,
        seed: Optional[int] = None,
        num_inference_steps: Optional[int] = None,
        negative_prompt: Optional[str] = None,
        save_image: bool = True,
        use_fallback: bool = True,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        이미지 생성 (end-to-end)

        Args:
            user_input: 한글 사용자 입력 (자동으로 영어 프롬프트로 변환)
            style: 이미지 스타일
            aspect_ratio: 이미지 비율
            industry: 업종 (참고용)
            seed: 랜덤 시드
            num_inference_steps: 추론 스텝 수
            negative_prompt: 네거티브 프롬프트
            save_image: 이미지 저장 여부
            use_fallback: 폴백 백엔드 사용 여부
            progress_callback: 진행 상황 콜백
            **kwargs: 백엔드별 추가 파라미터

        Returns:
            Dict[str, Any]: 생성 결과
                {
                    "success": bool,
                    "image": PIL.Image (save_image=False일 때만),
                    "image_path": str,
                    "filename": str,
                    "width": int,
                    "height": int,
                    "prompt": str,
                    "revised_prompt": str (DALL-E만),
                    "seed": int,
                    "backend": str,
                    "generation_time": float,
                    "error": str or None,
                }
        """
        start_time = time.time()

        def emit_progress(event: str, payload: Dict[str, Any] = None):
            if progress_callback:
                progress_callback({"event": event, **(payload or {})})

        try:
            emit_progress("start", {"backend": self._backend.name})

            # 1. 프롬프트 처리
            emit_progress("prompt_processing")
            prompt_processor = self._get_prompt_processor()
            prompt_result = prompt_processor.process({
                "user_input": user_input,
                "style": style,
                "industry": industry,
            })
            prompt = prompt_result["prompt"]

            logger.info(f"[Service] Prompt: {prompt[:100]}...")

            # 2. 해상도 가져오기
            width, height = aspect_ratio_templates.get_size(aspect_ratio)

            # 3. 이미지 생성 시도
            emit_progress("generation", {"backend": self._backend.name})

            result = self._try_generate(
                backend=self._backend,
                prompt=prompt,
                width=width,
                height=height,
                seed=seed,
                num_inference_steps=num_inference_steps,
                negative_prompt=negative_prompt,
                **kwargs
            )

            # 4. 폴백 시도 (실패한 경우)
            if not result.success and use_fallback and self._fallback_backends:
                for fallback_type in self._fallback_backends:
                    logger.warning(
                        f"[Service] Primary backend failed, trying fallback: {fallback_type}"
                    )
                    emit_progress("fallback", {"backend": fallback_type})

                    try:
                        fallback_backend = create_backend(fallback_type)
                        if fallback_backend.is_available():
                            result = self._try_generate(
                                backend=fallback_backend,
                                prompt=prompt,
                                width=width,
                                height=height,
                                seed=seed,
                                num_inference_steps=num_inference_steps,
                                negative_prompt=negative_prompt,
                                **kwargs
                            )
                            if result.success:
                                break
                    except Exception as e:
                        logger.warning(f"[Service] Fallback {fallback_type} failed: {e}")

            # 5. 결과 처리
            if not result.success:
                return {
                    "success": False,
                    "image": None,
                    "image_path": None,
                    "filename": None,
                    "width": width,
                    "height": height,
                    "prompt": prompt,
                    "seed": seed,
                    "backend": result.backend_name,
                    "generation_time": time.time() - start_time,
                    "error": result.error,
                    "error_code": result.error_code,
                }

            # 6. 이미지 저장
            image_path = None
            filename = None

            if save_image:
                emit_progress("saving")
                save_node = self._get_save_node()
                save_result = save_node.process({
                    "image": result.image,
                    "prompt": prompt,
                    "width": result.width,
                    "height": result.height,
                })
                image_path = save_result["image_path"]
                filename = save_result["filename"]

            generation_time = time.time() - start_time
            emit_progress("complete", {"generation_time": generation_time})

            output = {
                "success": True,
                "image_path": image_path,
                "filename": filename,
                "width": result.width,
                "height": result.height,
                "prompt": prompt,
                "seed": result.seed,
                "backend": result.backend_name,
                "generation_time": generation_time,
                "error": None,
            }

            # 저장하지 않을 경우 이미지 포함
            if not save_image:
                output["image"] = result.image

            # DALL-E 수정된 프롬프트
            if result.revised_prompt:
                output["revised_prompt"] = result.revised_prompt

            # 추가 메타데이터
            if result.metadata:
                output["metadata"] = result.metadata

            # 텍스트 데이터 (프롬프트 프로세서에서 추출)
            if "text_data" in prompt_result:
                output["text_data"] = prompt_result["text_data"]

            return output

        except Exception as e:
            import traceback
            error_msg = f"{str(e)}\n{traceback.format_exc()}"
            logger.error(f"[Service] Generation failed: {error_msg}")

            return {
                "success": False,
                "image": None,
                "image_path": None,
                "filename": None,
                "width": None,
                "height": None,
                "prompt": None,
                "seed": seed,
                "backend": self._backend.name,
                "generation_time": time.time() - start_time,
                "error": error_msg,
            }

    def _try_generate(
        self,
        backend: ImageBackend,
        prompt: str,
        width: int,
        height: int,
        **kwargs
    ) -> GenerationResult:
        """백엔드로 이미지 생성 시도"""
        if not backend.is_available():
            return GenerationResult(
                success=False,
                error=f"Backend {backend.name} is not available",
                error_code="BACKEND_UNAVAILABLE",
                backend_name=backend.name,
            )

        return backend.generate(
            prompt=prompt,
            width=width,
            height=height,
            **kwargs
        )

    def generate_raw(
        self,
        prompt: str,
        width: int = 1024,
        height: int = 1024,
        **kwargs
    ) -> GenerationResult:
        """
        프롬프트 처리 없이 직접 이미지 생성

        Args:
            prompt: 영어 프롬프트 (변환 없음)
            width: 이미지 너비
            height: 이미지 높이
            **kwargs: 백엔드별 추가 파라미터

        Returns:
            GenerationResult: 생성 결과 (이미지 저장 안 함)
        """
        return self._backend.generate(
            prompt=prompt,
            width=width,
            height=height,
            **kwargs
        )

    def is_available(self) -> bool:
        """현재 백엔드 사용 가능 여부"""
        return self._backend.is_available()

    def get_available_backends(self) -> list:
        """사용 가능한 모든 백엔드 목록"""
        return get_available_backends()

    def get_backend_info(self) -> Dict[str, Any]:
        """현재 백엔드 정보"""
        return self._backend.get_info()

    def __repr__(self) -> str:
        return (
            f"<ImageGenerationService("
            f"backend='{self._backend.name}', "
            f"available={self._backend.is_available()}"
            f")>"
        )
