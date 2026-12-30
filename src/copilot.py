"""End-to-end BI Copilot orchestrator: NL -> SQL -> Guard -> Execute -> Memo."""

from __future__ import annotations

import pathlib
import sqlite3
from dataclasses import dataclass
from typing import Any

from src.seed_data import DEFAULT_DB_PATH, seed_warehouse
from src.semantic_engine import QueryPlan, plan_query
from src.sql_guard import validate_sql


@dataclass(frozen=True)
class CopilotResponse:
    question: str
    plan: QueryPlan
    sanitized_sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    executive_memo: str
    error: str | None = None


def _ensure_db(db_path: pathlib.Path) -> None:
    if not db_path.exists():
        seed_warehouse(db_path)


def _format_num(val: Any) -> str:
    if isinstance(val, (int, float)):
        if abs(val) >= 1000:
            return f"{val:,.2f}"
        return f"{val:.2f}" if isinstance(val, float) else str(val)
    return str(val)


def build_executive_memo(plan: QueryPlan, columns: list[str], rows: list[dict[str, Any]]) -> str:
    """Synthesize a concise McKinsey/BA-style executive readout from query results."""
    if not rows:
        return "**Headline:** No matching records were returned for this query. Try broadening the filter or date range."

    first = rows[0]
    if plan.intent == "west_q3_margin_drop":
        q3 = next((r for r in rows if r.get("quarter") == "2026-Q3"), first)
        other = [r for r in rows if r.get("quarter") != "2026-Q3"]
        avg_other_margin = sum(r["gross_margin_pct"] for r in other) / len(other) if other else q3["gross_margin_pct"]
        gap = avg_other_margin - q3["gross_margin_pct"]
        return (
            f"**Headline:** West region gross margin dipped to **{q3['gross_margin_pct']:.2f}%** in 2026-Q3 "
            f"(**{gap:.2f} pp** below its other-quarter average of {avg_other_margin:.2f}%).\n\n"
            f"- **Primary Driver:** Average discounting spiked to **{q3['avg_discount_pct']:.2f}%** vs. the 14% West target cap.\n"
            f"- **Recommended Action:** Reinstate deal-desk approval for West discounts above 14% and audit Q3 renewal concessions."
        )

    if plan.intent == "executive_kpis":
        return (
            f"**Headline:** Total warehouse revenue stands at **${_format_num(first['total_net_revenue'])}** "
            f"with **{_format_num(first['overall_margin_pct'])}%** gross margin across "
            f"**{first['total_orders']}** orders and **{first['ordering_customers']}** ordering customers.\n\n"
            f"- **Average Order Value:** ${_format_num(first['avg_order_value'])}\n"
            f"- **Next Check:** Drill into regional margin variance and churn reasons to pinpoint upside."
        )

    y_col = plan.y_col if plan.y_col in columns else next(
        (c for c in columns if isinstance(first.get(c), (int, float))), None
    )
    x_col = plan.x_col if plan.x_col in columns else columns[0]

    if y_col:
        ranked = sorted(rows, key=lambda r: float(r[y_col] or 0), reverse=True)
        top, low = ranked[0], ranked[-1]
        return (
            f"**Headline:** **{top[x_col]}** leads on `{y_col}` at **{_format_num(top[y_col])}** "
            f"(across {len(rows)} returned group(s)).\n\n"
            f"- **Range:** Highest `{top[x_col]}` ({_format_num(top[y_col])}) vs. lowest `{low[x_col]}` ({_format_num(low[y_col])}).\n"
            f"- **Analytical Note:** {plan.explanation}"
        )

    return f"**Headline:** Returned **{len(rows)}** row(s) matching your question.\n\n- **Note:** {plan.explanation}"


def ask_copilot(
    question: str,
    db_path: pathlib.Path = DEFAULT_DB_PATH,
    use_llm: bool = False,
) -> CopilotResponse:
    """Execute the full safe Text-to-SQL pipeline for a business question."""
    _ensure_db(db_path)
    plan = plan_query(question, use_llm=use_llm)
    check = validate_sql(plan.sql)
    if not check.is_valid:
        return CopilotResponse(
            question=question,
            plan=plan,
            sanitized_sql="",
            columns=[],
            rows=[],
            executive_memo="Query blocked by read-only SQL guardrails.",
            error=check.error,
        )

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(check.sanitized_sql)
        fetched = cur.fetchall()
        columns = [desc[0] for desc in cur.description] if cur.description else []
        rows = [dict(r) for r in fetched]
        memo = build_executive_memo(plan, columns, rows)
        return CopilotResponse(
            question=question,
            plan=plan,
            sanitized_sql=check.sanitized_sql,
            columns=columns,
            rows=rows,
            executive_memo=memo,
        )
    except sqlite3.Error as exc:
        return CopilotResponse(
            question=question,
            plan=plan,
            sanitized_sql=check.sanitized_sql,
            columns=[],
            rows=[],
            executive_memo="Execution failed — inspect the generated SQL and retry.",
            error=str(exc),
        )
    finally:
        conn.close()
