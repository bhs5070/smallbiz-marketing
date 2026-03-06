# ADR-003: 임베딩 모델 선택

- **상태**: 승인됨
- **날짜**: 2026-03-06
- **의사결정자**: 배현석
- **관련 파트**: Chat Bot (RAG)

---

## 맥락 (Context)

RAG 시스템에서 문서 검색을 위한 임베딩 모델 선택이 필요합니다.
개발 환경이 MacBook Air M2로 변경되면서 GPU 없이도 동작해야 합니다.

**현재 상황:**
- 기존: intfloat/multilingual-e5-large (로컬, CPU 모드)
- 문제: M2에서 메모리 사용량 우려

---

## 검토한 옵션들 (Options)

### 옵션 1: E5 로컬 유지 (현재 방식)

```python
from sentence_transformers import SentenceTransformer
model = SentenceTransformer("intfloat/multilingual-e5-large", device="cpu")
```

| 항목 | 내용 |
|------|------|
| **메모리** | 1-2GB RAM |
| **속도** | ~200ms/쿼리 (CPU) |
| **정확도** | Recall@5 88.5% (검증됨) |
| **비용** | 무료 |
| **오프라인** | 가능 |

---

### 옵션 2: OpenAI Embedding API

```python
from openai import OpenAI
client = OpenAI()

response = client.embeddings.create(
    model="text-embedding-3-small",
    input="검색 쿼리"
)
```

| 항목 | 내용 |
|------|------|
| **메모리** | 0GB (API) |
| **속도** | ~100ms/쿼리 (네트워크 의존) |
| **정확도** | Recall@5 ~82.5% (6%p 하락 예상*) |
| **비용** | $0.00002/1K tokens |
| **오프라인** | 불가 |

*README의 기존 실험 결과 참조

---

### 옵션 3: Cohere Embedding API

```python
import cohere
co = cohere.Client(api_key)

response = co.embed(
    texts=["검색 쿼리"],
    model="embed-multilingual-v3.0"
)
```

| 항목 | 내용 |
|------|------|
| **메모리** | 0GB (API) |
| **속도** | ~150ms/쿼리 |
| **정확도** | 미측정 |
| **비용** | $0.0001/1K tokens |
| **오프라인** | 불가 |

---

### 옵션 4: 하이브리드 (개발: 로컬, 프로덕션: API)

```python
if os.getenv("ENV") == "production":
    embedder = OpenAIEmbedding()
else:
    embedder = E5Embedding()
```

---

## 비교 요약

| 기준 | E5 로컬 | OpenAI API | Cohere API |
|------|---------|------------|------------|
| **정확도** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐ |
| **비용** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐ |
| **메모리** | ⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ |
| **오프라인** | ⭐⭐⭐⭐⭐ | ⭐ | ⭐ |
| **M2 호환** | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ |

---

## 결정 (Decision)

**E5 로컬 유지**

### 근거

1. **검증된 정확도**
   - Recall@5 88.5%로 이미 검증됨
   - OpenAI API 전환 시 6%p 하락 예상
   - 정확도가 RAG 품질에 직접적 영향

2. **M2에서 충분히 동작**
   - 현재 설정이 이미 CPU 모드
   - 메모리 1-2GB는 M2 16GB RAM에서 감당 가능
   - torch 스레드 제한(2)으로 최적화되어 있음

3. **비용 절감**
   - API 비용 없음
   - 월 1만 쿼리 기준: API는 $2-10 추가 비용

4. **오프라인 개발 가능**
   - 네트워크 없이도 개발/테스트 가능
   - 안정적인 개발 환경

5. **기존 최적화 활용**
   - CPU 전환 + 마이크로배치 최적화 이미 완료
   - VRAM 0GB 사용 (이미지 생성과 충돌 없음)

---

## 현재 최적화 설정 (chain.py)

```python
# 스레드 제한
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")
torch.set_num_threads(2)

# CPU 모드 임베딩
class E5Embeddings:
    def __init__(self, device: str = "cpu", ...):
        self.model = SentenceTransformer(model_name, device=device)
```

---

## 결과 (Consequences)

### 긍정적
- 검증된 높은 정확도 유지
- 추가 비용 없음
- 오프라인 개발 가능

### 부정적
- 메모리 1-2GB 사용
- 첫 로딩 시 모델 다운로드 필요 (~1GB)

### M2 환경 확인사항
- [ ] 첫 실행 시 모델 다운로드 확인
- [ ] 메모리 사용량 모니터링
- [ ] CPU 사용률 확인

---

## 향후 고려사항

성능 이슈 발생 시 API 전환 검토:
```python
# 쉽게 전환 가능한 구조로 유지
class EmbeddingService:
    def __init__(self, backend: str = "e5"):
        if backend == "e5":
            self.embedder = E5Embeddings()
        elif backend == "openai":
            self.embedder = OpenAIEmbeddings()
```

---

## 참고 자료

- [E5 Multilingual Model](https://huggingface.co/intfloat/multilingual-e5-large)
- [OpenAI Embeddings](https://platform.openai.com/docs/guides/embeddings)
- 프로젝트 내 벤치마크: `docs/EMBEDDING_OPTIMIZATION.md`
