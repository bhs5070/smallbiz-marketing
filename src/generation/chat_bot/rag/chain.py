"""
LangChain 기반 RAG 체인 (프롬프트 엔지니어링 통합)

기능:
- 데이터 파이프라인에서 생성한 Chroma 벡터스토어 로드 (data/vectorstore/chroma_db)
- 프롬프트 엔지니어링 (prompts.py) 통합
- 태스크 자동 분류 (recommend, ad_copy, strategy, etc.)
- 메타데이터 필터링 지원
- Reranker 옵션 (선택)
- 대화 히스토리 지원

사용법:
  python -m rag.chain

필요 패키지:
  pip install langchain langchain-openai langchain-community chromadb sentence-transformers
"""

from __future__ import annotations

import os
import queue as _queue_module
import threading
import time
from concurrent.futures import Future, TimeoutError as FutureTimeoutError
from typing import Any, Dict, List, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass, field

# .env 로드 — os.getenv() 호출 전에 먼저 실행
try:
    from dotenv import load_dotenv as _load_dotenv
    _load_dotenv()
except ImportError:
    pass

# 프롬프트 모듈 임포트
from .prompts import PromptBuilder, UserContext, IntentRouter

# --------------------------------------------
# 설정
# --------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
DATA_DIR = PROJECT_ROOT / "data" / "processed"
VECTORSTORE_DIR = DATA_DIR / "vectorstore" / "chroma_db"
# 임베딩 모델: E5-large multilingual (쿼리/문서 prefix 필요, CPU 최적화 버전)
# 변경 시 벡터스토어를 반드시 재빌드해야 함 (차원·거리 함수 불일치 방지)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-large")

# OpenAI 설정
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o")


# --------------------------------------------
# E5 임베딩 (큐잉 + 마이크로배치 지원)
# --------------------------------------------

# CPU 스레드 최적화 (벤치마크 결과: threads=2 최적)
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")

import torch
torch.set_num_threads(2)


@dataclass
class EmbedRequest:
    """임베딩 요청 객체"""
    text: str
    is_query: bool  # True: 쿼리, False: 문서
    future: Future  # _submit_request에서 명시적으로 생성 (스레드 간 공유 방지)


