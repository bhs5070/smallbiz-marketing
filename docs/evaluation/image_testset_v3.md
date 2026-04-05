# 이미지 품질 평가 테스트셋 v3 — Flux 2 Pro Edit 비교

## 테스트 환경
- **날짜**: 2026-04-05
- **파이프라인**: Flux 2 Pro (1차) → Fill Pro (2차 fallback) → t2i+paste (3차)
- **제품 이미지**: 9종 (v2와 동일)
- **Flux 2 Pro 비용**: $0.05/call (flux-2-pro-preview)

## 비교 결과

| # | 제품 | v2 Fill Pro auto_score | v2 Fill Pro human_score | v3 최종 경로 | v3 auto_score | v3 human_score | v3 보고 비용 | v3 출력 파일 | 비고 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 아메리카노 | 0.601 | | Flux2 실패 → **Fill Pro** 1차 | 0.801 | | $0.124 | `ad_americano_20260405_002446.png` | Flux2 product_preservation=0.0. Fill Pro에서 개선 (0.601→0.801) |
| 2 | 크로와상 | 0.898 | | **Flux 2 Pro** 1차 채택! | **0.752** | | $0.104 | `ad_croissant_20260405_002521.png` | Flux 2 Pro 성공! preservation=0.8. 하지만 auto_score는 v2보다 낮음 |
| 3 | 딸기 케이크 | 0.974 | | Flux2 실패 → **Fill Pro** 3차 | 0.893 | | $0.124 | `ad_strawberry_cake_20260405_002713.png` | Flux2 실패 → Fill Pro에서 0.893 채택 |
| 4 | 비빔밥 | 0.828 | | Flux2 실패 → **Fill Pro** 2차 | 0.813 | | $0.124 | `ad_bibimbap_20260405_002847.png` | 동등 수준 |
| 5 | 버거 | 0.873 | | Flux2 실패 → Fill 실패 → **t2i+paste** | N/A | | $0.029 | `ad_burger_20260405_003050.png` | Fill Pro도 전량 거부 (background_change=0.0) → fallback |
| 6 | 원두 패키지 | 0.731 | | Flux2 실패 → **Fill Pro** 2차 | **0.912** | | $0.084 | `ad_coffee_beans_20260405_003210.png` | Fill Pro에서 크게 개선 (0.731→0.912) |
| 7 | 파스타 | 0.738 | | Flux2 실패 → Fill 실패 → **t2i+paste** | N/A | | $0.029 | `ad_pasta_20260405_003410.png` | Fill Pro 3후보 모두 text=0.0 → fallback |
| 8 | 텀블러 | 0.884 (Kontext) | | Flux2 실패 → **Fill Pro** 2차 | 0.859 | | $0.124 | `ad_tumbler_20260405_003532.png` | v2에서 Kontext 성공(0.884)했으나 v3 Flux2는 실패 |
| 9 | 마카롱 | 0.689 | | Flux2 실패 → **Fill Pro** 2차 | 0.655 | | $0.124 | `ad_macaron_set_20260405_003700.png` | 동등 수준 |

## Flux 2 Pro 성능 분석

### 성공률
| 경로 | 건수 | 비율 |
|---|---|---|
| **Flux 2 Pro 채택** | 1 (크로와상) | **11%** |
| Fill Pro fallback 채택 | 6 | 67% |
| t2i+paste fallback | 2 (버거, 파스타) | 22% |

### Flux 2 Pro product_preservation
| 제품 | preservation | 결과 |
|---|---|---|
| 크로와상 | **0.8** | ✅ 성공 |
| 나머지 8종 | 0.0 | ❌ 실패 |

**Flux 2 Pro도 Kontext Pro와 동일한 패턴**: 대부분의 제품에서 product_preservation=0.0. 프롬프트 기반 편집은 제품 보존에 근본적 한계.

### v2 vs v3 비용 비교 (실제 비용, Flux2 실패 포함)

| # | 제품 | v2 실제 비용 | v3 실제 비용 | 차이 |
|---|---|---|---|---|
| 1 | 아메리카노 | $0.204 | $0.224 | +$0.02 |
| 2 | 크로와상 | $0.124 | **$0.104** | -$0.02 |
| 3 | 딸기 케이크 | $0.124 | $0.224 | +$0.10 |
| 4 | 비빔밥 | $0.244 | $0.224 | -$0.02 |
| 5 | 버거 | $0.164 | $0.229 | +$0.07 |
| 6 | 원두 | $0.204 | $0.184 | -$0.02 |
| 7 | 파스타 | $0.204 | $0.229 | +$0.03 |
| 8 | 텀블러 | $0.044 | $0.224 | +$0.18 |
| 9 | 마카롱 | $0.204 | $0.224 | +$0.02 |
| **평균** | **$0.168** | **$0.207** | **+$0.039** |

## 핵심 결론

1. **Flux 2 Pro는 Kontext Pro와 동일한 한계** — 프롬프트 기반 편집은 제품 보존에 실패 (1/9 성공)
2. **비용 증가** — Flux 2 Pro 실패 비용($0.10/장)이 추가되어 v2 대비 평균 $0.039 증가
3. **t2i+paste fallback 재발** — 버거, 파스타에서 Fill Pro도 실패 → fallback (v2에서는 0건)
4. **Fill Pro가 여전히 핵심** — 7/9 이미지가 Fill Pro에서 최종 채택
5. **Flux 2 Pro 도입 효과 없음** — Kontext Pro 대비 개선 없이 비용만 증가

## 추천

Flux 2 Pro 1차 경로를 **제거**하고, Fill Pro를 1차 경로로 복원하는 것을 추천.
현재 프롬프트 기반 편집(Kontext/Flux 2)은 제품 보존 한계로 인해 실용적이지 않음.

**최적 파이프라인**: `rembg → Fill Pro (마스크 인페인팅) → t2i+paste (fallback)`
- Kontext/Flux 2 단계 제거 → 낭비 비용 $0.08~0.10/장 절감
- Fill Pro 직행으로 평균 비용 $0.124~0.168에서 $0.084~0.124로 절감
