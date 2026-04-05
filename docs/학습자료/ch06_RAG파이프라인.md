# Ch.06 RAG 파이프라인

## 1. 핵심 개념

### RAG (Retrieval-Augmented Generation)
- LLM이 학습하지 않은 도메인 지식을 외부 데이터에서 검색(Retrieve)하여 답변 생성(Generate)에 활용하는 패턴
- 핵심 흐름: 사용자 질문 → 벡터 검색 → 관련 문서 추출 → LLM에 컨텍스트로 주입 → 답변 생성

### 벡터스토어
- 텍스트를 벡터(임베딩)로 변환하여 유사도 기반 검색을 수행하는 데이터베이스
- ChromaDB: 로컬 영구 저장, 메타데이터 필터링 지원
- FAISS: Meta 개발, 대규모 벡터에 특화된 인메모리 검색

### 하이브리드 검색 (BM25 + Dense)
- **Dense Search**: 임베딩 벡터의 코사인 유사도 기반 — 의미적 유사성에 강함
- **BM25 (Sparse)**: TF-IDF 기반 키워드 매칭 — 정확한 키워드 매칭에 강함
- **RRF (Reciprocal Rank Fusion)**: 두 검색 결과의 순위를 합산하는 방법

### E5 임베딩 모델
- "EmbEddings from bidirEctional Encoder rEpresentations" (Microsoft)
- 쿼리와 문서에 각각 `"query: "`, `"passage: "` prefix를 붙여 임베딩
- 다국어 지원: `intfloat/multilingual-e5-large`

---

## 2. Shoppie 프로젝트 적용 사례

### 2-1. E5 임베딩 — 큐잉 + 마이크로배치 + 캐시

```python
# src/generation/chat_bot/rag/chain.py:74-227
class E5Embeddings:
    """
    Features:
    - 큐잉: 동시 encode 방지 (Lock 기반)
    - 마이크로배치: 짧은 시간 동안 요청을 모아 배치 처리
    - CPU 최적화: threads=2, VRAM 0GB (GPU는 이미지 생성에 양보)
    - LRU 캐시: 동일 쿼리 재인코딩 방지
    """

    def __init__(self, ...):
        # CPU 사용으로 VRAM 절약 (이미지 생성 모델에 GPU 전체 양보)
        self.model = SentenceTransformer(model_name, device="cpu")

        # 스레드 안전: queue.Queue (별도 락 불필요)
        self._queue: queue.Queue = queue.Queue()
        # 임베딩 결과 캐시
        self._embed_cache: Dict[str, List[float]] = {}
        self._cache_maxsize = 256
```

**마이크로배치 워커:**
```python
def _batch_worker(self):
    """50ms 간격으로 큐에서 최대 8개를 꺼내 배치 처리"""
    while not self._shutdown:
        time.sleep(self.batch_wait_ms / 1000.0)
        batch = []
        while len(batch) < self.max_batch_size:
            try:
                batch.append(self._queue.get_nowait())
            except queue.Empty:
                break
        # 쿼리/문서를 분리하여 각각 배치 인코딩
        query_requests = [r for r in batch if r.is_query]
        doc_requests = [r for r in batch if not r.is_query]
```

**LRU 캐시:**
```python
def embed_query(self, text: str) -> List[float]:
    sanitized = self._sanitize_text(text)
    if sanitized in self._embed_cache:
        return self._embed_cache[sanitized]  # 캐시 히트
    # ... 인코딩 수행 ...
    # 캐시 저장 (최대 256개, 초과 시 가장 오래된 항목 제거)
    if len(self._embed_cache) >= self._cache_maxsize:
        oldest_key = next(iter(self._embed_cache))
        del self._embed_cache[oldest_key]
    self._embed_cache[sanitized] = result
```

**왜 이렇게 했나?**
- **CPU 전용**: GPU는 이미지 생성(Flux/Stability)에 100% 양보 → 임베딩은 CPU에서 수행
- **마이크로배치**: 동시 요청이 들어오면 개별 처리 대신 모아서 한 번에 인코딩 → p95 응답시간 ~87ms/sentence
- **캐시**: 같은 질문이 반복되면 인코딩을 스킵 → 응답 시간 0ms
- **스레드 안전성**: `queue.Queue`는 내부적으로 Lock이 포함되어 별도 동기화 불필요

### 2-2. 하이브리드 검색 — BM25 + Dense + RRF

```python
# src/generation/chat_bot/rag/chain.py:387-413
def retrieve(self, query, k=3, filter=None):
    if self._bm25_available:
        # Dense 검색 (벡터 유사도)
        dense_results = self.vectorstore.similarity_search_with_score(query, k=search_k, filter=filter)
        # BM25 검색 (키워드 매칭)
        bm25_results = self._bm25_search(query, search_k, filter)
        # RRF로 합산
        results = self._rrf_merge(dense_results, bm25_results, k=search_k)
    else:
        results = self.vectorstore.similarity_search_with_score(query, k=search_k, filter=filter)
```

