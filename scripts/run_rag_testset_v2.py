"""
RAG 답변 품질 평가 테스트셋 v2 — Shoppie 지원 업종(카페/베이커리/음식점)만
4건 수정(수치금지, 업종체크, 되묻기과민, 페이스북금지) 반영 버전
Usage: python scripts/run_rag_testset_v2.py
"""
import json
import time
import uuid
import os
import requests

BASE_URL = "http://localhost:8765"
STREAM_ENDPOINT = f"{BASE_URL}/chat/message/stream"

DELEGATION_PATTERNS = [
    "선택하세요", "조화롭게", "상황에 맞게", "알아보세요",
    "경우에 따라", "적절히", "균형", "참고하세요",
    "잘 알아보", "검토하세요", "고려하세요",
]

ACTION_PATTERNS = [
    "지금 바로", "즉시", "먼저", "첫 번째로 할", "당장",
    "오늘", "이번 주", "지금 당장",
]

FABRICATED_NUMBER_PATTERNS = [
    "약 ", "%", "퍼센트", "명이", "명의", "명을", "원의", "원이",
    "배 증가", "배 상승", "배 향상",
]

FACEBOOK_PATTERNS = ["페이스북", "facebook", "fb 광고"]

TEST_CASES = [
    # ── 전략 질문 (3개) — 카페/베이커리/음식점 각 1개 ──
    {
        "id": 1,
        "type": "전략",
        "question": "서울 마포구에서 카페를 운영하고 있어요. 인스타그램으로 신규 고객을 늘리고 싶은데 어떤 콘텐츠 전략이 가장 효과적인가요?",
        "context": "카페/서울(마포)",
    },
    {
        "id": 2,
        "type": "전략",
        "question": "부산에서 작은 베이커리를 하는데, 네이버 플레이스와 인스타그램 중 어디에 먼저 집중해야 할까요? 예산은 월 5만원이에요.",
        "context": "베이커리/부산",
    },
    {
        "id": 3,
        "type": "전략",
        "question": "대구 동성로 근처에서 한식 음식점을 운영 중인데 저녁 매출이 점심보다 낮아요. SNS로 저녁 손님을 늘리려면 어떻게 해야 해요?",
        "context": "음식점(한식)/대구",
    },
    # ── 복합 질문 (2개) ──
    {
        "id": 4,
        "type": "복합",
        "question": "서울 성수동에서 디저트 카페를 운영 중인데, 인스타그램 팔로워는 300명인데 매장 방문으로 이어지지 않아요. 팔로워를 방문 고객으로 전환하는 방법과, 네이버 플레이스 관리도 같이 해야 할지 알고 싶어요.",
        "context": "카페(디저트)/서울(성수)",
    },
    {
        "id": 5,
        "type": "복합",
        "question": "인천에서 베이커리 카페를 운영하는데, 오픈한 지 3개월됐어요. 온라인 홍보를 아직 하나도 안 했는데, 지금 당장 해야 할 마케팅 채널 우선순위와 각 채널별 초기 세팅 방법이 궁금해요.",
        "context": "베이커리카페/인천",
    },
    # ── 단순 정보 질문 (2개) ──
    {
        "id": 6,
        "type": "단순정보",
        "question": "네이버 스마트플레이스 리뷰에 사장님 댓글 다는 방법이 어떻게 되나요?",
        "context": "업종미지정/미지정",
    },
    {
        "id": 7,
        "type": "단순정보",
        "question": "인스타그램 릴스랑 스토리 차이가 뭐예요? 카페 홍보에는 어느 게 더 좋아요?",
        "context": "카페/미지정",
    },
    # ── 트렌드/통계 질문 (2개) ──
    {
        "id": 8,
        "type": "트렌드/통계",
        "question": "요즘 서울 카페들이 SNS에서 어떤 방식으로 홍보하고 있는지 다른 매장 사례가 궁금해요.",
        "context": "카페/서울",
    },
    {
        "id": 9,
        "type": "트렌드/통계",
        "question": "최근 음식점 소상공인들이 가장 많이 활용하는 마케팅 채널이 뭔지 알고 싶어요. 통계나 트렌드 있으면 알려줘요.",
        "context": "음식점/미지정",
    },
    # ── 엣지케이스 (1개) ──
    {
        "id": 10,
        "type": "엣지케이스",
        "question": "카페 홍보",
        "context": "카페/미지정",
    },
]


