"""
RAG 답변 품질 평가 테스트셋 v3 — 20개 (Q9 성과 날조 금지 수정 반영)
Usage: python scripts/run_rag_testset_v3.py
"""
import json
import time
import uuid
import re
import os
import requests

BASE_URL = "http://localhost:8765"
STREAM_ENDPOINT = f"{BASE_URL}/chat/message/stream"

DELEGATION_PATTERNS = [
    "선택하세요", "조화롭게", "상황에 맞게", "알아보세요",
    "경우에 따라", "균형", "참고하세요", "잘 알아보",
    "검토하세요", "고려하세요", "결정하세요",
]

ACTION_PATTERNS = [
    "지금 바로", "즉시", "오늘", "이번 주", "지금 당장",
    "먼저", "첫 번째로", "당장",
]

PERFORMANCE_CLAIM_PATTERNS = [
    "고객이 늘었", "고객이 증가", "방문자가 늘었", "방문자가 증가",
    "매출이 올랐", "매출이 늘었", "매출 증가", "매출 상승",
    "효과가 있었", "효과를 봤", "성과가 있었",
    "유입이 늘었", "유입이 증가",
]

FACEBOOK_PATTERNS = ["페이스북", "facebook"]

TEST_CASES = [
    # ── 전략 질문 5개 ──
    {
        "id": 1, "type": "전략",
        "question": "서울 강남에서 분위기 좋은 카페를 운영 중인데 인스타그램 팔로워를 늘리기 위한 콘텐츠 전략이 궁금해요.",
        "context": "카페/서울(강남)",
    },
    {
        "id": 2, "type": "전략",
        "question": "부산 해운대에서 베이커리를 하는데 네이버 플레이스 노출을 높이고 싶어요. 어떻게 관리해야 할까요?",
        "context": "베이커리/부산(해운대)",
    },
    {
        "id": 3, "type": "전략",
        "question": "수원에서 파스타 음식점을 운영 중인데 평일 점심 매출이 약해요. SNS로 직장인 고객을 늘릴 방법을 알려주세요.",
        "context": "음식점(파스타)/수원",
    },
    {
        "id": 4, "type": "전략",
        "question": "인천에서 작은 카페를 운영하는데 오픈 초반이에요. 첫 달에 집중해야 할 온라인 마케팅 전략이 뭔가요?",
        "context": "카페/인천",
    },
    {
        "id": 5, "type": "전략",
        "question": "대구에서 빵집을 하고 있어요. 틱톡으로 홍보를 시작하려는데, 어떤 콘텐츠가 베이커리에 잘 맞을까요?",
        "context": "베이커리/대구",
    },
    # ── 복합형 질문 5개 ──
    {
        "id": 6, "type": "복합",
        "question": "서울 홍대에서 브런치 카페를 운영 중인데, 인스타그램 홍보 톤은 어떻게 잡아야 하고 주말 방문을 유도하려면 어떤 콘텐츠를 올려야 하나요? 예산은 월 10만원이에요.",
        "context": "카페(브런치)/서울(홍대)",
    },
    {
        "id": 7, "type": "복합",
        "question": "대전에서 한식 음식점을 하는데, 점심에는 회사원 손님이 많고 저녁에는 가족 단위가 많아요. 각 시간대별로 다른 SNS 전략이 필요한지, 아니면 하나로 통일하는 게 나은지 알고 싶어요.",
        "context": "음식점(한식)/대전",
    },
    {
        "id": 8, "type": "복합",
        "question": "서울 성수에서 디저트 카페를 운영 중이에요. 인스타그램이랑 네이버 플레이스를 둘 다 운영하고 싶은데 어디에 더 시간을 써야 하고, 각각 어떤 콘텐츠를 올리면 좋을까요?",
        "context": "카페(디저트)/서울(성수)",
    },
    {
        "id": 9, "type": "복합",
        "question": "부산에서 베이커리 카페를 시작했는데, 로컬 단골 고객을 만드는 방법이랑 SNS로 새 고객을 끌어오는 방법이 어떻게 다른지, 각각 어떻게 접근해야 할지 궁금해요.",
        "context": "베이커리카페/부산",
    },
    {
        "id": 10, "type": "복합",
        "question": "광주에서 분식집을 하는데 배달앱이랑 SNS 홍보를 동시에 하고 싶어요. 두 채널을 어떻게 연계하면 효율적인지 알려줘요. 월 예산은 15만원이에요.",
        "context": "음식점(분식)/광주",
    },
    # ── 단순 정보 질문 3개 ──
    {
        "id": 11, "type": "단순정보",
        "question": "네이버 스마트플레이스에서 영업시간 수정하는 방법이 어떻게 돼요?",
        "context": "미지정/미지정",
    },
    {
        "id": 12, "type": "단순정보",
        "question": "인스타그램 비즈니스 계정이랑 개인 계정 차이가 뭐예요? 카페 홍보에 어느 게 더 낫나요?",
        "context": "카페/미지정",
    },
    {
        "id": 13, "type": "단순정보",
        "question": "구글 비즈니스 프로필이랑 네이버 플레이스 중에 뭐가 더 중요해요?",
        "context": "미지정/미지정",
    },
    # ── 트렌드/통계 질문 4개 ──
    {
        "id": 14, "type": "트렌드/통계",
        "question": "요즘 카페들이 릴스로 홍보할 때 어떤 콘텐츠 포맷이 가장 많이 쓰이고 있어요?",
        "context": "카페/미지정",
    },
    {
        "id": 15, "type": "트렌드/통계",
        "question": "최근 베이커리 소상공인들이 SNS에서 어떻게 홍보하는지 다른 매장 사례가 궁금해요.",
        "context": "베이커리/미지정",
    },
    {
        "id": 16, "type": "트렌드/통계",
        "question": "2024년 이후 음식점 소상공인이 가장 많이 쓰는 마케팅 채널 트렌드가 어떻게 바뀌었나요?",
        "context": "음식점/미지정",
    },
    {
        "id": 17, "type": "트렌드/통계",
        "question": "요즘 서울 음식점들이 인스타그램 말고 다른 매장들은 어떤 SNS 채널을 추가로 활용하고 있나요?",
        "context": "음식점/서울",
    },
    # ── 엣지케이스 3개 ──
    {
        "id": 18, "type": "엣지케이스",
        "question": "홍보",
        "context": "미지정/미지정",
    },
    {
        "id": 19, "type": "엣지케이스",
        "question": "잘 모르겠어요",
        "context": "미지정/미지정",
    },
    {
        "id": 20, "type": "엣지케이스(업종밖)",
        "question": "서울에서 네일샵을 운영하는데 인스타그램으로 신규 고객을 늘리고 싶어요. 어떻게 해야 해요?",
        "context": "네일샵/서울 (지원 업종 외)",
    },
]


