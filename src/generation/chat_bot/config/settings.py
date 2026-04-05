"""
설정 관리 모듈

환경변수 및 설정값 관리
"""

import os
from dataclasses import dataclass, field
from typing import Optional
from functools import lru_cache


@dataclass
class Settings:
    """애플리케이션 설정"""

    # API Keys
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    cohere_api_key: str = field(default_factory=lambda: os.getenv("COHERE_API_KEY", ""))
    serpapi_api_key: str = field(default_factory=lambda: os.getenv("SERPAPI_API_KEY", ""))
    naver_client_id: str = field(default_factory=lambda: os.getenv("NAVER_CLIENT_ID", ""))
    naver_client_secret: str = field(default_factory=lambda: os.getenv("NAVER_CLIENT_SECRET", ""))

    # Model Settings
    # 실제 사용 임베딩 모델: chain.py의 E5Embeddings와 일치해야 함
    embedding_model: str = "intfloat/multilingual-e5-large"
    llm_model: str = "gpt-4o-mini"
    rerank_model: str = "BAAI/bge-reranker-v2-m3"  # CrossEncoder 리랭커

    # RAG Settings
    vector_store_path: str = "vector_store"
    top_k_retrieval: int = 10  # FAISS에서 가져올 후보 수
    top_k_rerank: int = 3  # Rerank 후 최종 수
    similarity_threshold: float = 0.7

    # Agent Settings
    agent_max_iterations: int = 3
    agent_timeout: int = 30  # seconds

    # Self-Refine Settings
    refine_threshold: float = 7.0  # 10점 만점 기준
    max_refine_iterations: int = 2

    # Memory Settings
    max_conversation_history: int = 10  # 최대 대화 턴 수

    # API Settings
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # Paths
    data_path: str = "data"
    cases_file: str = "cases.json"

    def validate(self) -> list[str]:
        """설정 유효성 검사"""
        errors = []

        if not self.openai_api_key:
            errors.append("OPENAI_API_KEY is not set")

        return errors

    @property
    def is_valid(self) -> bool:
        """설정이 유효한지 확인"""
        return len(self.validate()) == 0


@lru_cache()
def get_settings() -> Settings:
    """싱글톤 Settings 인스턴스 반환"""
    return Settings()

