"""
RAG 시스템 종합 벤치마크

측정 지표:
1. Retrieval 성능
   - Recall@k (k=1,3,5,10)
   - Precision@k (k=1,3,5,10)
   - MRR (Mean Reciprocal Rank)

2. Generation 품질
   - Answer Relevancy
   - Faithfulness

3. 시스템 성능
   - Latency (Retrieval / Generation / Total)
   - Cost (토큰 사용량)

사용법:
    python -m src.generation.chat_bot.tests.rag_benchmark --num-docs 100 --queries-per-doc 3
"""

import argparse
import json
import time
from collections import defaultdict
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from langchain_openai import ChatOpenAI

from src.generation.chat_bot.rag.chain import SmallBizRAG
from src.generation.chat_bot.rag.prompts import UserContext
from src.utils.logging import get_logger

logger = get_logger(__name__)


# ============================================
# Data Classes
# ============================================

@dataclass
class SyntheticQuery:
    """합성 쿼리"""
    query: str
    doc_id: str  # 정답 문서 ID
    doc_metadata: Dict[str, Any]
    doc_content: str


@dataclass
class RetrievalMetrics:
    """Retrieval 지표"""
    recall_at_1: float
    recall_at_3: float
    recall_at_5: float
    recall_at_10: float
    precision_at_1: float
    precision_at_3: float
    precision_at_5: float
    precision_at_10: float
    mrr: float
    avg_retrieval_latency_ms: float


@dataclass
class GenerationMetrics:
    """Generation 지표"""
    answer_relevancy: float
    faithfulness: float
    avg_generation_latency_ms: float
    avg_tokens_per_query: int
    avg_cost_per_query: float


@dataclass
class BenchmarkResult:
    """벤치마크 전체 결과"""
    timestamp: str
    num_queries: int
    retrieval_metrics: RetrievalMetrics
    generation_metrics: GenerationMetrics
    total_latency_ms: float
    total_cost: float


# ============================================
# RAG Benchmark Class
# ============================================

