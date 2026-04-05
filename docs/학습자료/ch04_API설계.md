# Ch.04 RESTful API 설계와 SSE

## 1. 핵심 개념

### RESTful API 설계 원칙
- **리소스 기반 URL**: `/chat/sessions/{session_id}` (명사 사용)
- **HTTP 메서드로 행위 표현**: GET(조회), POST(생성), PUT(수정), DELETE(삭제), PATCH(부분 수정)
- **상태 코드**: 200(성공), 201(생성), 204(본문 없음), 401(인증 실패), 403(권한 없음), 404(없음)

### SSE (Server-Sent Events)
- 서버 → 클라이언트 단방향 실시간 데이터 스트리밍
- HTTP 기반이라 WebSocket보다 구현이 단순
- `text/event-stream` Content-Type, `data: {...}\n\n` 형식
- 자동 재연결 기능 내장

### SSE vs WebSocket
| 비교 항목 | SSE | WebSocket |
|-----------|-----|-----------|
| 방향 | 단방향 (서버→클라이언트) | 양방향 |
| 프로토콜 | HTTP | WS/WSS |
| 재연결 | 자동 | 수동 구현 필요 |
| 적합한 용도 | 스트리밍 응답, 알림 | 실시간 채팅, 게임 |

---

## 2. Shoppie 프로젝트 적용 사례

### 2-1. SSE 스트리밍 — 챗봇 응답

```python
# src/backend/routers/chat.py:49-109
@router.post("/message/stream")
async def chat_message_stream(
    message: str = Form(...),
    session_id: Optional[str] = Form(None),
    mode: Optional[str] = Form(None),
    image: Optional[UploadFile] = File(None),
    ...
    current_user=Depends(optional_auth),
):
    async def event_stream():
        try:
            async for payload in services.handle_chat_message_stream(...):
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        except (asyncio.CancelledError, GeneratorExit):
            logger.info("클라이언트 연결 종료 (disconnect)")
            return
        except Exception as exc:
            logger.error(f"chat_message_stream failed: {exc}", exc_info=True)
            error_payload = {"type": "error", "message": "요청 처리 중 오류가 발생했습니다."}
            yield f"data: {json.dumps(error_payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
```

**설계 포인트:**
- `async for`로 서비스 레이어의 비동기 제너레이터를 소비
- `CancelledError` + `GeneratorExit` 양쪽 모두 캐치하여 graceful disconnect
- `X-Accel-Buffering: no`로 Nginx 프록시의 버퍼링을 비활성화 (실시간 전달 보장)
- 에러 발생 시에도 SSE 프로토콜 형식으로 에러 payload 전송 → 프론트엔드에서 에러 처리 가능

### 2-2. Graceful Disconnect 처리

```python
# 클라이언트가 연결을 끊었을 때
except (asyncio.CancelledError, GeneratorExit):
    logger.info("클라이언트 연결 종료 (disconnect)")
    return  # 정상 종료, 에러 로그 남기지 않음
```

**왜 두 가지 예외를 모두 잡나?**
- `asyncio.CancelledError`: ASGI 서버가 연결 종료 시 비동기 태스크를 취소할 때
- `GeneratorExit`: Python 제너레이터의 `close()` 호출 시 (SSE 스트림 종료)
- 이 두 예외를 구분하지 않으면 정상적인 연결 종료가 에러 로그에 남아 노이즈 발생

### 2-3. 관리자 로그 실시간 스트리밍

```python
# src/backend/routers/admin.py:437-480
@router.get("/logs/stream/current")
async def stream_current_log(query=None, level=None, mask=True, ...):
    await _acquire_log_stream_slot()  # 동시 스트림 수 제한 (Semaphore)

    async def event_stream():
        try:
            with current_log.open("r") as file_obj:
                file_obj.seek(0, os.SEEK_END)  # 파일 끝으로 이동 (tail -f)
                while True:
                    if elapsed > LOG_STREAM_TIMEOUT_SECONDS:
                        break  # 타임아웃으로 리소스 누수 방지
                    line = file_obj.readline()
                    if not line:
                        await asyncio.sleep(LOG_STREAM_POLL_INTERVAL)
                        continue
                    yield f"data: {json.dumps(payload)}\n\n"
        finally:
            LOG_STREAM_SEMAPHORE.release()  # 항상 슬롯 반환
```

