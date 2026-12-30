"""Evaluation harness for Text-to-SQL intent routing, safety, and execution accuracy."""

from __future__ import annotations

import json
import pathlib
import time

from src.copilot import ask_copilot
from src.seed_data import DEFAULT_DB_PATH, seed_warehouse

EVAL_FILE = pathlib.Path(__file__).resolve().parent / "benchmark_questions.json"
REPORT_FILE = pathlib.Path(__file__).resolve().parent / "latest_report.json"


def run_benchmark(db_path: pathlib.Path = DEFAULT_DB_PATH) -> dict:
    if not db_path.exists():
        seed_warehouse(db_path)

    questions = json.loads(EVAL_FILE.read_text(encoding="utf-8"))
    results = []
    intent_hits = 0
    exec_hits = 0
    total_ms = 0.0

    for item in questions:
        t0 = time.perf_counter()
        resp = ask_copilot(item["question"], db_path=db_path, use_llm=False)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        total_ms += elapsed_ms

        intent_ok = resp.plan.intent == item["expected_intent"]
        exec_ok = resp.error is None and len(resp.rows) >= item["min_rows"]
        intent_hits += int(intent_ok)
        exec_hits += int(exec_ok)

        results.append(
            {
                "id": item["id"],
                "question": item["question"],
                "expected_intent": item["expected_intent"],
                "actual_intent": resp.plan.intent,
                "intent_ok": intent_ok,
                "rows": len(resp.rows),
                "exec_ok": exec_ok,
                "latency_ms": round(elapsed_ms, 2),
                "error": resp.error,
            }
        )

    total = len(questions)
    summary = {
        "total_questions": total,
        "intent_accuracy_pct": round(100.0 * intent_hits / total, 2),
        "execution_accuracy_pct": round(100.0 * exec_hits / total, 2),
        "avg_latency_ms": round(total_ms / total, 2),
        "results": results,
    }
    REPORT_FILE.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    report = run_benchmark()
    print(
        f"Benchmark complete: {report['total_questions']} questions | "
        f"Intent Accuracy: {report['intent_accuracy_pct']}% | "
        f"Execution Accuracy: {report['execution_accuracy_pct']}% | "
        f"Avg Latency: {report['avg_latency_ms']} ms"
    )
    if report["execution_accuracy_pct"] < 100.0 or report["intent_accuracy_pct"] < 100.0:
        raise SystemExit(1)