class RAGBenchmark:
    """RAG 시스템 종합 벤치마크"""

    def __init__(self, model: str = "gpt-4o-mini", use_reranker: bool = False):
        """
        Args:
            model: LLM 모델 이름
            use_reranker: Reranker 사용 여부
        """
        logger.info(f"RAG 벤치마크 초기화 (모델: {model})")

        self.rag = SmallBizRAG(llm_model=model, use_reranker=use_reranker)
        self.judge_llm = ChatOpenAI(model="gpt-4o", temperature=0)  # 평가는 GPT-4o 사용
        self.model = model

        # 비용 계산용
        self.MODEL_COSTS = {
            "gpt-4o": {"input": 0.0025 / 1000, "output": 0.010 / 1000},
            "gpt-4o-mini": {"input": 0.00015 / 1000, "output": 0.0006 / 1000},
            "gpt-3.5-turbo": {"input": 0.0005 / 1000, "output": 0.0015 / 1000},
        }

    def sample_documents(self, num_docs: int = 100) -> List[Dict[str, Any]]:
        """벡터스토어에서 문서 샘플링"""
        logger.info(f"문서 샘플링 중... (목표: {num_docs}개)")

        # Chroma에서 전체 문서 가져오기
        all_docs = self.rag.vectorstore.get()
        ids = all_docs["ids"]
        metadatas = all_docs["metadatas"]
        documents = all_docs["documents"]

        # 샘플링
        import random
        indices = random.sample(range(len(ids)), min(num_docs, len(ids)))

        sampled = []
        for idx in indices:
            sampled.append({
                "id": ids[idx],
                "metadata": metadatas[idx],
                "content": documents[idx],
            })

        logger.info(f"  샘플링 완료: {len(sampled)}개 문서")
        return sampled

    def generate_synthetic_queries(
        self,
        documents: List[Dict[str, Any]],
        queries_per_doc: int = 3
    ) -> List[SyntheticQuery]:
        """문서에서 합성 쿼리 생성"""
        logger.info(f"합성 쿼리 생성 중... (문서당 {queries_per_doc}개)")

        synthetic_queries = []

        for i, doc in enumerate(documents, 1):
            if i % 10 == 0:
                logger.info(f"  진행: {i}/{len(documents)} 문서")

            # LLM으로 질문 생성
            content = doc["content"][:500]  # 처음 500자만 사용
            metadata = doc["metadata"]

            prompt = f"""다음 매장 정보를 보고 사용자가 물어볼 만한 질문 {queries_per_doc}개를 생성하세요.

매장 정보:
제목: {metadata.get('title', '알 수 없음')}
지역: {metadata.get('location', '알 수 없음')}
업종: {metadata.get('industry', '알 수 없음')}
설명: {content}

요구사항:
- 실제 사용자가 물어볼 법한 자연스러운 질문
- 각 질문은 한 줄로 작성
- 질문은 이 매장과 관련된 내용이어야 함
- 다양한 질문 유형 (추천, 정보, 방문 팁 등)

형식:
1. [질문1]
2. [질문2]
3. [질문3]
"""

            try:
                response = self.judge_llm.invoke([{"role": "user", "content": prompt}])
                lines = response.content.strip().split("\n")

                for line in lines:
                    # "1. ", "2. " 제거
                    query = line.strip()
                    if query and (query[0].isdigit() or query.startswith("-")):
                        query = query.split(".", 1)[-1].strip()
                        query = query.lstrip("- ").strip()

                    if query and len(query) > 5:
                        synthetic_queries.append(SyntheticQuery(
                            query=query,
                            doc_id=doc["id"],
                            doc_metadata=metadata,
                            doc_content=content,
                        ))

                        if len(synthetic_queries) >= len(documents) * queries_per_doc:
                            break

            except Exception as e:
                logger.warning(f"  쿼리 생성 실패 (문서 {i}): {e}")
                continue

        logger.info(f"  생성 완료: {len(synthetic_queries)}개 쿼리")
        return synthetic_queries

    def measure_retrieval_metrics(
        self,
        queries: List[SyntheticQuery],
        k_values: List[int] = [1, 3, 5, 10]
    ) -> Tuple[RetrievalMetrics, List[Dict]]:
        """Retrieval 지표 측정"""
        logger.info(f"Retrieval 지표 측정 중... (k={k_values})")

        max_k = max(k_values)
        results_per_query = []  # 각 쿼리별 검색 결과 저장
        latencies = []

        # k별 hit count
        hits = {k: 0 for k in k_values}
        precision_scores = {k: [] for k in k_values}
        reciprocal_ranks = []

        for i, sq in enumerate(queries, 1):
            if i % 20 == 0:
                logger.info(f"  진행: {i}/{len(queries)} 쿼리")

            # 검색 수행
            start = time.time()
            retrieved = self.rag.retrieve(query=sq.query, k=max_k)
            latency = (time.time() - start) * 1000
            latencies.append(latency)

            # 검색된 문서 ID 추출
            retrieved_ids = []
            for doc in retrieved:
                # Chroma의 경우 metadata에서 ID 추출
                # 또는 content/metadata를 비교하여 매칭
                # 여기서는 metadata의 title로 매칭
                if doc["metadata"].get("title") == sq.doc_metadata.get("title"):
                    retrieved_ids.append(sq.doc_id)
                else:
                    retrieved_ids.append(None)

            # 정답 문서가 검색되었는지 확인 (title로 매칭)
            correct_title = sq.doc_metadata.get("title")
            positions = []
            for rank, doc in enumerate(retrieved, 1):
                if doc["metadata"].get("title") == correct_title:
                    positions.append(rank)

            # Recall@k 계산
            for k in k_values:
                if any(pos <= k for pos in positions):
                    hits[k] += 1

            # Precision@k 계산 (간단화: 정답 문서가 있으면 1/k, 없으면 0)
            for k in k_values:
                if any(pos <= k for pos in positions):
                    precision_scores[k].append(1.0 / k)
                else:
                    precision_scores[k].append(0.0)

            # MRR 계산
            if positions:
                reciprocal_ranks.append(1.0 / min(positions))
            else:
                reciprocal_ranks.append(0.0)

            # 결과 저장
            results_per_query.append({
                "query": sq.query,
                "correct_title": correct_title,
                "retrieved_titles": [doc["metadata"].get("title") for doc in retrieved[:10]],
                "found": bool(positions),
                "rank": min(positions) if positions else None,
            })

        # 지표 계산
        num_queries = len(queries)
        metrics = RetrievalMetrics(
            recall_at_1=hits[1] / num_queries,
            recall_at_3=hits[3] / num_queries,
            recall_at_5=hits[5] / num_queries,
            recall_at_10=hits[10] / num_queries,
            precision_at_1=sum(precision_scores[1]) / num_queries,
            precision_at_3=sum(precision_scores[3]) / num_queries,
            precision_at_5=sum(precision_scores[5]) / num_queries,
            precision_at_10=sum(precision_scores[10]) / num_queries,
            mrr=sum(reciprocal_ranks) / num_queries,
            avg_retrieval_latency_ms=sum(latencies) / len(latencies),
        )

        logger.info("  Retrieval 측정 완료")
        return metrics, results_per_query

    def measure_generation_metrics(
        self,
        queries: List[SyntheticQuery],
        num_samples: int = 30
    ) -> GenerationMetrics:
        """Generation 지표 측정 (샘플링)"""
        logger.info(f"Generation 지표 측정 중... (샘플: {num_samples}개)")

        import random
        sampled = random.sample(queries, min(num_samples, len(queries)))

        relevancy_scores = []
        faithfulness_scores = []
        latencies = []
        token_counts = []
        costs = []

        for i, sq in enumerate(sampled, 1):
            logger.info(f"  진행: {i}/{len(sampled)} 쿼리")

            # 검색
            retrieved = self.rag.retrieve(query=sq.query, k=5)

            # 생성
            start = time.time()
            answer = self.rag.generate(
                query=sq.query,
                retrieved_docs=retrieved,
                user_context=None,
            )
            latency = (time.time() - start) * 1000
            latencies.append(latency)

            # 토큰 수 추정 (간단한 추정: 한글 1글자 = 약 1.5 토큰)
            input_tokens = len(sq.query) * 1.5 + sum(len(d["content"]) for d in retrieved) * 1.5
            output_tokens = len(answer) * 1.5
            total_tokens = int(input_tokens + output_tokens)
            token_counts.append(total_tokens)

            # 비용 계산
            cost = (
                input_tokens * self.MODEL_COSTS[self.model]["input"] +
                output_tokens * self.MODEL_COSTS[self.model]["output"]
            )
            costs.append(cost)

            # Answer Relevancy (LLM 평가)
            relevancy = self._evaluate_answer_relevancy(sq.query, answer)
            relevancy_scores.append(relevancy)

            # Faithfulness (LLM 평가)
            faithfulness = self._evaluate_faithfulness(answer, retrieved)
            faithfulness_scores.append(faithfulness)

        metrics = GenerationMetrics(
            answer_relevancy=sum(relevancy_scores) / len(relevancy_scores),
            faithfulness=sum(faithfulness_scores) / len(faithfulness_scores),
            avg_generation_latency_ms=sum(latencies) / len(latencies),
            avg_tokens_per_query=int(sum(token_counts) / len(token_counts)),
            avg_cost_per_query=sum(costs) / len(costs),
        )

        logger.info("  Generation 측정 완료")
        return metrics

    def _evaluate_answer_relevancy(self, query: str, answer: str) -> float:
        """답변 관련성 평가 (LLM as judge)"""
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
            logger.warning(f"  Answer Relevancy 평가 실패: {e}")
            return 0.5

    def _evaluate_faithfulness(self, answer: str, retrieved_docs: List[Dict]) -> float:
        """충실도 평가 (답변이 문서에 기반했는지)"""
        contexts = "\n\n".join([f"문서 {i+1}: {d['content'][:200]}" for i, d in enumerate(retrieved_docs[:3])])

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
            logger.warning(f"  Faithfulness 평가 실패: {e}")
            return 0.5

    def run_full_benchmark(
        self,
        num_docs: int = 100,
        queries_per_doc: int = 3,
        k_values: List[int] = [1, 3, 5, 10],
        generation_samples: int = 30,
    ) -> BenchmarkResult:
        """전체 벤치마크 실행"""
        from datetime import datetime

        logger.info("=" * 70)
        logger.info("RAG 시스템 종합 벤치마크 시작")
        logger.info("=" * 70)

        total_start = time.time()

        # 1. 문서 샘플링
        documents = self.sample_documents(num_docs)

        # 2. 합성 쿼리 생성
        queries = self.generate_synthetic_queries(documents, queries_per_doc)

        # 3. Retrieval 지표 측정
        retrieval_metrics, retrieval_results = self.measure_retrieval_metrics(queries, k_values)

        # 4. Generation 지표 측정
        generation_metrics = self.measure_generation_metrics(queries, generation_samples)

        # 5. 전체 지표 계산
        total_latency = (time.time() - total_start) * 1000
        total_cost = generation_metrics.avg_cost_per_query * generation_samples

        result = BenchmarkResult(
            timestamp=datetime.now().isoformat(),
            num_queries=len(queries),
            retrieval_metrics=retrieval_metrics,
            generation_metrics=generation_metrics,
            total_latency_ms=total_latency,
            total_cost=total_cost,
        )

        logger.info("=" * 70)
        logger.info("벤치마크 완료!")
        logger.info("=" * 70)

        return result, retrieval_results