def call_stream(question: str, session_id: str) -> dict:
    data = {
        "message": question,
        "session_id": session_id,
        "mode": "consult",
    }
    chunks = []
    intent = None
    error = None
    try:
        with requests.post(STREAM_ENDPOINT, data=data, stream=True, timeout=90) as resp:
            if resp.status_code != 200:
                return {"error": f"HTTP {resp.status_code}", "answer": ""}
            for line in resp.iter_lines(decode_unicode=True):
                if not line:
                    continue
                if line.startswith("data:"):
                    raw = line[5:].strip()
                    try:
                        payload = json.loads(raw)
                        ptype = payload.get("type")
                        if ptype == "chunk":
                            chunks.append(payload.get("content", ""))
                        elif ptype == "done":
                            intent = payload.get("intent")
                            break
                        elif ptype == "error":
                            error = payload.get("content", "unknown")
                            break
                    except json.JSONDecodeError:
                        pass
    except requests.exceptions.Timeout:
        error = "timeout"
    except Exception as e:
        error = str(e)

    return {"answer": "".join(chunks).strip(), "intent": intent, "error": error}


def check_delegation(answer: str) -> bool:
    return any(p in answer for p in DELEGATION_PATTERNS)


def check_action_items(answer: str) -> bool:
    return any(p in answer for p in ACTION_PATTERNS)


def check_fabricated_number(answer: str) -> bool:
    """근거 없는 수치 패턴 탐지 (간이 휴리스틱)"""
    import re
    # "약 N%" or "N%" 패턴
    if re.search(r"\d+\s*%", answer):
        return True
    # "N명" 패턴
    if re.search(r"\d[\d,]*\s*명", answer):
        return True
    return False


def check_facebook(answer: str) -> bool:
    return any(p in answer.lower() for p in FACEBOOK_PATTERNS)


def detect_route(answer: str) -> str:
    if "현재 저는 카페, 음식점, 베이커리 업종에 특화되어 있습니다" in answer:
        return "업종안내+RAG"
    if "{" in answer and "}" in answer:
        return "TrendAgent"
    if "참고 매장" in answer or "실행 아이디어" in answer:
        return "TrendAgent"
    if "현재 상황" in answer or "추천 전략" in answer:
        return "RAG(strategy)"
    if "지금 바로 할 것" in answer:
        return "RAG(strategy)"
    if "어떤 업종" in answer or "업종을 운영" in answer:
        return "슬롯필링"
    return "RAG/LLM"


def run_tests():
    results = []
    print(f"\n{'='*60}")
    print("RAG 테스트셋 v2 실행 중 (지원 업종만)...")
    print(f"{'='*60}\n")

    for tc in TEST_CASES:
        session_id = f"eval:{uuid.uuid4()}"
        print(f"[{tc['id']:02d}/{len(TEST_CASES)}] {tc['type']} — {tc['question'][:50]}...")

        start = time.time()
        result = call_stream(tc["question"], session_id)
        elapsed = time.time() - start

        answer = result.get("answer", "")
        error = result.get("error")

        if error:
            print(f"  ❌ 오류: {error}")
            route = "ERROR"
            delegation = fab_number = facebook = action = "-"
        else:
            route = detect_route(answer)
            delegation = "Y" if check_delegation(answer) else "N"
            fab_number = "Y" if check_fabricated_number(answer) else "N"
            facebook = "Y" if check_facebook(answer) else "N"
            action = "Y" if check_action_items(answer) else "N"
            print(f"  ✓ 경로={route}, 위임형={delegation}, 수치날조={fab_number}, 페북={facebook}, 액션={action}, {elapsed:.1f}s")
            print(f"  미리보기: {answer[:100].replace(chr(10), ' ')}...")

        results.append({
            **tc,
            "route": route,
            "delegation": delegation,
            "fab_number": fab_number,
            "facebook": facebook,
            "action_items": action,
            "answer": answer,
            "elapsed": elapsed,
            "error": error,
        })
        time.sleep(1)

    return results


