# ADR-001: 이미지 생성 아키텍처 패턴

- **상태**: 승인됨
- **날짜**: 2026-03-06
- **의사결정자**: 배현석
- **관련 파트**: Image Generation

---

## 맥락 (Context)

기존 이미지 생성 모듈은 GPU 서버(Z-Image Turbo, CUDA)에서 동작하도록 설계되었습니다.
개발 환경이 MacBook Air M2(GPU 없음)로 변경되면서 API 기반으로 전환이 필요해졌습니다.

**현재 상황:**
- 기존: 노드 기반 아키텍처 (Node-based/Graph)
- 문제: API 백엔드(DALL-E, Stability AI) 교체가 필요

**요구사항:**
1. 여러 API 백엔드 지원 (DALL-E 3, Stability AI, 기존 로컬 모델)
2. 백엔드 교체가 쉬워야 함
3. 포트폴리오용 비교 분석 가능해야 함

---

## 검토한 옵션들 (Options)

### 옵션 1: 모놀리식 (Monolithic)

```python
def generate_image(prompt, backend="dalle"):
    if backend == "dalle":
        # DALL-E 로직
    elif backend == "stability":
        # Stability 로직
    # ... 모든 로직이 한 함수에
```

| 장점 | 단점 |
|------|------|
| 구현이 간단함 | 코드 중복 발생 |
| 이해하기 쉬움 | 테스트 어려움 |
| | 백엔드 추가 시 함수가 비대해짐 |

**적합도**: ⭐⭐ (너무 단순, 확장성 부족)

---

### 옵션 2: 노드 기반 유지 (현재 방식)

```python
workflow = ImageGenerationWorkflow()
workflow.add_node(PromptProcessorNode())
workflow.add_node(Text2ImageDalleNode())  # 새 노드 추가
workflow.add_node(SaveImageNode())
```

| 장점 | 단점 |
|------|------|
| 기존 코드 재사용 | 복잡함, 학습 비용 높음 |
| 유연한 워크플로우 | 이 프로젝트엔 과설계 |
| 분기/병렬 처리 가능 | 단순 백엔드 교체에 오버헤드 |

**적합도**: ⭐⭐⭐ (작동하지만 불필요하게 복잡)

---

### 옵션 3: Strategy 패턴

```python
class ImageService:
    def __init__(self, backend: ImageBackend):
        self.backend = backend

    def generate(self, prompt, **kwargs):
        return self.backend.generate(prompt, **kwargs)

# 사용
service = ImageService(backend=DalleBackend())
service = ImageService(backend=StabilityBackend())
```

| 장점 | 단점 |
|------|------|
| 백엔드 교체 매우 쉬움 | 복잡한 워크플로우엔 한계 |
| 단순하고 명확함 | |
| 테스트 용이 | |
| 비교 분석에 적합 | |

**적합도**: ⭐⭐⭐⭐⭐ (이 프로젝트에 딱 맞음)

---

### 옵션 4: 파이프라인/체인 (LangChain 스타일)

```python
pipeline = (
    PromptProcessor()
    | ImageGenerator(backend="dalle")
    | ImageSaver()
)
```

| 장점 | 단점 |
|------|------|
| LangChain과 일관성 | 분기 처리 어려움 |
| 직관적인 흐름 | 복잡한 조건 처리 한계 |

**적합도**: ⭐⭐⭐⭐ (좋지만 Strategy가 더 단순)

---

## 결정 (Decision)

**Strategy 패턴 채택**

### 근거

1. **백엔드 교체가 핵심 요구사항**
   - DALL-E, Stability AI, 로컬 모델을 쉽게 전환해야 함
   - Strategy 패턴이 이 목적에 가장 적합

2. **현재 워크플로우가 선형적**
   - 프롬프트 → 생성 → 저장의 단순한 흐름
   - 복잡한 분기/병렬 처리가 필요 없음
   - 노드 기반의 유연성이 불필요

3. **포트폴리오 비교 분석 용이**
   ```python
   # 동일 인터페이스로 비교 테스트
   dalle_result = ImageService(DalleBackend()).generate(prompt)
   stability_result = ImageService(StabilityBackend()).generate(prompt)
   ```

4. **팀원 이해도**
   - 노드 기반보다 직관적
   - 유지보수 용이

---

## 구현 방향

```python
# backends/base.py
class ImageBackend(ABC):
    @abstractmethod
    def generate(self, prompt: str, **kwargs) -> Image:
        pass

# backends/dalle.py
class DalleBackend(ImageBackend):
    def generate(self, prompt, size="1024x1024", quality="standard"):
        response = openai.images.generate(prompt=prompt, ...)
        return response

# backends/stability.py
class StabilityBackend(ImageBackend):
    def generate(self, prompt, **kwargs):
        # Stability AI API 호출
        return image

# service.py
class ImageService:
    def __init__(self, backend: str = "dalle"):
        self.backend = self._create_backend(backend)

    def generate(self, user_input: str, style: str, ...):
        prompt = self.prompt_processor.process(user_input, style)
        image = self.backend.generate(prompt)
        return self.saver.save(image)
```

---

## 결과 (Consequences)

### 긍정적
- 백엔드 추가/교체가 새 클래스 하나로 해결됨
- 비교 테스트 코드 작성이 쉬움
- 코드 복잡도 감소

### 부정적
- 기존 노드 기반 코드 일부 리팩토링 필요
- 복잡한 워크플로우(제품 합성 등)는 별도 처리 필요

### 마이그레이션 계획
1. Strategy 패턴 기반 새 구조 생성
2. 기존 노드 로직을 Backend 클래스로 이전
3. generator.py에서 새 서비스 사용
4. 기존 노드 코드는 참고용으로 유지 (삭제하지 않음)

---

## 참고 자료

- [Strategy Pattern - Refactoring Guru](https://refactoring.guru/design-patterns/strategy)
- [Python Design Patterns](https://python-patterns.guide/gang-of-four/strategy/)
