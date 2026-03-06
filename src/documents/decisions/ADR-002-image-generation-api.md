# ADR-002: 이미지 생성 API 선택

- **상태**: 승인됨
- **날짜**: 2026-03-06
- **의사결정자**: 배현석
- **관련 파트**: Image Generation

---

## 맥락 (Context)

개발 환경이 MacBook Air M2로 변경되면서 로컬 GPU 모델(Z-Image Turbo) 대신 API 기반 이미지 생성이 필요해졌습니다.

**기존 환경:**
- GPU 서버 (CUDA)
- Z-Image Turbo 모델 (20GB, 로컬)
- 생성 시간: 1-2초

**새 환경:**
- MacBook Air M2 (GPU 없음)
- API 기반 생성 필요

---

## 검토한 옵션들 (Options)

### 옵션 1: DALL-E 3 (OpenAI)

```python
from openai import OpenAI
client = OpenAI()

response = client.images.generate(
    model="dall-e-3",
    prompt="카페 신메뉴 홍보 이미지",
    size="1024x1024",
    quality="standard",  # or "hd"
)
```

| 항목 | 내용 |
|------|------|
| **가격** | $0.04/이미지 (1024x1024, standard) |
| **품질** | 높음, 프롬프트 이해력 우수 |
| **해상도** | 1024x1024, 1024x1792, 1792x1024 |
| **속도** | 10-20초 |
| **장점** | OpenAI 통합, 설정 간단, 한글 프롬프트 지원 |
| **단점** | 커스터마이징 제한, 비용 높음 |

---

### 옵션 2: Stability AI (Stable Diffusion)

```python
import requests

response = requests.post(
    "https://api.stability.ai/v1/generation/stable-diffusion-xl-1024-v1-0/text-to-image",
    headers={"Authorization": f"Bearer {api_key}"},
    json={
        "text_prompts": [{"text": prompt}],
        "cfg_scale": 7,
        "steps": 30,
    }
)
```

| 항목 | 내용 |
|------|------|
| **가격** | $0.002-0.006/이미지 (모델에 따라) |
| **품질** | 높음, 다양한 스타일 |
| **해상도** | 다양 (512~1024+) |
| **속도** | 5-15초 |
| **장점** | 저렴, 세밀한 파라미터 제어, 다양한 모델 |
| **단점** | 영어 프롬프트 필요, 설정 복잡 |

---

### 옵션 3: Replicate

```python
import replicate

output = replicate.run(
    "stability-ai/sdxl:latest",
    input={"prompt": prompt}
)
```

| 항목 | 내용 |
|------|------|
| **가격** | 모델별 상이 ($0.002-0.05) |
| **품질** | 모델에 따라 다양 |
| **장점** | 다양한 모델 선택 (Flux, SDXL 등) |
| **단점** | 모델별 API 학습 필요 |

---

### 옵션 4: 단일 API만 사용

하나의 API만 선택하여 사용

| 장점 | 단점 |
|------|------|
| 구현 단순 | 비교 분석 불가 |
| 유지보수 쉬움 | 포트폴리오 가치 낮음 |

---

## 비교 요약

| 기준 | DALL-E 3 | Stability AI | Replicate |
|------|----------|--------------|-----------|
| **품질** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐ |
| **가격** | ⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ |
| **설정 편의성** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐ |
| **커스터마이징** | ⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ |
| **한글 지원** | ⭐⭐⭐⭐⭐ | ⭐⭐ | ⭐⭐⭐ |

---

## 결정 (Decision)

**DALL-E 3 + Stability AI 둘 다 사용**

### 근거

1. **포트폴리오 가치**
   - 두 API 비교 분석을 보여줄 수 있음
   - "A/B 테스트로 최적 API 선정" 스토리 가능
   - 기술적 깊이 증명

2. **상호 보완적**
   - DALL-E 3: 빠른 프로토타이핑, 한글 지원
   - Stability AI: 비용 효율, 세밀한 제어

3. **Strategy 패턴과 시너지**
   - ADR-001에서 결정한 아키텍처와 자연스럽게 연결
   - 백엔드 교체가 쉬우므로 둘 다 지원 가능

4. **비용 최적화 가능**
   ```python
   # 개발/테스트: DALL-E (편의성)
   # 프로덕션: Stability AI (비용)
   backend = "dalle" if DEBUG else "stability"
   ```

---

## 구현 방향

```python
# backends/dalle.py
class DalleBackend(ImageBackend):
    def __init__(self):
        self.client = OpenAI()

    def generate(self, prompt: str, size: str = "1024x1024", quality: str = "standard"):
        response = self.client.images.generate(
            model="dall-e-3",
            prompt=prompt,
            size=size,
            quality=quality,
        )
        return self._download_image(response.data[0].url)

# backends/stability.py
class StabilityBackend(ImageBackend):
    def __init__(self):
        self.api_key = os.getenv("STABILITY_API_KEY")

    def generate(self, prompt: str, steps: int = 30, cfg_scale: float = 7.0):
        # Stability AI API 호출
        ...
```

---

## 비용 예측

| 사용량 | DALL-E 3 | Stability AI |
|--------|----------|--------------|
| 100장/월 | $4 | $0.20-0.60 |
| 1,000장/월 | $40 | $2-6 |
| 10,000장/월 | $400 | $20-60 |

**권장 전략:**
- 개발 중: DALL-E 3 (편의성 우선)
- 대량 생성: Stability AI (비용 절감)

---

## 결과 (Consequences)

### 긍정적
- 포트폴리오에 비교 분석 포함 가능
- 상황에 따른 API 선택 유연성
- 두 API의 장단점 모두 활용

### 부정적
- 두 API 모두 학습/유지보수 필요
- API 키 2개 관리

### 필요 환경변수
```bash
OPENAI_API_KEY=sk-...      # DALL-E 3
STABILITY_API_KEY=sk-...   # Stability AI
```

---

## 참고 자료

- [OpenAI Image Generation](https://platform.openai.com/docs/guides/images)
- [Stability AI API](https://platform.stability.ai/docs/api-reference)