def build_markdown(results: list) -> str:
    lines = []
    lines.append("# RAG 답변 품질 평가 테스트셋 v2")
    lines.append("")
    lines.append(f"- 생성일: 2026-04-03")
    lines.append(f"- 서버: localhost:8765 (4건 수정 적용 버전)")
    lines.append(f"- 지원 업종: 카페 / 베이커리 / 음식점")
    lines.append(f"- 총 케이스: {len(results)}개")
    lines.append("")
    lines.append("## 요약 테이블")
    lines.append("")
    lines.append("| # | 유형 | 질문 | 컨텍스트 | 실행 경로 | auto_score | human_score | 위임형 | 수치날조 | 페이스북 | 액션 | 비고 |")
    lines.append("|---|------|------|---------|----------|------------|-------------|--------|---------|---------|------|------|")

    for r in results:
        q_short = r["question"][:32] + ("..." if len(r["question"]) > 32 else "")
        note = r.get("error", "") or ""
        lines.append(
            f"| {r['id']} | {r['type']} | {q_short} | {r['context']} "
            f"| {r['route']} |  |  | {r['delegation']} | {r['fab_number']} | {r['facebook']} | {r['action_items']} | {note} |"
        )

    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 답변 전문")
    lines.append("")

    for r in results:
        lines.append(f"### Q{r['id']}. {r['question']}")
        lines.append(f"- **유형**: {r['type']}")
        lines.append(f"- **컨텍스트**: {r['context']}")
        lines.append(f"- **실행 경로**: {r['route']}")
        lines.append(f"- **위임형 표현**: {r['delegation']}")
        lines.append(f"- **수치 날조**: {r['fab_number']}")
        lines.append(f"- **페이스북 추천**: {r['facebook']}")
        lines.append(f"- **액션 아이템**: {r['action_items']}")
        lines.append(f"- **응답 시간**: {r['elapsed']:.1f}s")
        lines.append("")
        if r.get("error"):
            lines.append(f"**오류**: {r['error']}")
        else:
            lines.append("**답변:**")
            lines.append("")
            lines.append(r["answer"] or "(빈 답변)")
        lines.append("")
        lines.append("---")
        lines.append("")

    return "\n".join(lines)


if __name__ == "__main__":
    os.chdir("/Users/hyeonseokbae/Desktop/portfolio/shoppie")
    results = run_tests()

    md = build_markdown(results)
    out_path = "docs/evaluation/rag_testset_v2.md"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(md)

    print(f"\n✅ 완료! 저장 위치: {out_path}")

    total = len(results)
    errors = sum(1 for r in results if r.get("error"))
    delegation_count = sum(1 for r in results if r.get("delegation") == "Y")
    fab_count = sum(1 for r in results if r.get("fab_number") == "Y")
    facebook_count = sum(1 for r in results if r.get("facebook") == "Y")
    action_count = sum(1 for r in results if r.get("action_items") == "Y")
    print(f"\n📊 통계 (성공 {total - errors}/{total}건):")
    print(f"  - 위임형 표현 있음: {delegation_count}건")
    print(f"  - 수치 날조 의심: {fab_count}건")
    print(f"  - 페이스북 추천: {facebook_count}건")
    print(f"  - 액션 아이템 있음: {action_count}건")
