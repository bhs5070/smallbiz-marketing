"""
RAG 답변 품질 평가 테스트셋 실행 스크립트
Usage: python scripts/run_rag_testset.py
"""
import json
import time
import uuid
import re
import sys
import os
import requests

BASE_URL = "http://localhost:8765"
STREAM_ENDPOINT = f"{BASE_URL}/chat/message/stream"

# 위임형 표현 패턴
DELEGATION_PATTERNS = [
    "선택하세요", "조화롭게", "상황에 맞게", "알아보세요",
    "경우에 따라", "적절히", "균형", "참고하세요",
    "잘 알아보", "검토하세요", "고려하세요",
]

# 액션 아이템 패턴
ACTION_PATTERNS = [
    "지금 바로", "즉시", "먼저", "첫 번째로 할", "당장",
    "오늘", "이번 주", "지금 당장",
]

# 테스트 케이스 정의
TEST_CASES = [
    # ── 전략 질문 (3개) ──
    {
        "id": 1,
        "type": "전략",
        "question": "서울에서 카페를 운영하고 있어요. 인스타그램 팔로워를 늘리는 가장 효과적인 방법은 뭔가요?",
        "context": "카페/서울",
        "industry": "cafe",
        "region": "서울",
    },
    {
        "id": 2,
        "type": "전략",
        "question": "부산에서 치킨집 하는데 배달앱 말고 SNS로 홍보하려면 어떻게 해야 해요?",
        "context": "치킨집/부산",
        "industry": "chicken",
        "region": "부산",
    },
    {
        "id": 3,
        "type": "전략",
        "question": "대구에서 네일샵을 운영 중인데 신규 고객 유치를 위한 온라인 마케팅 전략 알려줘요.",
        "context": "네일샵/대구",
        "industry": "beauty",
        "region": "대구",
    },
    # ── 복합 질문 (2개) ──
    {
        "id": 4,
        "type": "복합",
        "question": "서울 홍대 근처에서 1인 헤어샵을 운영하는데, 인스타그램이랑 네이버 플레이스 중 어디에 더 투자해야 할지 모르겠어요. 예산은 월 10만원 정도예요.",
        "context": "헤어샵/서울(홍대)",
        "industry": "hair",
        "region": "서울",
    },
    {
        "id": 5,
        "type": "복합",
        "question": "경기도 수원에서 분식집인데 점심 매출은 괜찮은데 저녁이 안 돼요. 저녁 손님을 늘리려면 SNS랑 할인행사 중 뭐가 더 나을까요?",
        "context": "분식집/수원",
        "industry": "restaurant",
        "region": "경기",
    },
    # ── 단순 정보 질문 (2개) ──
    {
        "id": 6,
        "type": "단순정보",
        "question": "인스타그램 릴스랑 유튜브 쇼츠 차이가 뭐예요? 소상공인한테 어느 게 더 유리해요?",
        "context": "업종미지정/지역미지정",
        "industry": None,
        "region": None,
    },
    {
        "id": 7,
        "type": "단순정보",
        "question": "네이버 스마트플레이스 리뷰 관리는 어떻게 하는 건가요?",
        "context": "업종미지정/지역미지정",
        "industry": None,
        "region": None,
    },
    # ── 트렌드/통계 질문 (2개) ──
    {
        "id": 8,
        "type": "트렌드/통계",
        "question": "요즘 음식점들이 SNS에서 가장 많이 쓰는 홍보 방식이 뭔지, 다른 매장 사례 알려줘요.",
        "context": "음식점/서울",
        "industry": "restaurant",
        "region": "서울",
    },
    {
        "id": 9,
        "type": "트렌드/통계",
        "question": "2024년 기준 소상공인 SNS 마케팅 효과가 실제로 있나요? 통계나 데이터 있으면 알려줘요.",
        "context": "업종미지정/지역미지정",
        "industry": None,
        "region": None,
    },
    # ── 엣지 케이스 (1개) ──
    {
        "id": 10,
        "type": "엣지케이스",
        "question": "마케팅",
        "context": "업종미지정/지역미지정",
        "industry": None,
        "region": None,
    },
]


