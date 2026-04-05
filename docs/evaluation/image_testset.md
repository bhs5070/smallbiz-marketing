# 이미지 품질 평가 테스트셋

## 테스트 환경
- **날짜**: 2026-04-02
- **파이프라인**: Kontext Pro → Fill Pro → t2i+paste (cascade fallback)
- **제품 이미지**: CAFE ADAGIO 아이스 아메리카노 (투명 유리잔) 1종
- **프롬프트**: 카페 배경 요청 (동일 제품, 동일 프롬프트로 파이프라인 변경에 따른 품질 추적)

## 테스트 결과

| # | 출력 파일 | 파이프라인 버전 | 경로 | auto_score | human_score | 주요 메트릭 | 비용 | 시간 | 비고 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `ad_상품_20260402_005600.png` | v1 (Fill Pro, guidance=17, blur=4) | Fill Pro 1차 채택 | 0.833 | 1 | support=0.8, grounding=0.7, text=0.0, focus=0.9 | $0.04 | 25s | 배경 흐림+텍스트 환각. 음료 겹침/변형 |
| 2 | `ad_상품_20260402_005903.png` | v1 | Fill Pro 2차 채택 | 0.833 | 1 | support=0.8, grounding=0.7, text=0.0, focus=0.9 | $0.12 | 233s | 동일 문제 |
| 3 | `ad_상품_20260402_010329.png` | v1 | Fill Pro 1차 채택 | 0.833 | 1 | support=0.8, grounding=0.7, text=0.0, focus=0.9 | $0.04 | 24s | 동일 문제 |
| 4 | `ad_상품_20260402_012437.png` | v2 (guidance=22, blur=1, 중립캔버스) | Fill Pro 조건부 채택 | 0.488 | 1 | support=0.4, grounding=0.3, text=0.0, focus=0.7 | $0.16 | 93s | 텍스트 환각 심화, grounding 하락 |
| 5 | `ad_상품_20260402_014532.png` | v2 | Fill Pro + edge repair 채택 | 0.963 | 1 | support=1.0, grounding=0.8, text=0.0, focus=0.9 | $0.16 | 91s | edge repair로 점수 상승했으나 실제 품질 미달 |
| 6 | `ad_상품_20260402_015810.png` | v3 (text gate 추가, guidance=16) | t2i+paste fallback | N/A | 1 | Fill Pro 전량 거부 → fallback | $0.03 | 95s | 음료 겹침, 기하학적 도형 |
| 7 | `ad_상품_20260402_183653.png` | v4 (GPT 신뢰 로직, no-bokeh) | t2i+paste fallback | N/A | 1 | Fill Pro 전량 거부 → fallback | $0.03 | 107s | 음료 겹침, 기하학적 도형 |
| 8 | `ad_상품_20260402_190201.png` | v5 (Kontext Pro 추가) | Kontext 실패 → Fill 실패 → t2i+paste | N/A | 1 | Kontext product_preservation=0.0 | $0.03 | 131s | 음료 겹침, 합성 티 |
| 9 | `ad_상품_20260402_192606.png` | v6 (Kontext 게이트 제거) | Kontext 실패 → Fill 실패 → t2i+paste | N/A | 1 | Kontext product_preservation=0.0 | $0.03 | 141s | 음료 겹침, 합성 티 |
| 10 | `ad_상품_20260402_195001.png` | v7 (실내 배경 감지 + GPT 프롬프트 완화) | Kontext 실패 → **Fill Pro 1차 채택** | **0.836** | 1 | support=0.8, grounding=0.7, **text=0.9**, edge=0.7 | $0.04 | 77s | White halo 심각. SNS 게시 불가 |
| 11 | `ad_상품_20260402_205454.png` | v8 (erode+post-composite, text gate 완화 0.25) | Kontext 실패 → Fill 실패 → t2i+paste | N/A | 1 | GPT text 불안정 (0.9→0.0) | $0.03 | 144s | 음료 겹침 재발 |

## Human 평가 결과

**전체 11장 human_score = 1 (SNS/광고 게시 불가)**

auto_score와 human_score의 괴리가 심각:
- auto_score 0.833~0.963인 이미지도 human_score 1 → GPT 자동 평가가 실제 품질을 반영하지 못함
- 이 테스트셋은 파이프라인 변경 과정의 이력 정리이며, 다양한 제품으로 새로 생성한 테스트가 아님

### 다음 단계
- 다양한 제품 이미지(불투명 포장, 빵, 음식 등) 10종 확보 후 v9 파이프라인으로 신규 테스트 필요
- 불투명 제품에서는 Kontext Pro 성공 가능성 높음 (투명 유리잔이 worst case)

## 패턴 분석

### 성공 패턴 (auto_score 기준, human 평가는 전부 실패)
- **v1 (text gate 없음)**: Fill Pro가 일관되게 0.833 채택. text_cleanliness=0.0이지만 다른 지표 우수
- **v7 (GPT 프롬프트 완화)**: GPT가 text=0.9를 줘서 0.836 채택. 하지만 GPT 점수가 불안정

### 실패 패턴
- **Kontext Pro**: 투명 유리잔에서 product_preservation=0.0 (100% 실패). 제품 경계를 인식 못함
- **Fill Pro + strict text gate**: 카페 배경에서 GPT text_cleanliness=0.0 빈발 → 전량 거부 → t2i+paste fallback
- **t2i+paste fallback**: 음료 겹침, 기하학적 도형, 합성 티 → 사용 불가 품질

### GPT text_cleanliness 불안정성
- 동일 파이프라인에서 text=0.9 (v7) vs text=0.0 (v8) → Flux seed 랜덤성 + GPT 평가 편차
- 현재 수정 (v9: text gate 비활성화)으로 해결 예정

## 한계 및 추가 테스트 필요

### 현재 한계
- **제품 이미지 1종만 테스트**: CAFE ADAGIO 아이스 아메리카노 (투명 유리잔)
- 투명 유리잔은 배경 제거(rembg/Stability)와 Kontext Pro 모두에서 난이도가 높은 케이스
- 불투명 제품(빵, 케이크, 포장 음료 등)에서는 결과가 다를 수 있음

### 추가 테스트 필요 제품 (10종 확보 시)
1. 불투명 포장 음료 (캔/페트병)
2. 베이커리 (빵/케이크)
3. 한식 메뉴 (국밥/비빔밥)
4. 커피 원두 패키지
5. 디저트 (마카롱/쿠키)
6. 분식 (떡볶이/김밥)
7. 음료 (스무디/쉐이크 — 불투명 잔)
8. 샐러드/건강식
9. 패스트푸드 (버거/피자)
10. 화장품/소품 (비식품)

### 추가 테스트 배경 프롬프트
- 카페 인테리어 (현재 테스트 중)
- 레스토랑/고급 식당
- 야외/자연광
- 깔끔한 스튜디오
- 나무 테이블/대리석
