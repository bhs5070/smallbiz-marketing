import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.utils.config import settings


def get_process_db_module():
    import src.backend.process_db as process_db

    return process_db


def get_services_module():
    import src.backend.services as services

    return services


def get_image_file_response_func():
    from src.utils.image import get_image_file_response

    return get_image_file_response


def get_logger_helpers():
    from src.utils.logging import get_logger, setup_logging

    return get_logger, setup_logging


def get_preload_functions():
    from src.generation.image_generation.preload import start_model_preload
    from src.backend.rag_preload import start_rag_preload

    return start_model_preload, start_rag_preload


def get_router_modules():
    from src.backend.routers import admin, auth, chat

    return admin, auth, chat


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_logger, setup_logging = get_logger_helpers()
    process_db = get_process_db_module()
    start_model_preload, start_rag_preload = get_preload_functions()

    setup_logging()
    logger = get_logger(__name__)

    process_db.init_db()

    logger.info("Starting model preload in background...")
    device = settings.MODEL_DEVICE
    if device == "auto":
        try:
            import torch
            if torch.cuda.is_available():
                device = "cuda"
            elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                device = "mps"
            else:
                device = "cpu"
        except ImportError:
            device = "cpu"
    logger.info(f"Model device: {device}")
    start_model_preload(device=device)

    logger.info("Starting RAG preload in background...")
    start_rag_preload()
    logger.info("Server startup complete!")

    yield


def create_app() -> FastAPI:
    app = FastAPI(lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.mount(
        "/static",
        StaticFiles(directory="src/frontend/static"),
        name="static",
    )

    current_dir = os.path.dirname(os.path.abspath(__file__))

    @app.get("/")
    async def read_index():
        file_path = os.path.join(current_dir, "src", "frontend", "main.html")
        return FileResponse(file_path, headers={"Cache-Control": "no-store"})

    from src.backend.dependencies import optional_auth

    @app.get("/admin")
    async def read_admin(current_user=Depends(optional_auth)):
        if not current_user or not getattr(current_user, "is_admin", False):
            return RedirectResponse(url="/", status_code=302)
        file_path = os.path.join(current_dir, "src", "frontend", "admin.html")
        return FileResponse(file_path, headers={"Cache-Control": "no-store"})

    @app.get("/images/{file_hash}")
    def get_image(
        file_hash: str,
        request: Request,
        size: str | None = None,
        db=Depends(get_process_db_module().get_db),
    ):
        get_image_file_response = get_image_file_response_func()
        return get_image_file_response(db, file_hash, request=request, size=size)

    admin, auth, chat = get_router_modules()
    app.include_router(admin.router)
    app.include_router(auth.router)
    app.include_router(chat.router)

    return app


app = create_app()
