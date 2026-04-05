# Fonts

이 폴더는 프로젝트에서 직접 사용하는 기본 폰트 위치입니다.

## 권장 파일

- `NotoSansCJK-Regular.ttc`
- `NotoSansCJK-Bold.ttc`
- `NotoSerifCJK-Regular.ttc`
- `NotoSerifCJK-Bold.ttc`

최소 구성은 아래 2개입니다.

- `NotoSansCJK-Regular.ttc`
- `NotoSansCJK-Bold.ttc`

## 현재 포함된 폴백 폰트

- `AppleSDGothicNeo.ttc`
- `PingFang.ttc`
- `Hiragino Sans GB.ttc`

이 3개는 macOS 기본 CJK 컬렉션 폰트를 프로젝트에 복사한 폴백입니다.

- 한국어 우선: `AppleSDGothicNeo.ttc`
- 중국어 우선: `PingFang.ttc`
- 일본어/중문 보조: `Hiragino Sans GB.ttc`

정식 목표는 여전히 `NotoSansCJK-*`와 `NotoSerifCJK-*`를 이 폴더에 넣는 것입니다.
해당 파일이 들어오면 폰트 로더가 이 파일들을 최우선으로 사용합니다.

## 목적

- 한국어, 영어, 일본어, 중국어를 한 번에 안정적으로 지원
- 운영체제 폰트 유무에 의존하지 않기
- 로컬/배포 환경에서 같은 텍스트 오버레이 결과를 유지하기

## 우선순위

현재 폰트 로더는 아래 순서로 폰트를 찾습니다.

1. `src/assets/fonts/`
2. `/mnt/fonts`
3. 시스템 폰트
4. PIL 기본 폰트