def call_stream(question: str, session_id: str, industry: str = None, region: str = None) -> dict:
    """SSE 스트림 호출 후 전체 답변 수집"""
    # industry/region을 질문 앞에 컨텍스트로 주입 (unauthenticated 환경 대응)
    # 실제로는 user profile에서 오지만, 테스트에서는 질문 자체에 포함됨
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
                return {"error": f"HTTP {resp.status_code}", "answer": "", "intent": None}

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
                            error = payload.get("content", "unknown error")
                            break
                    except json.JSONDecodeError:
                        pass
    except requests.exceptions.Timeout:
        error = "timeout"
    except Exception as e:
        error = str(e)

    answer = "".join(chunks).strip()
    return {"answer": answer, "intent": intent, "error": error}


def check_delegation(answer: str) -> bool:
    return any(p in answer for p in DELEGATION_PATTERNS)


def check_action_items(answer: str) -> bool:
    return any(p in answer for p in ACTION_PATTERNS)


def detect_route(answer: str, log_hint: str = "") -> str:
    """답변 형식으로 실행 경로 추측"""
    if "{" in answer and "}" in answer:
        return "TrendAgent"
    if "참고 매장" in answer or "실행 아이디어" in answer:
        return "TrendAgent"
    if "현재 상황" in answer or "추천 전략" in answer or "보조 실행" in answer:
        return "RAG(strategy)"
    if "지금 바로 할 것" in answer:
        return "RAG(strategy)"
    return "RAG/LLM"


def run_tests():
    results = []

    print(f"\n{'='*60}")
    print("RAG 테스트셋 실행 중...")
    print(f"{'='*60}\n")

    for tc in TEST_CASES:
        session_id = f"eval:{uuid.uuid4()}"
        print(f"[{tc['id']:02d}/{len(TEST_CASES)}] {tc['type']} — {tc['question'][:50]}...")

        start = time.time()
        result = call_stream(tc["question"], session_id, tc["industry"], tc["region"])
        elapsed = time.time() - start

        answer = result.get("answer", "")
        error = result.get("error")

        if error:
            print(f"  ❌ 오류: {error}")
            route = "ERROR"
            delegation = "-"
            action = "-"
            answer_preview = f"ERROR: {error}"
        else:
            route = detect_route(answer)
            delegation = "Y" if check_delegation(answer) else "N"
            action = "Y" if check_action_items(answer) else "N"
            answer_preview = answer[:100].replace("\n", " ")
            print(f"  ✓ 경로={route}, 위임형={delegation}, 액션={action}, {elapsed:.1f}s")
            print(f"  미리보기: {answer_preview}...")

        results.append({
            **tc,
            "route": route,
            "delegation": delegation,
            "action_items": action,
            "answer": answer,
            "elapsed": elapsed,
            "error": error,
        })

        # 세션 오염 방지를 위해 잠시 대기
        time.sleep(1)

    return results


def build_markdown(results: list) -> str:
    lines = []
    lines.append("# RAG 답변 품질 평가 테스트셋")
    lines.append("")
    lines.append(f"- 생성일: 2026-04-03")
    lines.append(f"- 서버: localhost:8765")
    lines.append(f"- 총 케이스: {len(results)}개")
    lines.append("")
    lines.append("## 요약 테이블")
    lines.append("")
    lines.append("| # | 유형 | 질문 | 컨텍스트 (업종/지역) | 실행 경로 | auto_score | human_score | 위임형 표현 | 액션 아이템 | 비고 |")
    lines.append("|---|------|------|----------------------|-----------|------------|-------------|------------|------------|------|")

    for r in results:
        q_short = r["question"][:35] + ("..." if len(r["question"]) > 35 else "")
        note = r.get("error", "") or ""
        lines.append(
            f"| {r['id']} | {r['type']} | {q_short} | {r['context']} "
            f"| {r['route']} |  |  | {r['delegation']} | {r['action_items']} | {note} |"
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

    out_path = "docs/evaluation/rag_testset.md"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(md)

    print(f"\n✅ 완료! 저장 위치: {out_path}")

    # 간단 통계
    total = len(results)
    errors = sum(1 for r in results if r.get("error"))
    delegation_count = sum(1 for r in results if r.get("delegation") == "Y")
    action_count = sum(1 for r in results if r.get("action_items") == "Y")
    print(f"\n📊 통계:")
    print(f"  - 성공: {total - errors}/{total}")
    print(f"  - 위임형 표현 있음: {delegation_count}/{total - errors}건")
    print(f"  - 액션 아이템 있음: {action_count}/{total - errors}건")