class E5Embeddings:
    """
    E5 모델용 LangChain 호환 임베딩 클래스

    Features:
    - 큐잉: 동시 encode 방지 (Lock 기반)
    - 마이크로배치: 짧은 시간 동안 요청 모아서 배치 처리
    - CPU 최적화: threads=2, VRAM 0GB

    벤치마크 결과 (p95 기준):
    - threads=2, batch_size=1: ~200ms (short query)
    - threads=2, batch_size=4: ~87ms per sentence
    """

    def __init__(
        self,
        model_name: str = EMBEDDING_MODEL,
        device: str = "cpu",
        batch_wait_ms: int = 50,
        max_batch_size: int = 8,
        enable_micro_batch: bool = True,
    ):
        from sentence_transformers import SentenceTransformer

        # CPU 사용으로 VRAM 절약 (이미지 생성 모델에 GPU 전체 양보)
        self.model = SentenceTransformer(model_name, device=device)
        self.device = device

        # 마이크로배치 설정
        self.batch_wait_ms = batch_wait_ms  # 배치 대기 시간 (ms)
        self.max_batch_size = max_batch_size  # 최대 배치 크기
        self.enable_micro_batch = enable_micro_batch

        # 큐잉 (동시 encode 방지) — queue.Queue로 별도 락 없이 스레드 안전 보장
        self._lock = threading.Lock()
        self._queue: _queue_module.Queue = _queue_module.Queue()
        # 임베딩 결과 캐시 (동일 쿼리 재인코딩 방지)
        self._embed_cache: Dict[str, List[float]] = {}
        self._cache_maxsize = 256  # LRU 캐시 최대 항목 수 (256쿼리 × ~6KB ≈ 1.5MB)

        # 마이크로배치 워커 스레드
        if enable_micro_batch:
            self._batch_thread = threading.Thread(target=self._batch_worker, daemon=True)
            self._batch_thread.start()
            self._shutdown = False

    def _sanitize_text(self, text: str) -> str:
        """텍스트 전처리 (None, 빈 문자열, 인코딩 문제 해결)"""
        if text is None:
            return ""
        if not isinstance(text, str):
            text = str(text)
        text = text.strip()
        if not text:
            return "empty query"
        text = text.encode('utf-8', 'surrogateescape').decode('utf-8', 'replace')
        return text

    def _encode_batch(self, texts: List[str], is_query: bool) -> List[List[float]]:
        """실제 인코딩 수행 (Lock으로 동시 실행 방지)"""
        prefix = "query: " if is_query else "passage: "
        prefixed = [prefix + t for t in texts]

        with self._lock:
            embeddings = self.model.encode(prefixed, normalize_embeddings=True)

        return embeddings.tolist()

    def _batch_worker(self):
        """마이크로배치 워커 스레드"""
        while not getattr(self, '_shutdown', False):
            time.sleep(self.batch_wait_ms / 1000.0)

            # 큐에서 최대 batch_size 만큼 가져오기 (queue.Queue: 별도 락 불필요)
            batch = []
            while len(batch) < self.max_batch_size:
                try:
                    batch.append(self._queue.get_nowait())
                except _queue_module.Empty:
                    break

            if not batch:
                continue

            # 쿼리/문서 분리
            query_requests = [r for r in batch if r.is_query]
            doc_requests = [r for r in batch if not r.is_query]

            # 쿼리 배치 처리
            if query_requests:
                texts = [self._sanitize_text(r.text) for r in query_requests]
                try:
                    embeddings = self._encode_batch(texts, is_query=True)
                    for req, emb in zip(query_requests, embeddings):
                        req.future.set_result(emb)
                except Exception as e:
                    for req in query_requests:
                        req.future.set_exception(e)

            # 문서 배치 처리
            if doc_requests:
                texts = [self._sanitize_text(r.text) for r in doc_requests]
                try:
                    embeddings = self._encode_batch(texts, is_query=False)
                    for req, emb in zip(doc_requests, embeddings):
                        req.future.set_result(emb)
                except Exception as e:
                    for req in doc_requests:
                        req.future.set_exception(e)

    def _submit_request(self, text: str, is_query: bool) -> Future:
        """마이크로배치 큐에 요청 제출 (Future를 여기서 생성해 스레드 간 공유 방지)"""
        future = Future()
        request = EmbedRequest(text=text, is_query=is_query, future=future)
        self._queue.put(request)
        return future

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """문서 임베딩 (오프라인 배치용 - 마이크로배치 미사용)"""
        # 오프라인 임베딩은 마이크로배치 없이 직접 처리 (효율성)
        sanitized = [self._sanitize_text(t) for t in texts]
        return self._encode_batch(sanitized, is_query=False)

    def embed_query(self, text: str) -> List[float]:
        """쿼리 임베딩 (온라인용 - 마이크로배치 + LRU 캐시 사용)"""
        sanitized = self._sanitize_text(text)

        # 캐시 확인 (동일 쿼리 재인코딩 방지)
        if sanitized in self._embed_cache:
            return self._embed_cache[sanitized]

        if self.enable_micro_batch:
            future = self._submit_request(sanitized, is_query=True)
            try:
                result = future.result(timeout=20.0)
            except FutureTimeoutError:
                # 재시도: 짧은 타임아웃으로 빠르게 폴백 결정 (총 대기 25s → 40s 방지)
                try:
                    result = future.result(timeout=5.0)
                except FutureTimeoutError:
                    result = self._encode_batch([sanitized], is_query=True)[0]
        else:
            result = self._encode_batch([sanitized], is_query=True)[0]

        # 캐시 저장 (LRU 방식: 최대 크기 초과 시 가장 오래된 항목 제거)
        if len(self._embed_cache) >= self._cache_maxsize:
            try:
                oldest_key = next(iter(self._embed_cache))
                del self._embed_cache[oldest_key]
            except (StopIteration, KeyError):
                pass  # 동시 퇴거 경쟁으로 이미 삭제된 경우 무시
        self._embed_cache[sanitized] = result
        return result

    def shutdown(self):
        """워커 스레드 종료"""
        self._shutdown = True
        if hasattr(self, '_batch_thread'):
            self._batch_thread.join(timeout=1.0)