# ============================================
# Main
# ============================================

def main():
    parser = argparse.ArgumentParser(description="RAG 시스템 종합 벤치마크")
    parser.add_argument("--model", type=str, default="gpt-4o-mini", help="LLM 모델")
    parser.add_argument("--num-docs", type=int, default=100, help="샘플링할 문서 수")
    parser.add_argument("--queries-per-doc", type=int, default=3, help="문서당 생성할 쿼리 수")
    parser.add_argument("--generation-samples", type=int, default=30, help="Generation 평가 샘플 수")
    parser.add_argument("--reranker", action="store_true", help="Reranker 사용")
    parser.add_argument("--output", type=str, default="src/generation/chat_bot/tests/results/benchmark_result.json", help="결과 저장 경로")

    args = parser.parse_args()

    # 벤치마크 실행
    benchmark = RAGBenchmark(model=args.model, use_reranker=args.reranker)
    result, retrieval_results = benchmark.run_full_benchmark(
        num_docs=args.num_docs,
        queries_per_doc=args.queries_per_doc,
        k_values=[1, 3, 5, 10],
        generation_samples=args.generation_samples,
    )

    # 결과 출력
    print("\n" + "=" * 70)
    print("📊 벤치마크 결과")
    print("=" * 70)

    print(f"\n총 쿼리 수: {result.num_queries}개")

    print("\n[Retrieval 성능]")
    r = result.retrieval_metrics
    print(f"  Recall@1:  {r.recall_at_1:.3f}")
    print(f"  Recall@3:  {r.recall_at_3:.3f}")
    print(f"  Recall@5:  {r.recall_at_5:.3f}")
    print(f"  Recall@10: {r.recall_at_10:.3f}")
    print(f"  Precision@1:  {r.precision_at_1:.3f}")
    print(f"  Precision@3:  {r.precision_at_3:.3f}")
    print(f"  Precision@5:  {r.precision_at_5:.3f}")
    print(f"  Precision@10: {r.precision_at_10:.3f}")
    print(f"  MRR: {r.mrr:.3f}")
    print(f"  평균 검색 시간: {r.avg_retrieval_latency_ms:.1f}ms")

    print("\n[Generation 품질]")
    g = result.generation_metrics
    print(f"  Answer Relevancy: {g.answer_relevancy:.3f}")
    print(f"  Faithfulness: {g.faithfulness:.3f}")
    print(f"  평균 생성 시간: {g.avg_generation_latency_ms:.1f}ms")
    print(f"  평균 토큰 사용: {g.avg_tokens_per_query}")
    print(f"  평균 비용: ${g.avg_cost_per_query:.4f}")

    print("\n[전체 성능]")
    print(f"  총 소요 시간: {result.total_latency_ms / 1000:.1f}초")
    print(f"  총 비용: ${result.total_cost:.4f}")

    print("\n" + "=" * 70)

    # 결과 저장
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump({
            "result": asdict(result),
            "retrieval_details": retrieval_results[:50],  # 처음 50개만 저장
        }, f, indent=2, ensure_ascii=False)

    print(f"\n결과 저장: {output_path}")


if __name__ == "__main__":
    main()