**설계 포인트:**
- `Semaphore`로 동시 로그 스트림 수를 제한 → 서버 리소스 보호
- `file.seek(0, os.SEEK_END)`: 기존 내용은 건너뛰고 새로 추가되는 로그만 전송 (tail -f)
- `finally`에서 Semaphore 해제 → 클라이언트가 비정상 종료해도 슬롯 반환
- 타임아웃 설정으로 무한 스트림 방지

### 2-4. RESTful URL 설계

```
# 채팅 관련
POST   /chat/message/stream                    → SSE 스트리밍 응답
POST   /chat/session                           → 세션 생성/조회
GET    /chat/sessions                          → 세션 목록
POST   /chat/sessions/{session_id}/favorite    → 즐겨찾기 토글
DELETE /chat/sessions/{session_id}             → 세션 삭제
PATCH  /chat/sessions/{session_id}/title       → 제목 수정
GET    /chat/history                           → 대화 이력

# 인증 관련
POST   /auth/signup    → 회원가입
POST   /auth/login     → 로그인
POST   /auth/logout    → 로그아웃
GET    /auth/me        → 내 정보
PUT    /auth/user      → 회원정보 수정
DELETE /auth/user      → 회원탈퇴

# 관리자
GET    /admin/users                → 사용자 목록
POST   /admin/users/delete         → 사용자 삭제 (복수)
GET    /admin/sessions             → 세션 목록
GET    /admin/sessions/{id}        → 세션 상세
GET    /admin/generations          → 생성 이력
GET    /admin/logs/*               → 로그 조회/스트리밍
```

---

## 3. 면접 예상 질문

### Q1. "SSE를 선택한 이유는? WebSocket은 왜 안 썼나요?"

> Shoppie의 챗봇 응답은 서버에서 클라이언트로의 단방향 스트리밍입니다. 사용자 메시지는 일반 HTTP POST로 전송하고, AI 응답만 스트리밍하면 되므로 양방향 통신이 필요하지 않았습니다. SSE는 HTTP 기반이라 기존 인프라(로드밸런서, 프록시)와 호환성이 좋고, 자동 재연결 기능이 내장되어 있어 구현이 단순합니다. ChatGPT도 동일한 이유로 SSE를 사용합니다.

### Q2. "SSE에서 클라이언트가 갑자기 연결을 끊으면 어떻게 되나요?"

> FastAPI/Starlette에서는 클라이언트 연결 종료 시 `asyncio.CancelledError` 또는 `GeneratorExit` 예외가 발생합니다. 이 두 예외를 모두 캐치하여 정상적으로 제너레이터를 종료합니다. 로그 스트리밍의 경우 `Semaphore`를 사용하여 동시 연결 수를 제한하고, `finally` 블록에서 항상 슬롯을 반환하여 리소스 누수를 방지합니다.

### Q3. "API 설계에서 고민했던 점은?"

> 세 가지를 중점적으로 고민했습니다. 첫째, 인증 수준의 분리입니다. 채팅은 게스트도 가능(`optional_auth`), 세션 관리는 로그인 필수(`require_auth`), 관리 기능은 관리자 전용(`require_admin`)으로 나눴습니다. 둘째, 응답 형식의 일관성입니다. 스키마를 `response_model`로 명시하여 API 문서를 자동 생성하고, 타입 안전성을 확보했습니다. 셋째, 에러 처리의 통일성입니다. SSE에서도 에러를 JSON payload로 전송하여 프론트엔드가 동일한 방식으로 처리할 수 있게 했습니다.

---

## 4. 심화 학습 포인트

- **SSE 재연결과 `Last-Event-ID`**: 클라이언트 재연결 시 마지막으로 받은 이벤트부터 이어서 전송하는 패턴
- **Backpressure**: 서버가 데이터를 너무 빨리 보내면 클라이언트가 처리하지 못하는 문제와 대응
- **API 버전 관리**: URL 기반(`/v1/`) vs 헤더 기반(`Accept: application/vnd.api+json; version=2`)
- **HATEOAS**: REST의 성숙도 모델 Level 3 — 응답에 다음 가능한 행동 링크를 포함
- **OpenAPI/Swagger**: FastAPI의 자동 문서 생성 활용 방법과 `response_model`의 역할
