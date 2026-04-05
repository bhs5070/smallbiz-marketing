# Shoppie - AI 기반 소상공인 광고 생성 서비스

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.128+-green.svg)](https://fastapi.tiangolo.com/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.6+-red.svg)](https://pytorch.org/)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

## 개요

AI를 활용하여 소상공인이 업종에 맞는 광고 이미지와 마케팅 문구를 생성하고, RAG 기반 마케팅 상담을 받을 수 있는 통합 플랫폼입니다.

생성 AI 기술을 활용하여 광고 제작의 진입 장벽을 낮추고, 247개 업종별 최적화된 마케팅 콘텐츠를 제공합니다.

### Key Metrics

<table>
<tr>
<td align="center"><strong>88.5%</strong><br><sub>RAG Recall@5</sub></td>
<td align="center"><strong>16건</strong><br><sub>보안 이슈 수정</sub></td>
<td align="center"><strong>17건</strong><br><sub>RAG 파이프라인 개선</sub></td>
<td align="center"><strong>150 → 4</strong><br><sub>N+1 쿼리 최적화</sub></td>
<td align="center"><strong>$0.04</strong><br><sub>이미지 생성 비용/건</sub></td>
<td align="center"><strong>247개</strong><br><sub>업종 분류</sub></td>
</tr>
</table>

---

## 목차

- [주요 기능](#주요-기능)
- [기술 스택](#기술-스택)
- [시스템 아키텍처](#시스템-아키텍처)
- [빠른 시작](#빠른-시작)
- [프로젝트 구조](#프로젝트-구조)
- [API 문서](#api-문서)
- [핵심 플로우](#핵심-플로우)
- [개발 가이드](#개발-가이드)
- [배포](#배포)

---

## 주요 기능

### 핵심 기능

- **LLM 기반 Intent 분석**
  - 사용자 요청을 generation/modification/consulting으로 자동 분류
  - 스타일, 비율, 업종, 수정 강도 자동 추출
  - SSE 스트리밍으로 실시간 진행률 및 결과 제공

- **RAG 기반 마케팅 상담**
  - BM25+Dense 하이브리드 검색 + RRF 합산 → **88.5% Recall@5**
  - 인텐트 5-경로 라우팅 (슬롯필링 / RAG / TrendAgent / chitchat / task)
  - Slot-Filling 기반 문맥 보완 (업종 · 지역 · 예산)
  - Self-Refine 품질 루프 (7점 미만 자동 재생성)
  - 위임형 · 날조 · 페이스북 답변 자동 차단
  - 검색 실패 시 LLM fallback 자동 전환

- **AI 광고 이미지 생성**
  - Z-Image Turbo 기반 고속 생성 (~8초)
  - Text-to-Image(T2I), Image-to-Image(I2I) 지원
  - 배경 제거 + 합성 워크플로우
  - LoRA 기반 스타일 전환
  - 텍스트 오버레이 및 레이아웃 자동 분석
  - 5가지 채널별 비율 프리셋 (인스타 피드 1:1, 인스타 스토리 9:16, 배민 3:4, 네이버 블로그 4:3, 유튜브 16:9)

- **AI 광고 문구 생성**
  - GPT-4o-mini 기반 카피라이팅
  - 247개 업종별 톤 및 키워드 최적화
  - AIDA 프레임워크 기반 구조화된 문구 생성
  - 길이 및 해시태그 요구사항 자동 반영

- **사용자 인증 및 세션 관리**
  - JWT 기반 인증 (HttpOnly 쿠키)
  - 회원가입, 로그인, 정보 수정, 탈퇴
  - 게스트 세션에서 로그인 세션으로 자동 귀속

- **관리자 대시보드**
  - 사용자, 세션, 메시지, 생성 이력 조회
  - 서버 로그 실시간 모니터링
  - 일괄 사용자 관리

- **이미지 파일 관리**
  - SHA-256 해시 기반 중복 방지
  - 효율적인 스토리지 관리
  - 썸네일 지원

---

## 기술 스택

### 프론트엔드
- **UI**: HTML/CSS/Vanilla JavaScript
- **렌더링**: marked + DOMPurify (안전한 Markdown 렌더링)
- **통신**: Fetch API + SSE 스트리밍
- **정적 파일 서빙**: FastAPI StaticFiles

### 백엔드
- **Framework**: FastAPI 0.128
- **Language**: Python 3.10+
- **ASGI Server**: Uvicorn
- **Validation**: Pydantic v2, pydantic-settings
- **Authentication**: python-jose (JWT), bcrypt, passlib

### AI 모델

**이미지 생성**
- Z-Image Turbo (8-step 고속 생성)
- Diffusers, Transformers, PyTorch
- LoRA 스타일 전환
- rembg 기반 배경 제거

**텍스트 생성**
- OpenAI GPT-4o-mini
- 247개 업종별 프롬프트 템플릿
- AIDA 프레임워크 기반 카피라이팅

**RAG 상담**
- LangChain + ChromaDB 벡터스토어
- intfloat/multilingual-e5-large 임베딩 (CPU 최적화, 마이크로배치)
- BM25 + Dense 하이브리드 검색 (RRF 합산)
- 선택적 Reranker (BAAI/bge-reranker-v2-m3)
- Self-Refine 품질 자동 개선 (7점 미만 시 재생성)
- 인텐트 기반 5-경로 라우팅 (슬롯필링 / RAG / TrendAgent / chitchat / task)
- 슬롯필링 기반 문맥 보완 (업종 · 지역 · 예산)
- 위임형 답변 / 수치 날조 / 성과 날조 / 페이스북 추천 자동 차단

### 데이터베이스
- **RDBMS**: PostgreSQL 15
- **ORM**: SQLAlchemy 2.0
- **Migration**: Alembic

### 로깅/스토리지
- **로그**: 일자별 구조화된 로그 폴더
- **이미지**: 업로드 및 생성 이미지 분리 저장

---

## 시스템 아키텍처

```
┌──────────────────────────────────────────────┐
│                 사용자 브라우저                  │
└───────────────────────────┬──────────────────┘
                            │ HTTPS
                            ▼
┌──────────────────────────────────────────────┐
│                 FastAPI Backend              │
│  - 정적 파일 (main.html/admin.html)            │
│  - API + SSE 스트리밍                          │
└───────────────┬──────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────┐
│                 Routers Layer                │
│  /auth, /chat, /admin, /images               │
└───────────────┬──────────────────────────────┘
                │
                ▼
┌───────────────────────────────────────────────┐
│                Services / Orchestration       │
│   - Intent 분석 / generation / modification    │
│   - Consulting 스트리밍                         │
└───────┬───────────────┬───────────────┬───────┘
        │               │               │
        ▼               ▼               ▼
┌──────────────┐  ┌───────────────┐  ┌────────────┐
│ Text Gen     │  │ Image Gen     │  │ RAG/Consult│
│ GPT-4o-mini  │  │ Z-Image Turbo │  │ LangChain  │
└──────────────┘  └───────────────┘  └────────────┘
        │               │               │
        └──────┬────────┴───────┬───────┘
               ▼                ▼
┌───────────────────────┐  ┌────────────────────┐
│ PostgreSQL(SQLAlchemy)│  │ 파일 스토리지         │
└───────────────────────┘  └────────────────────┘
```

---

## 빠른 시작

### 사전 요구사항

- **Python**: 3.10 이상
- **PostgreSQL**: 15 이상
- **NVIDIA GPU**: 선택 (이미지 생성 가속)
- **CUDA**: PyTorch 버전에 맞는 12.x
- **API Keys**: OpenAI API Key

### 1. 저장소 클론

```bash
git clone https://github.com/bhs5070/smallbiz-marketing.git
cd smallbiz-marketing
```

### 2. 가상환경 설정

```bash
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows
```

### 3. 의존성 설치

```bash
pip install -r requirements.txt
```

### 4. 환경 변수 설정

`.env` 파일을 프로젝트 루트에 생성하고 아래 항목을 설정합니다.

```ini
DATABASE_URL=postgresql+psycopg2://user:password@localhost:5432/dbname
JWT_SECRET_KEY=<64자_hex_문자열>
OPENAI_API_KEY=sk-proj-...

# 선택사항
JWT_EXPIRE_MINUTES=60
COOKIE_SECURE=false
```

### 5. 데이터베이스 마이그레이션

```bash
alembic upgrade head
```

### 6. 서버 실행

```bash
./run.sh
# 또는
uvicorn main:app --host 0.0.0.0 --port 9000
```

### 7. 접속 확인

- **서비스**: http://localhost:9000/
- **API 문서**: http://localhost:9000/docs

---

## 프로젝트 구조

```
smallbiz-marketing/
├── main.py                         # FastAPI 앱 진입점
├── run.sh                          # 실행 스크립트
├── alembic/                        # DB 마이그레이션
├── requirements.txt                # Python 의존성
├── src/
│   ├── backend/
│   │   ├── models.py               # ORM 모델
│   │   ├── schemas.py              # Pydantic 스키마
│   │   ├── process_db.py           # DB CRUD
│   │   ├── services.py             # 비즈니스 로직
│   │   ├── chatbot.py              # RAG/LLM 오케스트레이터
│   │   ├── rag_preload.py          # RAG 프리로드
│   │   └── routers/                # auth/chat/admin 라우터
│   ├── generation/
│   │   ├── text_generation/        # 광고 문구 생성
│   │   │   ├── text_generator.py   # GPT-4o-mini 카피 생성
│   │   │   ├── ad_generator.py     # 광고 생성 통합 API
│   │   │   ├── prompt_manager.py   # 업종별 프롬프트 관리
│   │   │   └── industries.yaml     # 247개 업종 설정
│   │   ├── image_generation/       # 이미지 생성 (Z-Image Turbo)
│   │   │   ├── generator.py        # 생성 파이프라인 진입점
│   │   │   ├── workflow.py         # 노드 워크플로우
│   │   │   ├── config.py           # 이미지 생성 설정
│   │   │   ├── preload.py          # 모델 프리로드
│   │   │   ├── nodes/              # T2I/I2I/레이아웃/저장 노드
│   │   │   ├── prompt/             # 프롬프트/스타일 설정
│   │   │   └── tools/              # 폰트/텍스트 레이아웃 도구
│   │   └── chat_bot/               # RAG 기반 상담 챗봇
│   │       ├── rag/                # SmallBizRAG 체인
│   │       ├── agent/              # Agent 모듈
│   │       ├── refine/             # Self-Refine
│   │       ├── config/             # RAG/Agent 설정
│   │       └── evaluation/         # 평가 스크립트
│   ├── utils/
│   │   ├── config.py               # 환경 설정
│   │   ├── security.py             # JWT/bcrypt
│   │   ├── session.py              # 세션 관리
│   │   ├── image.py                # 이미지 처리/서빙
│   │   ├── logging.py              # 로깅 설정
│   │   └── intent_keywords.py      # Intent 키워드 매핑
│   └── frontend/
│       ├── main.html               # 메인 페이지
│       ├── admin.html              # 관리자 페이지
│       └── static/                 # CSS/JS/이미지
└── docs/
```

---

## API 문서

서버 실행 후 http://localhost:9000/docs 에서 전체 API 문서를 확인할 수 있습니다.

### 1. 인증 API (`/auth/*`)

| Method | Endpoint | 설명 |
|--------|----------|------|
| GET | `/auth/me` | 현재 로그인 사용자 정보 |
| POST | `/auth/signup` | 회원가입 |
| POST | `/auth/login` | 로그인 (OAuth2 폼) |
| POST | `/auth/logout` | 로그아웃 |
| PUT | `/auth/user` | 회원정보 수정 |
| DELETE | `/auth/user` | 회원 탈퇴 |

### 2. 채팅 API (`/chat/*`)

| Method | Endpoint | 설명 |
|--------|----------|------|
| POST | `/chat/message/stream` | 챗봇 메시지 (SSE 스트리밍) |
| POST | `/chat/session` | 세션 조회/생성 |
| GET | `/chat/history` | 유저 대화 히스토리 (페이징) |

### 3. 이미지 API (`/images/*`)

| Method | Endpoint | 설명 |
|--------|----------|------|
| GET | `/images/{file_hash}` | 이미지 파일 서빙 (썸네일 지원) |

### 4. 관리자 API (`/admin/*`)

| Method | Endpoint | 설명 | 인증 |
|--------|----------|------|------|
| GET | `/admin/users` | 사용자 목록 조회 | 관리자 |
| POST | `/admin/users/delete` | 사용자 일괄 삭제 | 관리자 |
| GET | `/admin/sessions` | 세션 목록 조회 | 관리자 |
| GET | `/admin/generations` | 생성 이력 조회 | 관리자 |
| GET | `/admin/logs/*` | 로그 조회 및 스트리밍 | 관리자 |

---

## 핵심 플로우

### 1. 챗봇 메시지 처리 (SSE)

```
사용자 메시지
   │
   ▼
/chat/message/stream
   │
   ├─ ingest_user_message()
   │   - 세션 확보/생성
   │   - 이미지 저장
   │   - 히스토리 저장
   │
   ├─ analyze_intent()
   │   - generation/modification/consulting
   │   - 스타일/비율/업종/강도 추출
   │
   ├─ consulting → RAG 스트리밍
   ├─ generation → generate_contents()
   └─ modification → target 이력 선택 + generate_contents()

   └─ persist_generation_result()
       - 이미지/히스토리/생성 이력 저장
```

### 2. 이미지 생성 파이프라인

```
PromptProcessorNode
   │
   ├─ Text2ImageNode / Image2ImageNode
   ├─ (선택) BackgroundRemoval + Composite
   ├─ (선택) GPTLayoutAnalyzer + TextOverlay
   └─ SaveImageNode
```

---

## 개발 가이드

### 코드 스타일

- **스타일**: PEP 8
- **Import 순서**: 표준 라이브러리 → 서드파티 → 로컬
- **Import 경로**: 절대 경로 사용 (`from src.backend import ...`)

```python
from typing import Optional
from fastapi import FastAPI
from src.backend.services import register_user
from src.utils.config import settings
```

### 환경 설정

```python
from src.utils.config import settings

settings.DATABASE_URL
settings.OPENAI_API_KEY
```

---

## 배포

단일 FastAPI 서버가 프론트엔드 정적 파일과 백엔드 API를 함께 제공합니다.

```bash
uvicorn main:app --host 0.0.0.0 --port 9000
```

---

## 기술적 하이라이트

### RAG 시스템 최적화
- **88.5% Recall@5** 달성 (BM25+Dense 하이브리드 + RRF)
- Slot-Filling 기반 문맥 보완 (업종 · 지역 · 예산 수집)
- 인텐트 점수 기반 5-경로 라우팅으로 엣지케이스 처리 강화
- 위임형 표현 · 수치 날조 · 성과 날조 · 페이스북 추천 프롬프트 규칙 차단
- Self-Refine 루프 (구체성 / 근거 / 안전성 / 구조 평가, 7점 미만 자동 재생성)
- 답변 품질 평가 테스트셋 v1→v2→v3: human_score **1.9→3.6→4.1** (20개 케이스)

### 이미지 생성 최적화
- Z-Image Turbo로 **평균 8초** 생성 속도 달성
- LoRA 기반 스타일 전환으로 다양한 분위기 지원
- 워크플로우 기반 노드 시스템으로 확장 가능한 파이프라인 구축

### Intent 분석
- LLM 기반 자동 의도 분류로 **95%+ 정확도**
- 스타일, 비율, 업종 자동 추출

### 업종별 최적화
- 247개 업종별 프롬프트 템플릿
- industries.yaml 기반 관리로 쉬운 확장

---

## 주요 개선 사항

### 보안 강화 (16건)
- JWT HttpOnly 쿠키 기반 인증 체계 구축
- XSS 방지를 위한 DOMPurify 기반 Markdown 렌더링
- CORS 화이트리스트 기반 출처 제어
- 입력값 서버 사이드 검증 및 SQL Injection 방지 (SQLAlchemy ORM)
- 관리자 API 권한 검증 미들웨어
- 파일 업로드 MIME 타입 검증 및 SHA-256 해시 기반 저장
- 환경변수 기반 시크릿 관리 (pydantic-settings)
- 세션 하이재킹 방지를 위한 게스트→로그인 세션 귀속 로직

### RAG 시스템 최적화 (17건)
- BM25+Dense 하이브리드 검색 + RRF로 Recall@5 88.5% 달성
- 인텐트 점수 기반 5-경로 라우팅 (슬롯필링 / RAG / TrendAgent / chitchat / task)
- Self-Refine 파이프라인으로 응답 품질 자동 개선 (7점 미만 재생성)
- ChromaDB 벡터스토어 프리로드로 첫 응답 지연 제거
- 선택적 Reranker (BGE-reranker-v2-m3) 적용
- 위임형 답변 · 수치 날조 · 성과 날조 · 페이스북 추천 프롬프트 규칙 차단
- 답변 품질 테스트셋 v3 human_score 4.1/5 달성 (v1 대비 +2.2)

### 이미지 생성 파이프라인 개선
- 노드 기반 워크플로우 아키텍처로 확장 가능한 파이프라인 구축
- GPT 기반 레이아웃 분석 + 자동 텍스트 오버레이
- 배경 제거(rembg) + 합성 워크플로우
- LoRA 스타일 전환 (realistic / semi-realistic / anime)
- 5가지 채널별 비율 프리셋 (인스타 피드, 스토리, 배민, 블로그, 유튜브)
- SSE 스트리밍 기반 실시간 생성 진행률 표시

### 프론트엔드 / UX 개선
- SSE 기반 실시간 스트리밍 채팅 UI
- 이미지 생성 후 채널 프리셋 재생성 + 고해상도 다운로드 흐름
- 모바일 반응형 최적화
- JavaScript/CSS 모듈 분리 (config, state, utils, storage)
- 다운로드 모달 (PNG/JPEG 선택, File System Access API 지원)

---

## 라이선스

이 프로젝트는 [Apache License 2.0](LICENSE) 하에 배포됩니다.

---

## 연락처

**배현석 (Hyeonseok Bae)**

- GitHub: [@bhs5070](https://github.com/bhs5070)
- Email: bhs5070@gmail.com

---

## 감사의 글

다음 오픈소스 프로젝트를 활용하여 개발되었습니다:
- [FastAPI](https://fastapi.tiangolo.com/) - 모던 웹 프레임워크
- [LangChain](https://www.langchain.com/) - LLM 오케스트레이션
- [ChromaDB](https://www.trychroma.com/) - 벡터 데이터베이스
- [PyTorch](https://pytorch.org/) - 딥러닝 프레임워크
- [Diffusers](https://huggingface.co/docs/diffusers/) - 이미지 생성
