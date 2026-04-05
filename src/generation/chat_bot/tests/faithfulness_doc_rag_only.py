"""
doc_rag Intent 질문만으로 Faithfulness 측정

목적:
- 매장 정보/사례 기반 질문만 측정 (문서 필요)
- marketing_counsel(전략/예산) 제외 (문서 불필요)
"""

import json
import random
import time
from pathlib import Path

from langchain_openai import ChatOpenAI

from src.generation.chat_bot.rag.chain import SmallBizRAG
from src.generation.chat_bot.rag.prompts import IntentRouter
from src.utils.logging import get_logger

logger = get_logger(__name__)


class DocRAGFaithfulnessBenchmark:
    """doc_rag Intent 질문만으로 Faithfulness 측정"""

    def __init__(self, model: str = "gpt-4o-mini"):
        self.rag = SmallBizRAG(llm_model=model)
        self.intent_router = IntentRouter()
        self.judge_llm = ChatOpenAI(model="gpt-4o", temperature=0)
        self.model = model

        # 비용 계산용
        self.MODEL_COSTS = {
            "gpt-4o-mini": {"input": 0.00015 / 1000, "output": 0.0006 / 1000},
        }

    def generate_doc_rag_queries(self, num_docs: int = 50) -> list:
        """doc_rag 질문 생성 (매장 추천, 사례 기반)"""
        logger.info(f"doc_rag 쿼리 생성 중... (문서: {num_docs}개)")

        # 문서 샘플링
        all_docs = self.rag.vectorstore.get()
        indices = random.sample(range(len(all_docs["ids"])), min(num_docs, len(all_docs["ids"])))

        queries = []

        for idx in indices:
            metadata = all_docs["metadatas"][idx]
            content = all_docs["documents"][idx][:300]

            title = metadata.get("title", "알 수 없음")
            location = metadata.get("location", "알 수 없음")
            industry = metadata.get("industry", "알 수 없음")

            # doc_rag 패턴 쿼리 생성 프롬프트
            prompt = f"""다음 매장 정보를 보고 **매장 추천/정보 질문** 2개를 생성하세요.

매장 정보:
- 제목: {title}
- 지역: {location}
- 업종: {industry}
- 설명: {content}

요구사항:
- "추천해줘", "어디 있어?", "알려줘", "사례" 같은 doc_rag 키워드 포함
- 예: "{location}에서 {industry} 추천해줘", "{industry} 성공 사례 알려줘"
- 각 질문은 한 줄로 작성
- 마케팅 전략/예산 질문 제외

형식:
1. [질문1]
2. [질문2]
"""

            try:
                response = self.judge_llm.invoke([{"role": "user", "content": prompt}])
                lines = response.content.strip().split("\n")

                for line in lines:
                    query = line.strip()
                    if query and (query[0].isdigit() or query.startswith("-")):
                        query = query.split(".", 1)[-1].strip()
                        query = query.lstrip("- ").strip()

                    if query and len(query) > 5:
                        # Intent 확인
                        intent = self.intent_router.classify(query)

                        # doc_rag만 추가
                        if intent == "doc_rag":
                            queries.append({
                                "query": query,
                                "doc_id": all_docs["ids"][idx],
                                "correct_title": title,
                                "correct_location": location,
                                "correct_content": content,
                            })

            except Exception as e:
                logger.warning(f"쿼리 생성 실패: {e}")
                continue

        logger.info(f"doc_rag 쿼리 생성 완료: {len(queries)}개")
        return queries

    def measure_faithfulness(self, queries: list, sample_size: int = 30) -> dict:
        """Faithfulness 측정"""
        logger.info(f"Faithfulness 측정 중... (샘플: {sample_size}개)")

        sampled = random.sample(queries, min(sample_size, len(queries)))

        faithfulness_scores = []
        relevancy_scores = []
        latencies = []
        token_counts = []
        costs = []
        details = []

        for i, sq in enumerate(sampled, 1):
            logger.info(f"  진행: {i}/{len(sampled)} - {sq['query'][:50]}...")

            # 검색
            retrieved = self.rag.retrieve(query=sq["query"], k=3)

            # 생성
            start = time.time()
            answer = self.rag.generate(
                query=sq["query"],
                retrieved_docs=retrieved,
                user_context=None,
            )
            latency = (time.time() - start) * 1000
            latencies.append(latency)

            # 토큰 수 추정
            input_tokens = len(sq["query"]) * 1.5 + sum(len(d["content"]) for d in retrieved) * 1.5
            output_tokens = len(answer) * 1.5
            total_tokens = int(input_tokens + output_tokens)
            token_counts.append(total_tokens)

            # 비용 계산
            cost = (
                input_tokens * self.MODEL_COSTS[self.model]["input"] +
                output_tokens * self.MODEL_COSTS[self.model]["output"]
            )
            costs.append(cost)

            # Faithfulness 평가
            faithfulness = self._evaluate_faithfulness(answer, retrieved)
            faithfulness_scores.append(faithfulness)

            # Answer Relevancy 평가
            relevancy = self._evaluate_answer_relevancy(sq["query"], answer)
            relevancy_scores.append(relevancy)

            details.append({
                "query": sq["query"],
                "answer": answer[:200],
                "faithfulness": faithfulness,
                "relevancy": relevancy,
                "latency_ms": latency,
                "retrieved_titles": [d["metadata"].get("title") for d in retrieved],
            })

        metrics = {
            "num_queries": len(sampled),
            "avg_faithfulness": sum(faithfulness_scores) / len(faithfulness_scores),
            "avg_relevancy": sum(relevancy_scores) / len(relevancy_scores),
            "avg_latency_ms": sum(latencies) / len(latencies),
            "avg_tokens": int(sum(token_counts) / len(token_counts)),
            "avg_cost": sum(costs) / len(costs),
            "details": details[:10],  # 처음 10개만 저장
        }

        logger.info("Faithfulness 측정 완료")
        return metrics

    def _evaluate_faithfulness(self, answer: str, retrieved_docs: list) -> float:
        """충실도 평가"""
        contexts = "\n\n".join([
            f"문서 {i+1}: {d['content'][:300]}"
            for i, d in enumerate(retrieved_docs[:3])
        ])

        prompt = f"""다음 답변이 제공된 문서들의 내용에 얼마나 충실한지 0-1 사이의 점수로 평가하세요.

참고 문서:
{contexts}

답변: {answer}

평가 기준:
- 1.0: 모든 내용이 문서에서 유래
- 0.7-0.9: 대부분 문서 기반이지만 일부 추론 포함
- 0.4-0.6: 절반 정도만 문서 기반
- 0.0-0.3: 문서와 무관하거나 환각(hallucination) 많음

점수만 출력하세요 (예: 0.90):"""

        try:
            response = self.judge_llm.invoke([{"role": "user", "content": prompt}])
            score = float(response.content.strip())
            return max(0.0, min(1.0, score))
        except Exception as e:
            logger.warning(f"Faithfulness 평가 실패: {e}")
            return 0.5

    def _evaluate_answer_relevancy(self, query: str, answer: str) -> float:
        """답변 관련성 평가"""
        prompt = f"""다음 질문에 대한 답변의 관련성을 0-1 사이의 점수로 평가하세요.

질문: {query}

답변: {answer}

평가 기준:
- 1.0: 완벽하게 질문에 답함
- 0.7-0.9: 대부분 관련있지만 일부 불필요한 내용 포함
- 0.4-0.6: 부분적으로만 관련있음
- 0.0-0.3: 질문과 무관함

점수만 출력하세요 (예: 0.85):"""

        try:
            response = self.judge_llm.invoke([{"role": "user", "content": prompt}])
            score = float(response.content.strip())
            return max(0.0, min(1.0, score))
        except Exception as e:
            logger.warning(f"Relevancy 평가 실패: {e}")
            return 0.5


