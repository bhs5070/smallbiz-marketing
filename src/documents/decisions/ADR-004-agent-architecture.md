# ADR-004: Agent 라우팅 아키텍처

- **상태**: 승인됨
- **날짜**: 2026-03-06
- **의사결정자**: 배현석 (codex 협업)
- **관련 파트**: Chat Bot (Agent)

---

## 맥락 (Context)

기존 Agent 시스템은 의도(intent)에 따라 RAG 또는 Agent를 선택하는 구조였습니다.
더 유연한 검색 전략과 일관된 출력 형식이 필요해졌습니다.

**기존 구조:**
```
trend_web → Agent (웹+RAG)
marketing_counsel → RAG 직접 호출
doc_rag → RAG 직접 호출
```

**문제점:**
- RAG와 Agent의 출력 형식이 다름
- 검색 전략 변경이 어려움
- 웹 검색만, RAG만 사용하는 옵션 없음

---

## 검토한 옵션들 (Options)

### 옵션 1: 기존 구조 유지

```python
if intent == "trend_web":
    return self.agent.run(query)
else:
    return self.rag.query(query)
```

| 장점 | 단점 |
|------|------|
| 단순함 | 출력 형식 불일치 |
| 변경 불필요 | 검색 전략 변경 어려움 |

---

### 옵션 2: Agent 중심 아키텍처 (tool_mode)

```python
# 모든 쿼리를 Agent를 통해 처리
# tool_mode로 검색 전략 제어
agent.run(query, tool_mode="web+rag")  # 웹 + RAG
agent.run(query, tool_mode="rag_only")  # RAG만
agent.run(query, tool_mode="web_only")  # 웹만
agent.run(query, tool_mode="auto")      # LLM 자동 결정
```

| 장점 | 단점 |
|------|------|
| 일관된 출력 형식 | RAG 직접 호출보다 LLM 호출 1회 추가 |
| 유연한 검색 전략 | 약간의 latency 증가 |
| 세밀한 제어 가능 | |

---

### 옵션 3: 라우터 분리

```python
class SearchRouter:
    def route(self, query, strategy):
        if strategy == "web_only":
            return self.web_search(query)
        elif strategy == "rag_only":
            return self.rag_search(query)
        else:
            return self.hybrid_search(query)
```

| 장점 | 단점 |
|------|------|
| 명확한 책임 분리 | 새 클래스 추가 필요 |
| 테스트 용이 | 기존 코드 리팩토링 필요 |

---

## 비교 요약

| 기준 | 기존 유지 | Agent 중심 | 라우터 분리 |
|------|----------|-----------|------------|
| **유연성** | ⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ |
| **일관성** | ⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ |
| **구현 비용** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐ |
| **성능** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ |

---

## 결정 (Decision)

**Agent 중심 아키텍처 (옵션 2) 채택**

### 변경사항

#### 1. TrendAgent.run()에 tool_mode 파라미터 추가

```python
def run(
    self,
    query: str,
    user_context: Optional[UserContext] = None,
    tool_mode: str = "auto",  # 신규
) -> Dict[str, Any]:
```

#### 2. _select_tools() 메서드 추가

```python
def _select_tools(self, tool_mode: str) -> List[Dict[str, Any]]:
    if tool_mode == "rag_only":
        return [t for t in TOOLS if t["function"]["name"] == "rag_search"]
    if tool_mode == "web_only":
        return [t for t in TOOLS if t["function"]["name"] == "web_search"]
    if tool_mode == "web+rag":
        return TOOLS
    if tool_mode == "none":
        return []
    return TOOLS  # auto
```

#### 3. SmallBizConsultant에 rag_via_agent 옵션 추가

```python
def __init__(
    self,
    llm_model: str = LLM_MODEL,
    use_reranker: bool = False,
    verbose: bool = True,
    rag_via_agent: bool = True,  # 신규
):
```

---

### 근거

1. **일관된 출력 형식**
   - 모든 쿼리가 Agent를 통과하면 응답 포맷이 동일
   - 프론트엔드 처리 단순화

2. **유연한 검색 전략**
   - 상황에 따라 웹만, RAG만, 둘 다 선택 가능
   - A/B 테스트 용이

3. **강제 근거 보강**
   - LLM이 도구를 호출하지 않아도 필요시 강제 실행
   - 환각(hallucination) 방지

4. **점진적 적용 가능**
   - `rag_via_agent=False`로 기존 동작 유지 가능
   - 안전한 마이그레이션

---

## 라우팅 흐름 (변경 후)

```
┌─────────────────────────────────────────────────────────────┐
│                    SmallBizConsultant                        │
├─────────────────────────────────────────────────────────────┤
│  chitchat          → LLM 직접 응답                           │
│  trend_web         → Agent (tool_mode="web+rag")            │
│  task_action       → Agent (tool_mode="rag_only") *         │
│  marketing_counsel → Agent (tool_mode="rag_only") *         │
│  doc_rag           → Agent (tool_mode="rag_only") *         │
├─────────────────────────────────────────────────────────────┤
│  * rag_via_agent=False 시 RAG 직접 호출                      │
└─────────────────────────────────────────────────────────────┘
```

---

## tool_mode 상세

| 모드 | 허용 도구 | 사용 시점 |
|------|----------|----------|
| `auto` | 모든 도구, LLM 결정 | 기본값 |
| `web+rag` | web_search + rag_search | 트렌드 질문 |
| `rag_only` | rag_search만 | 사례/조언 질문 |
| `web_only` | web_search만 | 실시간 정보 필요 |
| `none` | 도구 없음 | LLM 지식만 사용 |

---

## 결과 (Consequences)

### 긍정적
- 검색 전략 세밀한 제어 가능
- 응답 형식 일관성
- 테스트/비교 분석 용이

### 부정적
- RAG 직접 호출 대비 LLM 호출 1회 추가
- 약간의 latency 증가 (예상: +1-2초)
- 코드 복잡도 증가 (조건 분기 추가)

### 성능 영향
| 지표 | 이전 | 이후 (예상) |
|------|------|------------|
| RAG 쿼리 latency | ~6초 | ~7-8초 |
| 비용/쿼리 | $0.0016 | $0.002 |

→ 일관성/유연성 대비 허용 가능한 트레이드오프

---

## 사용 예시

```python
# 통합 시스템 (기본: Agent 경유)
consultant = SmallBizConsultant(rag_via_agent=True)
result = consultant.consult("카페 마케팅 사례 알려줘")
# → Agent(tool_mode="rag_only") 경유

# Agent 직접 사용
agent = TrendAgent()
result = agent.run("요즘 트렌드", tool_mode="web+rag")
result = agent.run("카페 사례", tool_mode="rag_only")

# 기존 방식 유지 (필요시)
consultant = SmallBizConsultant(rag_via_agent=False)
# → RAG 직접 호출
```

---

## 참고 자료

- 변경된 코드: `agent/agent.py`
- README 업데이트: `chat_bot/README.md`
