# 2026-04-01 RAG Pipeline Engineer 작업 일지

## RAG 파이프라인 점검 완료
- 점검 범위: chain.py, prompts.py, self_refine.py, agent.py, 04_build_vectorstore.py
- HIGH 버그 4건, MEDIUM 이슈 3건, 성능/품질 개선 4건 발견

## 즉시 수정 (HIGH) — 4건 완료

| # | 파일 | 변경 내용 |
|---|---|---|
| 1 | `chain.py` | 스레드 안전성 — Future 기본값 제거, 명시적 생성 + `queue.Queue` 교체 |
| 2 | `chain.py` | 임베딩 락 병목 — `_queue_lock` 블록 제거, `queue.get_nowait()` 루프로 교체 |
| 3 | `self_refine.py` | JSON 파싱 — greedy 정규식 → `json.JSONDecoder().raw_decode()` 교체 |
| 4 | `04_build_vectorstore.py` | 벡터스토어 — `shutil.rmtree` → 임시 디렉토리 빌드 후 원자적 `os.rename()` 교체 |

## 단기 수정 — 5건 완료

| # | 파일 | 변경 내용 |
|---|---|---|
| 5 | `chain.py` | 임베딩 LRU 캐시 추가 (maxsize=256), 동일 쿼리 재인코딩 방지 |
| 6 | `chain.py` | 하이브리드 검색 (BM25 + Dense) — RRF 합산, rank_bm25 미설치 시 graceful fallback |
| 7 | `chain.py` | 리랭커 점수 None → 실제 점수(float) 보존 |
| 8 | `chain.py` | 재시도 타임아웃 — 2차 시도 20초 → 5초, 총 최악 40초 → 25초 |
| 9 | `prompts.py` | 복수 위치 추출 — break 제거, "강남역 서초" → ["강남", "서초"] |

## 수정 파일 목록
| 파일 | 변경 항목 |
|---|---|
| `rag/chain.py` | 1, 2, 5, 6, 7, 8번 |
| `refine/self_refine.py` | 3번 |
| `data/04_build_vectorstore.py` | 4번 |
| `rag/prompts.py` | 9번 |

## 중기 수정 — 2건 완료

### 인텐트 라우팅 개선 — `prompts.py`
- 기존: if-elif 순서대로 첫 매칭 (키워드 우선순위 방식)
- 변경: `INTENT_WEIGHTS` + `_score_intents()` → 모든 인텐트 동시 채점, 최고 점수 선택
- 예: "카페 추천 트렌드" → doc_rag 1.0 vs trend_web 1.5 → trend_web 정상 분류
- `query_len > 30` 임의 임계값 제거

### Self-refine 최적화 — `self_refine.py`
- 루프 종료 후 불필요한 critique 1회 제거 (API 호출 33% 절감)
- 수렴 감지 추가 — refine 후 응답 동일하면 조기 종료
- `"iterations"` 반환값을 실제 실행 횟수로 변경

## 전체 수정 파일 목록
| 파일 | 변경 항목 |
|---|---|
| `rag/chain.py` | 1, 2, 5, 6, 7, 8번 |
| `refine/self_refine.py` | 3번, self-refine 최적화 |
| `data/04_build_vectorstore.py` | 4번 |
| `rag/prompts.py` | 9번, 인텐트 라우팅 개선 |

## RAG 작업 전체 완료 — 즉시 4건 + 단기 5건 + 중기 2건 = 총 11건
