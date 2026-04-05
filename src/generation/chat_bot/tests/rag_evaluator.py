"""
RAG 시스템 평가 스크립트

기능:
1. 테스트 케이스 실행
2. 태스크/인텐트 분류 정확도 평가
3. 답변 품질 평가 (키워드 포함 여부)
4. 응답 시간 측정
5. 비용 추정 (토큰 사용량)
6. 다중 모델 비교 지원

사용법:
    python -m tests.rag_evaluator --model gpt-4o
    python -m tests.rag_evaluator --model gpt-3.5-turbo --compare
"""

import argparse
import json
import time
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
import sys

# 상위 디렉토리 추가
sys.path.insert(0, str(Path(__file__).parent.parent))

from rag.chain import SmallBizRAG
from rag.prompts import UserContext
from tests.test_cases import ALL_TEST_CASES, TestCase


@dataclass
class EvaluationResult:
    """평가 결과 데이터 클래스"""
    test_id: str
    query: str

    # 분류 결과
    predicted_task: str
    predicted_intent: str
    expected_task: str
    expected_intent: str

    # 정확도
    task_correct: bool
    intent_correct: bool

    # 답변 품질
    answer: str
    answer_length: int
    keywords_found: List[str]
    keywords_missing: List[str]
    keyword_coverage: float  # 0.0 ~ 1.0

    # 성능 메트릭
    latency_ms: float
    input_tokens: int
    output_tokens: int
    total_tokens: int

    # 검색 결과
    num_docs_retrieved: int
    sources: List[Dict[str, Any]]


@dataclass
class ModelComparisonResult:
    """모델 비교 결과"""
    model_name: str
    total_cases: int

    # 정확도
    task_accuracy: float
    intent_accuracy: float
    avg_keyword_coverage: float

    # 성능
    avg_latency_ms: float
    total_tokens: int
    estimated_cost_usd: float

    # 상세 결과
    results: List[EvaluationResult]