# --------------------------------------------
# RAG 체인 클래스
# --------------------------------------------
class SmallBizRAG:
    """
    소상공인 마케팅 상담 RAG 체인

    Features:
    - 프롬프트 엔지니어링 통합
    - 태스크 자동 분류
    - 대화 히스토리 관리
    - 메타데이터 필터링
    """

    def __init__(
        self,
        vectorstore_dir: Path | str = VECTORSTORE_DIR,
        llm_model: str = LLM_MODEL,
        use_reranker: bool = False,
        use_hybrid: bool = True,
    ):
        import chromadb
        from langchain_chroma import Chroma
        from langchain_openai import ChatOpenAI

        # 벡터스토어 로드
        print("벡터스토어 로드 중...")
        self.embeddings = E5Embeddings()

        self.vectorstore = Chroma(
            persist_directory=str(vectorstore_dir),
            embedding_function=self.embeddings,
            collection_name="smallbiz_places",
            create_collection_if_not_exists=False,
        )
        # 문서 수 확인 (langchain_chroma 호환)
        try:
            doc_count = len(self.vectorstore.get()["ids"])
        except Exception:
            doc_count = "알 수 없음"
        print(f"  로드 완료: {doc_count}개 문서")

        # LLM 초기화
        self.llm = ChatOpenAI(
            model=llm_model,
            temperature=0.7,
            api_key=OPENAI_API_KEY,
        )

        # 프롬프트 빌더
        self.prompt_builder = PromptBuilder()

        # 의도 분류기
        self.intent_router = IntentRouter()

        # Reranker (선택)
        self.use_reranker = use_reranker
        self.reranker = None
        if use_reranker:
            from sentence_transformers import CrossEncoder
            print("Reranker 로드 중...")
            self.reranker = CrossEncoder("BAAI/bge-reranker-v2-m3")

        # 대화 히스토리
        self.chat_history: List[Dict[str, str]] = []

        # BM25 인덱스 초기화 (하이브리드 검색)
        self._bm25_available = False
        if use_hybrid:
            self._build_bm25_index()

    def _sanitize_text(self, text: str) -> str:
        """텍스트 전처리 (서로게이트 문자 제거)"""
        if text is None:
            return ""
        if not isinstance(text, str):
            text = str(text)
        # 서로게이트 문자 제거
        text = text.encode('utf-8', 'surrogateescape').decode('utf-8', 'replace')
        return text

    def _build_bm25_index(self) -> None:
        """BM25 인덱스 빌드 (하이브리드 검색용)"""
        try:
            from rank_bm25 import BM25Okapi
        except ImportError:
            print("  rank_bm25 미설치 — Dense 단독 검색 사용 (pip install rank-bm25)")
            return
        try:
            all_data = self.vectorstore.get(include=["documents", "metadatas", "ids"])
            docs = all_data.get("documents", [])
            if not docs:
                return
            self._bm25_docs = docs
            self._bm25_metadatas = all_data.get("metadatas", [])
            self._bm25_ids = all_data.get("ids", [])
            tokenized = [d.split() for d in docs]
            self._bm25 = BM25Okapi(tokenized)
            self._bm25_available = True
            print(f"  BM25 인덱스 빌드 완료: {len(docs)}개 문서")
        except Exception as e:
            print(f"  BM25 인덱스 빌드 실패 ({e}) — Dense 단독 검색으로 폴백")

    def _bm25_search(
        self,
        query: str,
        k: int,
        filter: Optional[Dict[str, Any]] = None,
    ) -> List[Tuple]:
        """BM25 키워드 검색"""
        from langchain_core.documents import Document
        tokenized_query = query.split()
        scores = self._bm25.get_scores(tokenized_query)

        indexed = list(enumerate(scores))
        if filter:
            indexed = [
                (i, s) for i, s in indexed
                if all(self._bm25_metadatas[i].get(fk) == fv for fk, fv in filter.items())
            ]
        indexed.sort(key=lambda x: x[1], reverse=True)

        results = []
        for idx, score in indexed[:k]:
            doc = Document(page_content=self._bm25_docs[idx], metadata=self._bm25_metadatas[idx])
            results.append((doc, float(score)))
        return results

    def _rrf_merge(
        self,
        dense_results: List[Tuple],
        bm25_results: List[Tuple],
        k: int,
        rrf_k: int = 60,  # RRF 상수: 순위 간 점수 차를 평탄화. 논문 권장값 60
    ) -> List[Tuple]:
        """Reciprocal Rank Fusion으로 Dense + BM25 결과 합산"""
        scores: Dict[str, float] = {}
        docs: Dict[str, Any] = {}

        for rank, (doc, _) in enumerate(dense_results):
            doc_id = doc.metadata.get("doc_id", doc.page_content[:50])
            scores[doc_id] = scores.get(doc_id, 0) + 1.0 / (rrf_k + rank + 1)
            docs[doc_id] = doc

        for rank, (doc, _) in enumerate(bm25_results):
            doc_id = doc.metadata.get("doc_id", doc.page_content[:50])
            scores[doc_id] = scores.get(doc_id, 0) + 1.0 / (rrf_k + rank + 1)
            docs[doc_id] = doc

        merged = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return [(docs[doc_id], score) for doc_id, score in merged[:k]]

    def retrieve(
        self,
        query: str,
        k: int = 3,
        filter: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        문서 검색 (하이브리드 BM25+Dense + 선택적 Reranking)

        Args:
            query: 검색 쿼리
            k: 반환할 문서 수
            filter: 메타데이터 필터 (예: {"industry": "cafe"})

        Returns:
            검색된 문서 리스트
        """
        # 검색 범위: 리랭커/하이브리드 사용 시 여유 있게 확보
        search_k = k * 3 if self.use_reranker else (k * 2 if self._bm25_available else k)

        # 하이브리드 검색 (BM25 + Dense) 또는 Dense 단독
        if self._bm25_available:
            dense_results = self.vectorstore.similarity_search_with_score(
                query, k=search_k, filter=filter
            )
            bm25_results = self._bm25_search(query, search_k, filter)
            results: List[Tuple] = self._rrf_merge(dense_results, bm25_results, k=search_k)
        else:
            results = self.vectorstore.similarity_search_with_score(
                query, k=search_k, filter=filter
            )

        # Reranking (점수 보존)
        if self.use_reranker and self.reranker and len(results) > k:
            pairs = [(query, doc.page_content) for doc, _ in results]
            reranker_scores = self.reranker.predict(pairs)
            reranked = sorted(zip(reranker_scores, results), key=lambda x: x[0], reverse=True)
            results = [(doc, float(rscore)) for rscore, (doc, _) in reranked[:k]]
        else:
            results = results[:k]

        # 결과 포맷팅 (서로게이트 문자 제거, 점수 항상 float)
        retrieved = []
        for doc, score in results:
            retrieved.append({
                "content": self._sanitize_text(doc.page_content),
                "metadata": doc.metadata,
                "score": float(score),
            })

        return retrieved

    def generate(
        self,
        query: str,
        retrieved_docs: List[Dict[str, Any]],
        task: Optional[str] = None,
        user_context: Optional[UserContext] = None,
    ) -> str:
        """
        RAG 응답 생성 (프롬프트 엔지니어링 적용)

        Args:
            query: 사용자 질문
            retrieved_docs: 검색된 문서 리스트
            task: 태스크 유형 (None이면 자동 분류)
            user_context: 사용자 컨텍스트

        Returns:
            생성된 응답
        """
        # 태스크 자동 분류
        if task is None:
            task = self.prompt_builder.classify_task(query)

        # 프롬프트 생성
        messages = self.prompt_builder.build_prompt(
            query=query,
            retrieved_docs=retrieved_docs,
            task=task,
            user_context=user_context,
            chat_history=self.chat_history,
        )

        # LLM 호출
        response = self.llm.invoke(messages)

        # 히스토리 업데이트
        self._update_history(query, response.content)

        return response.content

    async def generate_stream(
        self,
        query: str,
        retrieved_docs: List[Dict[str, Any]],
        task: Optional[str] = None,
        user_context: Optional[UserContext] = None,
        chat_history: Optional[List[Dict[str, str]]] = None,
    ):
        """
        RAG 응답 스트리밍 생성 (프롬프트 엔지니어링 적용)
        """
        if task is None:
            task = self.prompt_builder.classify_task(query)

        if chat_history is None:
            chat_history = self.chat_history

        messages = self.prompt_builder.build_prompt(
            query=query,
            retrieved_docs=retrieved_docs,
            task=task,
            user_context=user_context,
            chat_history=chat_history,
        )

        stream = getattr(self.llm, "astream", None)
        if not callable(stream):
            response = self.llm.invoke(messages)
            content = getattr(response, "content", "") or ""
            if content:
                yield content
            return

        async for chunk in self.llm.astream(messages):
            if isinstance(chunk, str):
                content = chunk
            else:
                content = getattr(chunk, "content", None)
            if content:
                yield content

    def query(
        self,
        question: str,
        k: int = 5,
        filter: Optional[Dict[str, Any]] = None,
        task: Optional[str] = None,
        user_context: Optional[UserContext] = None,
    ) -> Dict[str, Any]:
        """
        RAG 파이프라인 실행 (검색 → 생성)

        Args:
            question: 사용자 질문
            k: 검색할 문서 수
            filter: 메타데이터 필터
            task: 태스크 유형 (None이면 자동 분류)
            user_context: 사용자 컨텍스트

        Returns:
            {
                "question": 질문,
                "answer": 답변,
                "task": 분류된 태스크,
                "intent": 의도 (rag/agent/mcp),
                "sources": 참조 매장 리스트,
            }
        """
        # 의도 분류
        intent = self.intent_router.classify(question)

        # 태스크 분류
        if task is None:
            task = self.prompt_builder.classify_task(question)

        # 검색
        retrieved = self.retrieve(question, k=k, filter=filter)

        # 지역 필터가 적용됐는데 데이터가 없을 때는 일반화된 답변 대신 지역 요청을 재확인
        if not retrieved and filter and filter.get("location"):
            location = filter.get("location")
            answer = (
                f"{location} 지역 사례 데이터가 아직 없어서 참고할 수 없어요. "
                "근처 동네나 다른 상권명으로도 찾아볼까요? "
                "업종/예산/목표를 다시 알려주시면 지역에 맞춰 다시 정리해 드릴게요."
            )
            self._update_history(question, answer)
            return {
                "question": question,
                "answer": answer,
                "task": task,
                "intent": intent,
                "sources": [],
            }

        # 생성
        answer = self.generate(
            question,
            retrieved,
            task=task,
            user_context=user_context,
        )

        return {
            "question": question,
            "answer": answer,
            "task": task,
            "intent": intent,
            "sources": [
                {
                    "title": doc["metadata"].get("title"),
                    "location": doc["metadata"].get("location"),
                    "industry": doc["metadata"].get("industry"),
                    "rating": doc["metadata"].get("rating"),
                }
                for doc in retrieved
            ],
        }

    def _update_history(self, query: str, answer: str):
        """대화 히스토리 업데이트"""
        # 서로게이트 문자 제거
        safe_query = self._sanitize_text(query)
        safe_answer = self._sanitize_text(answer)
        self.chat_history.append({"role": "user", "content": safe_query})
        self.chat_history.append({"role": "assistant", "content": safe_answer})

        # 최대 10턴 유지
        if len(self.chat_history) > 20:
            self.chat_history = self.chat_history[-20:]

    def clear_history(self):
        """대화 히스토리 초기화"""
        self.chat_history = []


# --------------------------------------------
# 테스트
# --------------------------------------------
def main():
    print("=" * 70)
    print("LangChain RAG 체인 테스트 (프롬프트 엔지니어링 통합)")
    print("=" * 70)

    if not OPENAI_API_KEY:
        print("OPENAI_API_KEY 환경변수를 설정하세요")
        return

    # RAG 초기화
    rag = SmallBizRAG(use_reranker=False)

    # 사용자 컨텍스트
    user_ctx = UserContext(
        industry="cafe",
        location="강남",
        budget=100000,
        goal="신규 고객 유치",
    )

    # 테스트 1: 예산 배분/캠페인 전략
    print("\n" + "-" * 50)
    print("테스트 1: 예산 배분/캠페인 전략")
    print("-" * 50)

    result = rag.query(
        question="신메뉴 출시했는데 예산 30만 원으로 인스타그램/네이버 어디에 얼마씩 집행하면 좋을까?",
        k=3,
        user_context=user_ctx,
    )

    print(f"\n질문: {result['question']}")
    print(f"태스크: {result['task']}")
    print(f"\n답변:\n{result['answer']}")

    # 테스트 2: 리뷰/쿠폰 없이 리텐션 캠페인 설계
    print("\n" + "-" * 50)
    print("테스트 2: 리텐션 캠페인 설계")
    print("-" * 50)

    result = rag.query(
        question="쿠폰 없이도 재방문 늘릴 만한 리텐션 캠페인 아이디어 알려줘",
        k=3,
        user_context=user_ctx,
    )

    print(f"\n질문: {result['question']}")
    print(f"태스크: {result['task']}")
    print(f"\n답변:\n{result['answer']}")

    # 테스트 3: 트렌드 질문 (의도 분류 확인)
    print("\n" + "-" * 50)
    print("테스트 3: 트렌드 질문 (의도 분류)")
    print("-" * 50)

    result = rag.query(
        question="요즘 유행하는 카페 마케팅 트렌드가 뭐야?",
        k=3,
    )

    print(f"\n질문: {result['question']}")
    print(f"태스크: {result['task']}")
    print(f"의도: {result['intent']}  ← Agent 사용 권장")
    print(f"\n답변:\n{result['answer'][:500]}...")

    # 테스트 4: 매장 사진 촬영 가이드 (네이버 업로드)
    print("\n" + "-" * 50)
    print("테스트 4: 매장 사진 촬영 가이드 (네이버 업로드)")
    print("-" * 50)

    result = rag.query(
        question="네이버에 올릴 매장 사진을 어떻게 찍어야 효과적일까?",
        k=3,
        user_context=user_ctx,
    )

    print(f"\n질문: {result['question']}")
    print(f"\n답변:\n{result['answer']}")

    print("\n" + "=" * 70)
    print("완료!")
    print("=" * 70)


if __name__ == "__main__":
    main()