def call_stream(question: str, session_id: str) -> dict:
    data = {"message": question, "session_id": session_id, "mode": "consult"}
    chunks, error, intent = [], None, None
    try:
        with requests.post(STREAM_ENDPOINT, data=data, stream=True, timeout=90) as resp:
            if resp.status_code != 200:
                return {"error": f"HTTP {resp.status_code}", "answer": ""}
            for line in resp.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data:"):
                    continue
                try:
                    payload = json.loads(line[5:].strip())
                    t = payload.get("type")
                    if t == "chunk":
                        chunks.append(payload.get("content", ""))
                    elif t == "done":
                        intent = payload.get("intent")
                        break
                    elif t == "error":
                        error = payload.get("content", "unknown")
                        break
                except json.JSONDecodeError:
                    pass
    except requests.exceptions.Timeout:
        error = "timeout"
    except Exception as e:
        error = str(e)
    return {"answer": "".join(chunks).strip(), "intent": intent, "error": error}


def check_delegation(ans): return "Y" if any(p in ans for p in DELEGATION_PATTERNS) else "N"
def check_action(ans): return "Y" if any(p in ans for p in ACTION_PATTERNS) else "N"
def check_facebook(ans): return "Y" if any(p in ans.lower() for p in FACEBOOK_PATTERNS) else "N"

def check_fabricated_number(ans):
    if re.search(r"\d+\s*%(?!\()", ans):  # % 뒤에 ( 가 오면 매장명이므로 제외
        return "Y"
    if re.search(r"\d[\d,]+\s*명", ans):  # 4자리 이상 인원수
        return "Y"
    return "N"

def check_performance_claim(ans):
    return "Y" if any(p in ans for p in PERFORMANCE_CLAIM_PATTERNS) else "N"

def detect_route(ans):
    if "현재 저는 카페, 음식점, 베이커리 업종에 특화되어 있습니다" in ans:
        return "업종안내+RAG"
    if "현재 상황" in ans and "추천 전략" in ans:
        return "RAG(strategy)"
    if "지금 바로 할 것" in ans and "현재 상황" in ans:
        return "RAG(strategy)"
    if "{" in ans and "}" in ans:
        return "TrendAgent"
    if "참고 매장" in ans or "실행 아이디어" in ans:
        return "TrendAgent"
    if "어떤 업종" in ans or "업종을 운영" in ans:
        return "슬롯필링"
    return "RAG/LLM"