**RRF (Reciprocal Rank Fusion):**
```python
def _rrf_merge(self, dense_results, bm25_results, k, rrf_k=60):
    scores = {}
    for rank, (doc, _) in enumerate(dense_results):
        doc_id = doc.metadata.get("doc_id", ...)
        scores[doc_id] = scores.get(doc_id, 0) + 1.0 / (rrf_k + rank + 1)
    for rank, (doc, _) in enumerate(bm25_results):
        doc_id = doc.metadata.get("doc_id", ...)
        scores[doc_id] = scores.get(doc_id, 0) + 1.0 / (rrf_k + rank + 1)
    merged = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [(docs[doc_id], score) for doc_id, score in merged[:k]]
```

**왜 하이브리드인가?**
- Dense만: "강남 카페 마케팅" → 의미적으로 유사한 결과는 잘 찾지만, 특정 매장명 검색에 약함
- BM25만: 키워드 매칭은 좋지만, "매출 올리는 법" 같은 의미적 질문에 약함
- 하이브리드: 두 방식의 장점을 결합하여 검색 품질 향상

### 2-3. 벡터스토어 원자적 업데이트

```python
# src/generation/chat_bot/data/04_build_vectorstore.py:137-166
# 임시 디렉토리에 빌드 후 원자적 교체 (크래시 시 기존 DB 보호)
tmp_dir = tempfile.mkdtemp(dir=vectorstore_parent, prefix=".chroma_tmp_")
try:
    vectorstore = Chroma.from_documents(documents=documents, ...)

    # 기존 DB 백업 후 원자적 교체
    if os.path.exists(VECTORSTORE_DIR):
        os.rename(VECTORSTORE_DIR, backup_dir)  # 백업
    os.rename(tmp_dir, VECTORSTORE_DIR)          # 교체 (원자적)

    # 백업 정리
    shutil.rmtree(backup_dir)
except Exception:
    shutil.rmtree(tmp_dir, ignore_errors=True)   # 실패 시 임시 디렉토리 정리
    raise                                         # 기존 DB는 유지
```

**왜 이렇게 했나?**
- 벡터스토어 빌드 중 크래시가 발생하면 기존 DB가 손상될 수 있음
- 임시 디렉토리에 먼저 완성한 뒤 `os.rename()`으로 원자적 교체 → 크래시 시 기존 DB 보호
- 같은 파일시스템 내 `rename()`은 원자적(atomic) 연산

### 2-4. 메타데이터 필터링

```python
# 업종/지역으로 필터링 가능
results = rag.retrieve(
    query="인스타그램 마케팅 전략",
    k=5,
    filter={"industry": "cafe"}  # 카페 업종만 검색
)
```

---

## 3. 면접 예상 질문

### Q1. "RAG에서 검색 품질을 높이기 위해 어떤 시도를 했나요?"

> 세 가지를 적용했습니다. 첫째, BM25 + Dense 하이브리드 검색으로 키워드 매칭과 의미적 유사도를 동시에 활용합니다. 둘째, RRF(Reciprocal Rank Fusion)로 두 검색 결과의 순위를 합산하여 최종 순위를 결정합니다. 셋째, 선택적으로 Cross-Encoder Reranker(`BAAI/bge-reranker-v2-m3`)를 적용하여 최종 결과를 재정렬할 수 있도록 구현했습니다.

### Q2. "임베딩 모델의 스레드 안전성을 어떻게 보장했나요?"

> `sentence-transformers`의 `encode()`는 내부적으로 스레드 안전하지 않습니다. `threading.Lock`으로 동시 인코딩을 방지하고, `queue.Queue`로 요청을 직렬화했습니다. 마이크로배치 워커가 50ms 간격으로 큐에서 최대 8개 요청을 꺼내 배치 처리하여, Lock 경합을 최소화하면서도 처리량을 높였습니다.

### Q3. "ChromaDB를 선택한 이유는? FAISS와 비교하면?"

> ChromaDB는 메타데이터 필터링을 네이티브로 지원하고, 디스크 영구 저장이 기본입니다. Shoppie는 업종/지역별 필터링이 핵심 기능이므로 ChromaDB가 적합했습니다. FAISS는 대규모(수백만 벡터) 검색에 특화되어 있고 인메모리 기반이라 속도는 빠르지만, 메타데이터 필터링을 별도로 구현해야 합니다. Shoppie의 데이터 규모(수천 건)에서는 ChromaDB의 편의성이 더 큰 이점이었습니다.

### Q4. "벡터스토어 업데이트 시 서비스 다운타임은 없나요?"

> 원자적 업데이트 전략을 사용합니다. 새 벡터스토어를 임시 디렉토리에 완성한 뒤, `os.rename()`으로 기존 디렉토리와 교체합니다. 같은 파일시스템 내 rename은 원자적이므로 중간 상태가 존재하지 않습니다. 빌드 중 에러가 발생하면 임시 디렉토리만 삭제하고 기존 DB를 유지합니다.

---

## 4. 심화 학습 포인트

- **Chunk 전략**: 문서를 어떤 크기와 방식으로 분할할지 (고정 크기, 문장 단위, 의미 단위)
- **Query Transformation**: 사용자 질문을 검색에 적합하게 변환 (HyDE, Step-back Prompting)
- **Reranking 모델**: Cross-Encoder vs Bi-Encoder의 차이와 사용 시나리오
- **Multi-Vector Retrieval**: 하나의 문서에 대해 여러 벡터를 생성하여 검색 정확도를 높이는 방법
- **ColBERT**: Late Interaction 기반의 효율적인 리랭킹 방법
