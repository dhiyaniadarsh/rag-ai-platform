"""Retrieval-only benchmark for the Samarth AI manual index."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import settings  # noqa: E402

QUESTIONS_PATH = Path(__file__).with_name("questions.json")
RESULTS_DIR = Path(__file__).with_name("results")


def _normalized(value: Any) -> str:
    return " ".join(str(value or "").strip().replace("\\", "/").split()).casefold()


def _source_matches(actual: Any, expected: Any) -> bool:
    actual_value = _normalized(actual)
    expected_value = _normalized(expected)
    return bool(actual_value and expected_value) and (
        actual_value == expected_value
        or actual_value.rsplit("/", 1)[-1] == expected_value.rsplit("/", 1)[-1]
    )


def _page_or_section_matches(source: dict[str, Any], expected: Any) -> bool:
    target = _normalized(expected)
    if not target:
        return False

    for key in ("page", "page_start", "page_end", "section"):
        value = source.get(key)
        if value is None:
            continue
        if key == "section":
            if target == _normalized(value) or target in _normalized(value):
                return True
        elif target == _normalized(value):
            return True

    if source.get("page_start") is not None and source.get("page_end") is not None:
        try:
            page = float(expected)
            if float(source["page_start"]) <= page <= float(source["page_end"]):
                return True
        except (TypeError, ValueError):
            pass
    return False


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def calculate_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    evaluated = [row for row in rows if not row.get("skipped")]
    answerable = [row for row in evaluated if row["answerable"]]
    with_expected_source = [row for row in answerable if row.get("expected_source")]
    with_expected_location = [
        row for row in with_expected_source if row.get("expected_page_or_section")
    ]
    unanswerable = [row for row in evaluated if not row["answerable"]]

    source_hits = sum(row["source_hit"] for row in with_expected_source)
    location_hits = sum(row["location_hit"] for row in with_expected_location)
    false_no_answers = sum(not row["returned_context"] for row in answerable)
    wrong_unanswerable = sum(row["returned_context"] for row in unanswerable)
    latencies = [row["latency_ms"] for row in evaluated]

    return {
        "evaluated_count": len(evaluated),
        "skipped_count": len(rows) - len(evaluated),
        "answerable_count": len(answerable),
        "unanswerable_count": len(unanswerable),
        "hit_at_k": _rate(location_hits, len(with_expected_location)),
        "hit_at_k_count": location_hits,
        "hit_at_k_denominator": len(with_expected_location),
        "source_only_hit_rate": _rate(source_hits, len(with_expected_source)),
        "source_only_hit_count": source_hits,
        "source_only_hit_denominator": len(with_expected_source),
        "false_no_answer_rate": _rate(false_no_answers, len(answerable)),
        "false_no_answer_count": false_no_answers,
        "wrong_answer_rate_unanswerable": _rate(wrong_unanswerable, len(unanswerable)),
        "wrong_answer_count_unanswerable": wrong_unanswerable,
        "avg_retrieval_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
    }


def _load_questions(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as file:
        questions = json.load(file)
    if not isinstance(questions, list):
        raise ValueError("Question file must contain a JSON array.")

    for index, question in enumerate(questions, start=1):
        if not isinstance(question, dict):
            raise ValueError(f"Question {index} must be a JSON object.")
        for field in ("id", "question", "expected_source", "expected_page_or_section", "answerable"):
            if field not in question:
                raise ValueError(f"Question {index} is missing required field '{field}'.")
        if not isinstance(question["answerable"], bool):
            raise ValueError(f"Question {index} field 'answerable' must be true or false.")
    return questions


def run_evaluation(
    questions: list[dict[str, Any]],
    service: Any,
    *,
    top_k: int,
    fetch_k: int,
    mmr_lambda: float,
    min_relevance_score: float,
) -> list[dict[str, Any]]:
    rows = []
    for question in questions:
        row = {
            "id": question["id"],
            "question": question["question"],
            "expected_source": question["expected_source"],
            "expected_page_or_section": question["expected_page_or_section"],
            "answerable": question["answerable"],
        }
        if not str(question["question"]).strip():
            row.update({"skipped": True, "skip_reason": "question is blank"})
            rows.append(row)
            continue

        started = time.perf_counter()
        result = service.retrieve_context(
            question["question"],
            top_k=top_k,
            fetch_k=fetch_k,
            lambda_mult=mmr_lambda,
            min_score=min_relevance_score,
        )
        latency_ms = (time.perf_counter() - started) * 1000
        sources = result.sources or []
        expected_source = question["expected_source"]
        expected_location = question["expected_page_or_section"]
        source_matches = [
            source for source in sources if _source_matches(source.get("source"), expected_source)
        ]
        row.update(
            {
                "skipped": False,
                "latency_ms": round(latency_ms, 2),
                "returned_context": bool(result.context.strip() or sources),
                "source_hit": bool(expected_source and source_matches),
                "location_hit": bool(
                    expected_source
                    and expected_location
                    and any(_page_or_section_matches(source, expected_location) for source in source_matches)
                ),
                "retrieved_sources": sources,
            }
        )
        rows.append(row)
        print(f"Evaluated {question['id']}: {latency_ms:.0f} ms")
    return rows


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the retrieval-only Samarth AI benchmark.")
    parser.add_argument("--questions", type=Path, default=QUESTIONS_PATH, help="JSON benchmark file")
    hybrid_group = parser.add_mutually_exclusive_group()
    hybrid_group.add_argument("--hybrid", dest="hybrid_enabled", action="store_true")
    hybrid_group.add_argument("--no-hybrid", dest="hybrid_enabled", action="store_false")
    parser.set_defaults(hybrid_enabled=None)
    parser.add_argument("--top-k", "--TOP_K", dest="top_k", type=int, default=settings.TOP_K)
    parser.add_argument("--fetch-k", "--FETCH_K", dest="fetch_k", type=int, default=settings.FETCH_K)
    parser.add_argument(
        "--mmr-lambda", "--MMR_LAMBDA", dest="mmr_lambda", type=float, default=settings.MMR_LAMBDA
    )
    parser.add_argument(
        "--min-relevance-score", "--MIN_RELEVANCE_SCORE", dest="min_relevance_score",
        type=float, default=settings.MIN_RELEVANCE_SCORE,
    )
    return parser


def _print_summary(metrics: dict[str, Any]) -> None:
    values = [
        ("Evaluated questions", f"{metrics['evaluated_count']} (skipped {metrics['skipped_count']})"),
        ("Hit@k (source + page/section)", f"{metrics['hit_at_k']} ({metrics['hit_at_k_count']}/{metrics['hit_at_k_denominator']})"),
        ("Source-only hit rate", f"{metrics['source_only_hit_rate']} ({metrics['source_only_hit_count']}/{metrics['source_only_hit_denominator']})"),
        ("False no-answer rate", f"{metrics['false_no_answer_rate']} ({metrics['false_no_answer_count']}/{metrics['answerable_count']})"),
        ("Wrong-answer proxy, unanswerable", f"{metrics['wrong_answer_rate_unanswerable']} ({metrics['wrong_answer_count_unanswerable']}/{metrics['unanswerable_count']})"),
        ("Avg retrieval latency (ms)", str(metrics["avg_retrieval_latency_ms"])),
    ]
    width = max(len(label) for label, _ in values)
    print("\nMetric".ljust(width + 2) + "Value")
    print("-" * (width + 2 + 24))
    for label, value in values:
        print(f"{label.ljust(width + 2)}{value}")


def main() -> None:
    args = _parser().parse_args()
    if args.top_k < 1 or args.fetch_k < 1:
        raise SystemExit("TOP_K and FETCH_K must be at least 1.")
    if not 0.0 <= args.mmr_lambda <= 1.0:
        raise SystemExit("MMR_LAMBDA must be between 0 and 1.")

    questions = _load_questions(args.questions)
    active_questions = [q for q in questions if str(q["question"]).strip()]
    if not active_questions:
        raise SystemExit(f"No non-empty questions in {args.questions}; fill the template first.")

    if args.hybrid_enabled is not None:
        settings.HYBRID_RETRIEVAL_ENABLED = args.hybrid_enabled

    # Import only when running an actual evaluation so --help and the metric
    # helpers remain usable without the Ollama client installed.
    from app.services.retrieval_service import RetrievalService

    service = RetrievalService()
    rows = run_evaluation(
        questions,
        service,
        top_k=args.top_k,
        fetch_k=args.fetch_k,
        mmr_lambda=args.mmr_lambda,
        min_relevance_score=args.min_relevance_score,
    )
    metrics = calculate_metrics(rows)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output_path = RESULTS_DIR / f"{timestamp}.json"
    payload = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "settings": {
            "top_k": args.top_k,
            "fetch_k": args.fetch_k,
            "mmr_lambda": args.mmr_lambda,
            "min_relevance_score": args.min_relevance_score,
            "context_score_margin": settings.CONTEXT_SCORE_MARGIN,
            "hybrid_enabled": settings.HYBRID_RETRIEVAL_ENABLED,
        },
        "metrics": metrics,
        "results": rows,
    }
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    _print_summary(metrics)
    print(f"\nResults saved to {output_path}")


if __name__ == "__main__":
    main()
