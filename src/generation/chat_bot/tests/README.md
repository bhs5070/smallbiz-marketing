# RAG 챗봇 성능 테스트 및 평가

이 디렉토리는 RAG 챗봇의 성능 측정, 벤치마크, 최적화 결과를 포함합니다.

---

## 📁 문서 구조

### 🎯 **FINAL_PERFORMANCE_REPORT.md** ⭐ 가장 중요

**포트폴리오 핵심 문서**

**내용**:
- ✅ 최종 성능 지표 (Recall, Relevancy, Faithfulness)
- ✅ 성능 지표 정의 및 측정 방법
- ✅ 최적화 과정 (Phase 1-4)
- ✅ 기술적 의사결정 과정
- ✅ 향후 개선 과제

**핵심 수치**:
- Recall@3: 84.7%
- Answer Relevancy: 78.8%
- 비용 절감: 99.7%
- 속도 개선: 83%

---

### 📊 상세 분석 문서

#### **MODEL_COMPARISON.md**
**모델 선정 근거**
- GPT-4o vs GPT-4o-mini vs GPT-3.5-turbo 비교
- 속도, 비용, 정확도 정량 분석
- 최종 선택: GPT-4o-mini (29배 저렴, 2배 빠름)

#### **DOC_RAG_FAITHFULNESS_FINAL.md**
**핵심 발견: 데이터 품질 문제**
- 라우팅 수정 (marketing_counsel → agent)
- doc_rag 질문만 측정 (매장 정보)
- 근본 원인 분석: "시스템은 우수, 데이터가 부족"

---

## 🔧 측정 도구

### rag_benchmark.py
**종합 벤치마크**
- Recall@k, Precision@k, MRR
- Faithfulness, Answer Relevancy
- 합성 쿼리 생성 (GPT-4o)

**사용법**:
```bash
python -m src.generation.chat_bot.tests.rag_benchmark \
    --model gpt-4o-mini \
    --num-docs 100 \
    --queries-per-doc 3 \
    --generation-samples 30
```

---

### rag_evaluator.py
**Task/Intent 분류 평가**
- Task 정확도, Intent 정확도
- 키워드 커버리지
- 응답 시간, 비용 측정

**사용법**:
```bash
# 단일 모델 평가
python -m src.generation.chat_bot.tests.rag_evaluator --model gpt-4o-mini

# 여러 모델 비교
python -m src.generation.chat_bot.tests.rag_evaluator --compare
```

---

### faithfulness_doc_rag_only.py
**doc_rag Intent 전용 Faithfulness 측정**
- Intent 필터링 (매장 추천/정보 질문만)
- 정확한 Faithfulness 측정

**사용법**:
```bash
python -m src.generation.chat_bot.tests.faithfulness_doc_rag_only
```

---

## 📊 핵심 성능 지표

### 최종 성능 (2026-03-19)

| 지표 | 값 | 목표 | 상태 |
|------|-----|------|------|
| **Recall@3** | 84.7% | 80%+ | ✅ 우수 |
| **Answer Relevancy** | 78.8% | 70%+ | ✅ 양호 |
| **Faithfulness** | 54.0% | 80%+ | ⚠️ 데이터 한계 |
| **평균 응답 시간** | 3.7초 | 3초 | ⚠️ 허용 |
| **비용 (1000회)** | $0.30 | $0.50 | ✅ 우수 |

---

## 📖 성능 지표 정의

### Recall@k (재현율)
검색 결과 상위 k개 중 정답 문서 포함 비율
- 높을수록 좋음 (목표: 80%+)
- 우리 성능: 84.7% ✅

### Answer Relevancy (답변 관련성)
답변이 질문과 얼마나 관련있는가
- Judge LLM(GPT-4o)으로 평가
- 우리 성능: 78.8% ✅

### Faithfulness (충실도)
답변이 문서 내용에 얼마나 충실한가 (환각 방지)
- Judge LLM(GPT-4o)으로 평가
- 우리 성능: 54.0% ⚠️ (데이터 품질 한계)

### MRR (Mean Reciprocal Rank)
정답 문서가 평균 몇 번째에 등장하는가
- 우리 성능: 0.848 (평균 1.2위)

---

## 🚀 최적화 요약

### Phase 1: 모델 선정
- GPT-4o-mini 선택
- **효과**: 비용 96% 절감, 속도 2배 개선

### Phase 2: Intent 분류 개선
- doc_rag 키워드 추가 ("추천", "알려줘" 등)
- **효과**: Intent 정확도 0% → 100% (Recommend)

### Phase 3: 라우팅 수정
- marketing_counsel: rag → agent (문서 불필요)
- **효과**: Answer Relevancy 54% → 78.8% (+24.8%p)

### Phase 4: 프롬프트 엄격화
- 문서 기반 답변 원칙 추가
- **효과**: Faithfulness 3% → 54% (환각 방지)

---

## 🚧 향후 개선 과제

### 1. 데이터 보강 (High Priority) 🔴
- **현재**: 한 줄 요약 (~50자)
- **목표**: 리뷰, 메뉴, 가격, 분위기 등 상세 정보
- **예상 효과**: Faithfulness 54% → 75%+

### 2. 하이브리드 검색 (Medium) 🟡
- BM25 + 벡터 검색 결합
- **예상 효과**: Recall 84.7% → 90%+

### 3. Reranker 최적화 (Medium) 🟡
- Cross-Encoder 추가
- **예상 효과**: Precision 28.2% → 40%+

### 4. 응답 속도 개선 (Low) 🟢
- 프롬프트 압축, 캐싱, 스트리밍
- **목표**: 3.7초 → 2초

---

## 📝 사용 가이드

### 전체 벤치마크 실행
```bash
cd /path/to/smallbiz-marketing
export $(cat .env | grep -v '^#' | xargs)

python -m src.generation.chat_bot.tests.rag_benchmark \
    --model gpt-4o-mini \
    --num-docs 100 \
    --queries-per-doc 3 \
    --generation-samples 30
```

### 결과 확인
```bash
# JSON 파일
cat results/benchmark_result.json | jq '.result.generation_metrics'

# 최종 보고서
cat FINAL_PERFORMANCE_REPORT.md
```

---

## 🎓 참고 자료

### 관련 코드
- `src/generation/chat_bot/rag/chain.py`: RAG 파이프라인
- `src/generation/chat_bot/rag/prompts.py`: 프롬프트, Intent 분류

### 외부 문서
- [RAG 평가 방법론](https://arxiv.org/abs/2309.15217)
- [Faithfulness in RAG Systems](https://arxiv.org/abs/2311.09210)

---

## 🐛 트러블슈팅

### OpenAI API 키 오류
```bash
export OPENAI_API_KEY="your-api-key"
```

### 벡터스토어 로드 실패
```bash
python -m src.generation.chat_bot.data.04_build_vectorstore
```

---

## 📞 문의

**작성자**: 배현석
**작성일**: 2026-03-19
**버전**: 1.0

---

**Quick Start**: FINAL_PERFORMANCE_REPORT.md부터 읽으세요! ⭐
