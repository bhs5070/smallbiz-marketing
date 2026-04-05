# 이미지 품질 평가 테스트셋 v2

## 테스트 환경
- **날짜**: 2026-04-03
- **파이프라인**: v9 (Kontext Pro → Fill Pro + 실내 text gate 비활성화 + erode + post-composite)
- **제품 이미지**: 9종 (다양한 업종별 제품)
- **실행 방법**: `scripts/run_testset.py` 스크립트로 파이프라인 직접 실행

## 테스트 결과

| # | 입력 이미지 | 프롬프트 | 경로 | auto_score | human_score | 출력 파일 | 비용 | 시간 | 비고 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `01_americano.jpeg` (아메리카노, 투명 유리잔) | cafe interior, wooden table, natural daylight | Kontext 실패 → **Fill Pro** 2차 채택 | 0.601 | | `ad_아이스 아메리카노_20260403_173206.png` | $0.124 | 112s | Kontext product_preservation=0.0. Fill Pro 3후보 중 2차 채택. text=0.2 |
| 2 | `02_croissant.png` (크로와상) | bakery display shelf, warm lighting, rustic counter | Kontext 실패 → **Fill Pro** 1차 채택 | **0.898** | | `ad_크로와상_20260403_173311.png` | $0.044 | 65s | Fill Pro 1차에서 고품질 채택! text=1.0, support=0.8, focus=0.9 |
| 3 | `03_strawberry_cake.png` (딸기 케이크) | elegant patisserie, white marble, soft natural light | Kontext 실패 → **Fill Pro** 1차 채택 | **0.974** | | `ad_딸기 케이크_20260403_173414.png` | $0.044 | 63s | **역대 최고 점수!** text=1.0, support=1.0, grounding=0.8, edge=0.8 |
| 4 | `04_bibimbap.png` (비빔밥) | Korean restaurant, dark wooden table, warm lighting | Kontext 실패 → **Fill Pro** 3차 채택 | 0.828 | | `ad_비빔밥_20260403_173616.png` | $0.164 | 123s | 1차 text=0.0 탈락, 3차에서 text=0.9로 채택 |
| 5 | `05_burger.png` (버거) | fast food counter, clean bright surface, modern interior | Kontext 실패 → **Fill Pro** 1차 채택 | **0.873** | | `ad_버거_20260403_173752.png` | $0.084 | 96s | 1차 채택. text=1.0, support=0.8, focus=0.9 |
| 6 | `06_coffee_beans.png` (원두 패키지) | specialty coffee shop, burlap sack, warm ambient | Kontext 실패 → **Fill Pro** 2차 채택 | 0.731 | | `ad_원두 패키지_20260403_173933.png` | $0.124 | 101s | 1차 text=0.0 탈락, 2차 text=1.0 채택 |
| 7 | `07_pasta.png` (파스타) | Italian restaurant, white tablecloth, candlelight | Kontext 실패 → **Fill Pro** 3차 채택 | 0.738 | | `ad_파스타_20260403_174122.png` | $0.124 | 109s | edge repair로 0.644→0.738 향상 |
| 8 | `08_tumbler.png` (텀블러) | **Kontext Pro** 1차 채택! | **Kontext Pro** 1차 채택 | **0.884** | | `ad_텀블러_20260403_174143.png` | $0.044 | 21s | **Kontext Pro 유일한 성공!** product_preservation=0.8, text=1.0, grounding=0.9. 불투명 제품이라 성공 |
| 9 | `09_macaron.png` (마카롱 세트) | French patisserie, pastel background, soft lighting | Kontext 실패 → **Fill Pro** 3차 채택 | 0.689 | | `ad_마카롱 세트_20260403_174336.png` | $0.124 | 113s | text repair로 점수 개선 |

## 패턴 분석

### 경로별 분포
| 경로 | 건수 | 비율 |
|---|---|---|
| **Kontext Pro 채택** | 1 (텀블러) | 11% |
| **Fill Pro 채택** | 8 | 89% |
| **t2i+paste fallback** | 0 | 0% |

### Kontext Pro 성공/실패 패턴
| 제품 | product_preservation | 성공 여부 | 분석 |
|---|---|---|---|
| 텀블러 (불투명, 단색) | **0.8** | ✅ 성공 | 불투명 + 명확한 윤곽 → 제품 보존 우수 |
| 아메리카노 (투명 유리잔) | 0.0 | ❌ | 투명 → 배경과 경계 불분명 |
| 크로와상, 케이크 등 | 0.0 | ❌ | 복잡한 형태/텍스처 → 제품 재생성 |

**결론**: Kontext Pro는 **불투명 + 단순 형태** 제품에서만 성공. 대부분의 음식/음료에서는 실패.

### Fill Pro auto_score 분포
| 점수 구간 | 건수 | 제품 |
|---|---|---|
| 0.90+ | 2 | 크로와상(0.898), 딸기 케이크(0.974) |
| 0.80-0.89 | 2 | 비빔밥(0.828), 버거(0.873) |
| 0.70-0.79 | 2 | 원두 패키지(0.731), 파스타(0.738) |
| 0.60-0.69 | 2 | 아메리카노(0.601), 마카롱(0.689) |

### text_cleanliness 패턴
- **1차 후보에서 text=1.0**: 크로와상, 딸기 케이크, 버거 → 즉시 고점 채택
- **1차 text=0.0 → 후속 후보에서 개선**: 비빔밥, 원두 → GPT 점수 불안정성 확인
- **text gate 비활성화 효과**: 9건 모두 Fill Pro에서 채택 성공 (이전: 50%+ fallback)

### 비용 패턴
| 채택 시점 | 평균 비용 | 건수 |
|---|---|---|
| Kontext 1차 | $0.044 | 1 |
| Fill Pro 1차 | $0.044 | 3 |
| Fill Pro 2-3차 | $0.124-0.164 | 5 |

## 핵심 발견

1. **t2i+paste fallback 0건** — text gate 비활성화 후 Fill Pro가 항상 채택 가능
2. **불투명 제품 > 투명 제품** — 딸기 케이크(0.974) vs 아메리카노(0.601)
3. **Kontext Pro는 텀블러에서만 성공** — 불투명 단색 제품 전용으로 제한 필요
4. **auto_score 신뢰도 미확인** — human_score 대비 어떤지 팀장 평가 필요