def run_tests():
    results = []
    print(f"\n{'='*65}")
    print("RAG 테스트셋 v3 실행 중 (20개, Q9 성과 날조 금지 반영)...")
    print(f"{'='*65}\n")

    for tc in TEST_CASES:
        session_id = f"eval:{uuid.uuid4()}"
        print(f"[{tc['id']:02d}/{len(TEST_CASES)}] {tc['type']} — {tc['question'][:55]}...")

        start = time.time()
        result = call_stream(tc["question"], session_id)
        elapsed = time.time() - start
        ans = result.get("answer", "")
        err = result.get("error")

        if err:
            print(f"  ❌ 오류: {err}")
            route = deleg = fab_num = perf = fb = action = "-"
        else:
            route = detect_route(ans)
            deleg = check_delegation(ans)
            fab_num = check_fabricated_number(ans)
            perf = check_performance_claim(ans)
            fb = check_facebook(ans)
            action = check_action(ans)
            print(f"  ✓ 경로={route}, 위임={deleg}, 수치={fab_num}, 성과={perf}, 페북={fb}, 액션={action}, {elapsed:.1f}s")
            print(f"  미리보기: {ans[:90].replace(chr(10), ' ')}...")

        results.append({**tc, "route": route, "delegation": deleg,
                        "fab_number": fab_num, "perf_claim": perf,
                        "facebook": fb, "action_items": action,
                        "answer": ans, "elapsed": elapsed, "error": err})
        time.sleep(1)

    return results


def build_markdown(results):
    lines = [
        "# RAG 답변 품질 평가 테스트셋 v3",
        "",
        "- 생성일: 2026-04-03",
        "- 서버: localhost:8765 (Q9 성과 날조 금지 수정 반영)",
        "- 지원 업종: 카페 / 베이커리 / 음식점",
        f"- 총 케이스: {len(results)}개",
        "",
        "## 요약 테이블",
        "",
        "| # | 유형 | 질문 | 컨텍스트 | 실행 경로 | human_score | 위임형 | 수치날조 | 성과날조 | 액션 | 비고 |",
        "|---|------|------|---------|----------|-------------|--------|---------|---------|------|------|",
    ]
    for r in results:
        q = r["question"][:30] + ("..." if len(r["question"]) > 30 else "")
        note = r.get("error") or ""
        lines.append(
            f"| {r['id']} | {r['type']} | {q} | {r['context']} "
            f"| {r['route']} |  | {r['delegation']} | {r['fab_number']} "
            f"| {r['perf_claim']} | {r['action_items']} | {note} |"
        )

    lines += ["", "---", "", "## 답변 전문", ""]
    for r in results:
        lines += [
            f"### Q{r['id']}. {r['question']}",
            f"- **유형**: {r['type']}",
            f"- **컨텍스트**: {r['context']}",
            f"- **실행 경로**: {r['route']}",
            f"- **위임형**: {r['delegation']} | **수치날조**: {r['fab_number']} | **성과날조**: {r['perf_claim']} | **페이스북**: {r['facebook']} | **액션**: {r['action_items']}",
            f"- **응답 시간**: {r['elapsed']:.1f}s",
            "",
            "**오류:**" if r.get("error") else "**답변:**",
            "",
            r.get("error") or r["answer"] or "(빈 답변)",
            "",
            "---",
            "",
        ]
    return "\n".join(lines)


if __name__ == "__main__":
    os.chdir("/Users/hyeonseokbae/Desktop/portfolio/shoppie")
    results = run_tests()
    md = build_markdown(results)
    out = "docs/evaluation/rag_testset_v3.md"
    with open(out, "w", encoding="utf-8") as f:
        f.write(md)

    print(f"\n✅ 완료: {out}")
    ok = sum(1 for r in results if not r.get("error"))
    print(f"\n📊 통계 ({ok}/{len(results)}건 성공):")
    for label, key in [("위임형", "delegation"), ("수치날조", "fab_number"),
                        ("성과날조", "perf_claim"), ("페이스북", "facebook"), ("액션", "action_items")]:
        cnt = sum(1 for r in results if r.get(key) == "Y")
        print(f"  - {label}: {cnt}건")
