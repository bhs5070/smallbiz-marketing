# 2026-04-01 Fullstack Developer 작업 일지

## 점검 수행
- 백엔드/프론트엔드 전체 코드 점검 완료
- 보안 이슈 4건, 아키텍처 이슈 4건, 프론트엔드 이슈 3건, 기능/안정성 이슈 5건 발견

---

## 1차 수정 — 보안 이슈 S1~S4 (완료)
- [x] S1: CORS `allow_origins=["*"]` → `settings.ALLOWED_ORIGINS` 환경변수 방식으로 변경
- [x] S2: `COOKIE_SECURE` 환경별 분기 — `.env`에서 제어 가능
- [x] S3: admin 하드코딩 제거 → `settings.ADMIN_LOGIN_IDS` 리스트로 변경
- [x] S4: LIKE 와일드카드 이스케이프 — `_escape_like()` 헬퍼 추가, 5곳 적용

## 2차 수정 — 1~3순위 이슈 9건 (완료)

### 1순위
- [x] R3: `ensure_chat_session_metadata_columns()` 반복 호출 제거 → `init_db()`에서 한 번만 실행
- [x] A2: `dependencies.py` `get_db()` 커넥션 누수 함수 제거
- [x] R1: `datetime.utcnow()` → `datetime.now(timezone.utc)` 2곳 교체

### 2순위
- [x] R4: N+1 쿼리 → 서브쿼리 배치 (세션 50개 기준 150개 쿼리 → 4개)
- [x] R5: `device="cuda"` → 자동 감지 (cuda→mps→cpu), `MODEL_DEVICE` 환경변수 추가
- [x] R2: SSE disconnect graceful 처리 — `CancelledError`/`GeneratorExit` 별도 핸들링

### 3순위
- [x] A1: 인증 의존성 `dependencies.py`로 통합, `services.py`/`admin.py` 중복 제거 + main.py optional_auth 버그 수정
- [x] A3: 이미지 라우트 DB 세션 → `Depends(get_db)` 패턴 통일
- [x] A4: `create_access_token` 타입 불일치 수정 (str→int)

## 3차 수정 — 프론트엔드 F2/F3/F1 (완료)

### F2: XSS onclick 인라인 보간 수정
- 4개 템플릿 함수의 모든 `onclick="...${...}"` 제거
- `data-action` + `data-conv-id` / `data-item-id` + `addEventListener` 위임 패턴으로 교체
- 대상: renderExpandedConversationCards, renderConversationList, renderExpandedGalleryCards, renderGallery

### F3: 전역 상태 중복 제거
- `main.js`에서 상수 9개 + 상태 변수 32개 선언 제거
- `init.js`에서 `State.*` → `window.*` 노출로 통합
- HTML 스펙 기반: module 스크립트가 defer 스크립트보다 먼저 실행

### F1: 모듈 이중화 구조 통일
- 중복 함수 16개 제거 (escapeHtml, debounce, fetchWithTimeout, isGuestMode 등)
- 런타임 의존성 있는 4개 함수는 main.js에 유지
- 코드 5415 → 5235줄 (약 180줄 감소)

---

## 수정 파일 전체 목록
| 파일 | 변경 항목 |
|------|-----------|
| `main.py` | S1 CORS, A1 인증통합, A3 DB세션, R5 디바이스 |
| `src/utils/config.py` | S1 ALLOWED_ORIGINS, S3 ADMIN_LOGIN_IDS, R5 MODEL_DEVICE |
| `src/utils/security.py` | R1 datetime |
| `src/backend/process_db.py` | S3 admin, S4 escape, R3 metadata, R1 datetime, R4 N+1 |
| `src/backend/services.py` | A1 인증제거, A4 타입수정 |
| `src/backend/dependencies.py` | A2 get_db 제거 |
| `src/backend/routers/auth.py` | A1 인증통합 |
| `src/backend/routers/admin.py` | A1 인증통합 |
| `src/backend/routers/chat.py` | R2 SSE graceful |
| `src/frontend/static/main.js` | F1 모듈통일, F2 XSS, F3 전역변수 |
| `src/frontend/static/js/init.js` | F3 상태노출 |
| `.env.example` | S1~S4, R5 환경변수 문서화 |