class RAGEvaluator:
    """RAG 시스템 평가기"""

    # 모델별 비용 (USD per 1K tokens)
    MODEL_COSTS = {
        "gpt-4o": {"input": 0.005, "output": 0.015},
        "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
        "gpt-3.5-turbo": {"input": 0.0005, "output": 0.0015},
        "claude-3-5-sonnet-20241022": {"input": 0.003, "output": 0.015},
        "claude-3-5-haiku-20241022": {"input": 0.001, "output": 0.005},
    }

    def __init__(self, model_name: str = "gpt-4o", use_reranker: bool = False):
        self.model_name = model_name
        self.use_reranker = use_reranker

        # RAG 초기화 (환경변수 LLM_MODEL 설정)
        import os
        os.environ["LLM_MODEL"] = model_name

        print(f"RAG 초기화 중... (모델: {model_name})")
        self.rag = SmallBizRAG(use_reranker=use_reranker)
        print("초기화 완료\n")

    def evaluate_single_case(self, test_case: TestCase) -> EvaluationResult:
        """단일 테스트 케이스 평가"""

        # UserContext 생성
        user_context = None
        if test_case.user_context:
            user_context = UserContext(**test_case.user_context)

        # 실행 시간 측정
        start_time = time.time()

        # RAG 실행
        result = self.rag.query(
            question=test_case.query,
            k=5,
            user_context=user_context,
        )

        latency_ms = (time.time() - start_time) * 1000

        # 분류 정확도
        predicted_task = result.get("task", "")
        predicted_intent = result.get("intent", "")
        task_correct = (predicted_task == test_case.expected_task)
        intent_correct = (predicted_intent == test_case.expected_intent)

        # 답변 품질 평가
        answer = result.get("answer", "")
        keywords_found = []
        keywords_missing = []

        if test_case.expected_keywords:
            for kw in test_case.expected_keywords:
                if kw.lower() in answer.lower():
                    keywords_found.append(kw)
                else:
                    keywords_missing.append(kw)

        keyword_coverage = (
            len(keywords_found) / len(test_case.expected_keywords)
            if test_case.expected_keywords else 1.0
        )

        # 토큰 추정 (간단한 추정: 한글 1자 ≈ 2토큰, 영문 1단어 ≈ 1.3토큰)
        input_tokens = self._estimate_tokens(test_case.query)
        output_tokens = self._estimate_tokens(answer)
        total_tokens = input_tokens + output_tokens

        return EvaluationResult(
            test_id=test_case.id,
            query=test_case.query,
            predicted_task=predicted_task,
            predicted_intent=predicted_intent,
            expected_task=test_case.expected_task,
            expected_intent=test_case.expected_intent,
            task_correct=task_correct,
            intent_correct=intent_correct,
            answer=answer,
            answer_length=len(answer),
            keywords_found=keywords_found,
            keywords_missing=keywords_missing,
            keyword_coverage=keyword_coverage,
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            num_docs_retrieved=len(result.get("sources", [])),
            sources=result.get("sources", []),
        )

    def _estimate_tokens(self, text: str) -> int:
        """토큰 수 추정 (간단한 휴리스틱)"""
        # 한글: 1자 ≈ 2토큰, 영문: 1단어 ≈ 1.3토큰
        korean_chars = sum(1 for c in text if '\uac00' <= c <= '\ud7a3')
        english_words = len([w for w in text.split() if any('a' <= c.lower() <= 'z' for c in w)])
        other_chars = len(text) - korean_chars

        return int(korean_chars * 2 + english_words * 1.3 + other_chars * 0.5)

    def evaluate_all(self, test_cases: List[TestCase] = None) -> ModelComparisonResult:
        """모든 테스트 케이스 평가"""

        if test_cases is None:
            test_cases = ALL_TEST_CASES

        print(f"총 {len(test_cases)}개 테스트 케이스 실행 중...\n")

        results = []
        for i, tc in enumerate(test_cases, 1):
            print(f"[{i}/{len(test_cases)}] {tc.id}: {tc.query[:50]}...")

            try:
                result = self.evaluate_single_case(tc)
                results.append(result)

                # 실시간 피드백
                status = "✓" if result.task_correct and result.intent_correct else "✗"
                print(f"  {status} Task: {result.predicted_task}, Intent: {result.predicted_intent}, "
                      f"Latency: {result.latency_ms:.0f}ms, Coverage: {result.keyword_coverage:.1%}")

            except Exception as e:
                print(f"  ✗ ERROR: {str(e)}")
                continue

        # 집계
        total_cases = len(results)
        task_correct = sum(1 for r in results if r.task_correct)
        intent_correct = sum(1 for r in results if r.intent_correct)
        avg_keyword_coverage = sum(r.keyword_coverage for r in results) / total_cases if total_cases > 0 else 0
        avg_latency = sum(r.latency_ms for r in results) / total_cases if total_cases > 0 else 0
        total_tokens = sum(r.total_tokens for r in results)

        # 비용 추정
        cost_info = self.MODEL_COSTS.get(self.model_name, {"input": 0.001, "output": 0.002})
        total_input_tokens = sum(r.input_tokens for r in results)
        total_output_tokens = sum(r.output_tokens for r in results)
        estimated_cost = (
            (total_input_tokens / 1000) * cost_info["input"] +
            (total_output_tokens / 1000) * cost_info["output"]
        )

        return ModelComparisonResult(
            model_name=self.model_name,
            total_cases=total_cases,
            task_accuracy=task_correct / total_cases if total_cases > 0 else 0,
            intent_accuracy=intent_correct / total_cases if total_cases > 0 else 0,
            avg_keyword_coverage=avg_keyword_coverage,
            avg_latency_ms=avg_latency,
            total_tokens=total_tokens,
            estimated_cost_usd=estimated_cost,
            results=results,
        )

    def print_summary(self, comparison: ModelComparisonResult):
        """결과 요약 출력"""
        print("\n" + "=" * 70)
        print(f"평가 결과 요약: {comparison.model_name}")
        print("=" * 70)
        print(f"총 테스트 케이스: {comparison.total_cases}개")
        print(f"\n정확도:")
        print(f"  - Task 분류: {comparison.task_accuracy:.1%}")
        print(f"  - Intent 분류: {comparison.intent_accuracy:.1%}")
        print(f"  - 키워드 커버리지: {comparison.avg_keyword_coverage:.1%}")
        print(f"\n성능:")
        print(f"  - 평균 응답 시간: {comparison.avg_latency_ms:.0f}ms")
        print(f"  - 총 토큰 사용: {comparison.total_tokens:,} tokens")
        print(f"  - 예상 비용: ${comparison.estimated_cost_usd:.4f} USD")
        print("=" * 70)

    def export_results(self, comparison: ModelComparisonResult, output_path: Path):
        """결과를 JSON 파일로 저장"""
        output_data = {
            "model_name": comparison.model_name,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "summary": {
                "total_cases": comparison.total_cases,
                "task_accuracy": comparison.task_accuracy,
                "intent_accuracy": comparison.intent_accuracy,
                "avg_keyword_coverage": comparison.avg_keyword_coverage,
                "avg_latency_ms": comparison.avg_latency_ms,
                "total_tokens": comparison.total_tokens,
                "estimated_cost_usd": comparison.estimated_cost_usd,
            },
            "results": [asdict(r) for r in comparison.results],
        }

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)

        print(f"\n결과 저장 완료: {output_path}")