def main():
    print("\n" + "="*70)
    print("doc_rag Intent 전용 Faithfulness 벤치마크")
    print("="*70)

    # 벤치마크 실행
    benchmark = DocRAGFaithfulnessBenchmark(model="gpt-4o-mini")

    # 1. doc_rag 쿼리 생성
    queries = benchmark.generate_doc_rag_queries(num_docs=50)
    print(f"\n생성된 doc_rag 쿼리: {len(queries)}개")

    # 2. Faithfulness 측정
    metrics = benchmark.measure_faithfulness(queries, sample_size=30)

    # 3. 결과 출력
    print("\n" + "="*70)
    print("📊 doc_rag Intent Faithfulness 결과")
    print("="*70)
    print(f"\n총 쿼리 수: {metrics['num_queries']}개")
    print(f"\n[Generation 품질]")
    print(f"  Faithfulness: {metrics['avg_faithfulness']:.3f} ({metrics['avg_faithfulness']*100:.1f}%)")
    print(f"  Answer Relevancy: {metrics['avg_relevancy']:.3f} ({metrics['avg_relevancy']*100:.1f}%)")
    print(f"  평균 생성 시간: {metrics['avg_latency_ms']:.1f}ms")
    print(f"  평균 토큰 사용: {metrics['avg_tokens']}")
    print(f"  평균 비용: ${metrics['avg_cost']:.4f}")

    # 4. 상세 결과 샘플 출력
    print(f"\n[샘플 답변 (처음 3개)]")
    for i, detail in enumerate(metrics['details'][:3], 1):
        print(f"\n{i}. 질문: {detail['query']}")
        print(f"   Faithfulness: {detail['faithfulness']:.2f}")
        print(f"   Relevancy: {detail['relevancy']:.2f}")
        print(f"   답변: {detail['answer']}...")
        print(f"   검색 문서: {', '.join(detail['retrieved_titles'][:3])}")

    print("\n" + "="*70)

    # 5. 결과 저장
    output_path = Path("src/generation/chat_bot/tests/results/faithfulness_doc_rag_only.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump({
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "model": "gpt-4o-mini",
            "intent_filter": "doc_rag only",
            "metrics": metrics,
        }, f, indent=2, ensure_ascii=False)

    print(f"\n결과 저장: {output_path}")


if __name__ == "__main__":
    main()