def compare_models(models: List[str], test_cases: List[TestCase] = None):
    """여러 모델 비교"""

    if test_cases is None:
        test_cases = ALL_TEST_CASES

    comparisons = []

    for model in models:
        print(f"\n{'='*70}")
        print(f"모델 평가: {model}")
        print(f"{'='*70}")

        evaluator = RAGEvaluator(model_name=model)
        comparison = evaluator.evaluate_all(test_cases)
        evaluator.print_summary(comparison)

        comparisons.append(comparison)

        # 결과 저장
        output_dir = Path(__file__).parent / "results"
        output_dir.mkdir(exist_ok=True)

        timestamp = time.strftime("%Y%m%d_%H%M%S")
        output_file = output_dir / f"{model}_{timestamp}.json"
        evaluator.export_results(comparison, output_file)

    # 비교 요약
    print("\n" + "=" * 70)
    print("모델 비교 요약")
    print("=" * 70)
    print(f"{'Model':<30} {'Task Acc':<12} {'Intent Acc':<12} {'Keyword Cov':<12} {'Latency':<12} {'Cost':<12}")
    print("-" * 70)

    for c in comparisons:
        print(f"{c.model_name:<30} {c.task_accuracy:<12.1%} {c.intent_accuracy:<12.1%} "
              f"{c.avg_keyword_coverage:<12.1%} {c.avg_latency_ms:<12.0f} ${c.estimated_cost_usd:<11.4f}")

    print("=" * 70)


def main():
    parser = argparse.ArgumentParser(description="RAG 시스템 평가")
    parser.add_argument("--model", type=str, default="gpt-4o",
                       help="평가할 모델 (gpt-4o, gpt-3.5-turbo, claude-3-5-sonnet-20241022 등)")
    parser.add_argument("--compare", action="store_true",
                       help="여러 모델 비교 모드")
    parser.add_argument("--reranker", action="store_true",
                       help="Reranker 사용")
    parser.add_argument("--category", type=str, default=None,
                       help="특정 카테고리만 테스트 (recommend, strategy, trend 등)")

    args = parser.parse_args()

    # 테스트 케이스 필터링
    test_cases = ALL_TEST_CASES
    if args.category:
        from tests.test_cases import get_test_cases_by_category
        test_cases = get_test_cases_by_category(args.category)
        print(f"카테고리 필터: {args.category} ({len(test_cases)}개 케이스)")

    if args.compare:
        # 여러 모델 비교
        models = [
            "gpt-4o",
            "gpt-4o-mini",
            "gpt-3.5-turbo",
        ]
        compare_models(models, test_cases)
    else:
        # 단일 모델 평가
        evaluator = RAGEvaluator(model_name=args.model, use_reranker=args.reranker)
        comparison = evaluator.evaluate_all(test_cases)
        evaluator.print_summary(comparison)

        # 결과 저장
        output_dir = Path(__file__).parent / "results"
        output_dir.mkdir(exist_ok=True)

        timestamp = time.strftime("%Y%m%d_%H%M%S")
        output_file = output_dir / f"{args.model}_{timestamp}.json"
        evaluator.export_results(comparison, output_file)


if __name__ == "__main__":
    main()
