"""Semantic layer & dual-mode Text-to-SQL planner (offline + optional LLM API)."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass

SCHEMA_DESCRIPTION = """
Tables in SQLite warehouse:
- dim_regions(region_id, region_name, geo_cluster, regional_director, target_discount_cap)
- dim_products(product_id, product_name, category, product_type, list_price, unit_cost)
- dim_customers(customer_id, company_name, segment, industry, acquisition_channel, region_id, signup_date)
- fct_orders(order_id, order_date, year_month, quarter, customer_id, product_id, region_id, quantity, list_amount, discount_pct, net_revenue, cogs, gross_profit)
- fct_subscriptions(subscription_id, customer_id, region_id, plan_tier, start_date, end_date, status, mrr, churn_reason)
""".strip()


@dataclass(frozen=True)
class QueryPlan:
    intent: str
    sql: str
    chart_type: str  # "bar" | "line" | "table" | "waterfall"
    x_col: str | None
    y_col: str | None
    explanation: str
    source: str  # "semantic-planner" | "llm"


# Ordered intent rules matching common Business Analyst & Executive questions.
INTENT_PATTERNS: list[tuple[str, tuple[str, ...], str, str, str | None, str | None, str]] = [
    (
        "west_q3_margin_drop",
        ("west", "margin", "q3"),
        """
        SELECT r.region_name,
               o.quarter,
               ROUND(SUM(o.net_revenue), 2) AS net_revenue,
               ROUND(SUM(o.gross_profit), 2) AS gross_profit,
               ROUND(100.0 * SUM(o.gross_profit) / NULLIF(SUM(o.net_revenue), 0), 2) AS gross_margin_pct,
               ROUND(100.0 * AVG(o.discount_pct), 2) AS avg_discount_pct
        FROM fct_orders o
        JOIN dim_regions r ON o.region_id = r.region_id
        WHERE r.region_name = 'West'
        GROUP BY r.region_name, o.quarter
        ORDER BY o.quarter
        """.strip(),
        "line",
        "quarter",
        "gross_margin_pct",
        "Checks West region gross margin and average discount by quarter to diagnose Q3 margin compression.",
    ),
    (
        "regional_margin_discount",
        ("discount", "margin", "region"),
        """
        SELECT r.region_name,
               COUNT(DISTINCT o.order_id) AS orders,
               ROUND(SUM(o.net_revenue), 2) AS net_revenue,
               ROUND(100.0 * SUM(o.gross_profit) / NULLIF(SUM(o.net_revenue), 0), 2) AS gross_margin_pct,
               ROUND(100.0 * AVG(o.discount_pct), 2) AS avg_discount_pct,
               ROUND(100.0 * r.target_discount_cap, 2) AS discount_cap_pct
        FROM fct_orders o
        JOIN dim_regions r ON o.region_id = r.region_id
        GROUP BY r.region_name, r.target_discount_cap
        ORDER BY gross_margin_pct ASC
        """.strip(),
        "bar",
        "region_name",
        "gross_margin_pct",
        "Compares regional gross margin against average discount and target discount cap.",
    ),
    (
        "revenue_by_region",
        ("revenue", "region"),
        """
        SELECT r.region_name,
               r.geo_cluster,
               COUNT(DISTINCT o.customer_id) AS customers,
               COUNT(o.order_id) AS orders,
               ROUND(SUM(o.net_revenue), 2) AS net_revenue,
               ROUND(SUM(o.gross_profit), 2) AS gross_profit,
               ROUND(100.0 * SUM(o.gross_profit) / NULLIF(SUM(o.net_revenue), 0), 2) AS gross_margin_pct
        FROM fct_orders o
        JOIN dim_regions r ON o.region_id = r.region_id
        GROUP BY r.region_name, r.geo_cluster
        ORDER BY net_revenue DESC
        """.strip(),
        "bar",
        "region_name",
        "net_revenue",
        "Aggregates net revenue, gross profit, and margin across geographic regions.",
    ),
    (
        "monthly_revenue_trend",
        ("month", "trend"),
        """
        SELECT year_month,
               COUNT(order_id) AS orders,
               ROUND(SUM(net_revenue), 2) AS net_revenue,
               ROUND(SUM(gross_profit), 2) AS gross_profit,
               ROUND(100.0 * SUM(gross_profit) / NULLIF(SUM(net_revenue), 0), 2) AS gross_margin_pct
        FROM fct_orders
        GROUP BY year_month
        ORDER BY year_month
        """.strip(),
        "line",
        "year_month",
        "net_revenue",
        "Tracks monthly net revenue, order volume, and gross margin trend over time.",
    ),
    (
        "quarterly_revenue_trend",
        ("quarter", "trend"),
        """
        SELECT quarter,
               COUNT(order_id) AS orders,
               ROUND(SUM(net_revenue), 2) AS net_revenue,
               ROUND(SUM(gross_profit), 2) AS gross_profit,
               ROUND(100.0 * AVG(discount_pct), 2) AS avg_discount_pct,
               ROUND(100.0 * SUM(gross_profit) / NULLIF(SUM(net_revenue), 0), 2) AS gross_margin_pct
        FROM fct_orders
        GROUP BY quarter
        ORDER BY quarter
        """.strip(),
        "line",
        "quarter",
        "net_revenue",
        "Summarizes quarterly net revenue, profit, margin, and discounting.",
    ),
    (
        "top_products",
        ("top", "product"),
        """
        SELECT p.product_name,
               p.category,
               SUM(o.quantity) AS units_sold,
               ROUND(SUM(o.net_revenue), 2) AS net_revenue,
               ROUND(SUM(o.gross_profit), 2) AS gross_profit,
               ROUND(100.0 * SUM(o.gross_profit) / NULLIF(SUM(o.net_revenue), 0), 2) AS gross_margin_pct
        FROM fct_orders o
        JOIN dim_products p ON o.product_id = p.product_id
        GROUP BY p.product_name, p.category
        ORDER BY net_revenue DESC
        LIMIT 10
        """.strip(),
        "bar",
        "product_name",
        "net_revenue",
        "Ranks products by net revenue with units sold and gross margin.",
    ),
    (
        "revenue_by_category",
        ("category",),
        """
        SELECT p.category,
               SUM(o.quantity) AS units_sold,
               ROUND(SUM(o.net_revenue), 2) AS net_revenue,
               ROUND(SUM(o.gross_profit), 2) AS gross_profit,
               ROUND(100.0 * SUM(o.gross_profit) / NULLIF(SUM(o.net_revenue), 0), 2) AS gross_margin_pct
        FROM fct_orders o
        JOIN dim_products p ON o.product_id = p.product_id
        GROUP BY p.category
        ORDER BY net_revenue DESC
        """.strip(),
        "bar",
        "category",
        "net_revenue",
        "Breaks down net revenue and profitability by product category.",
    ),
    (
        "churn_by_reason",
        ("churn", "reason"),
        """
        SELECT COALESCE(churn_reason, 'Unknown') AS churn_reason,
               COUNT(*) AS churned_accounts,
               ROUND(SUM(mrr), 2) AS lost_mrr,
               ROUND(SUM(mrr) * 12, 2) AS lost_arr
        FROM fct_subscriptions
        WHERE status = 'Churned'
        GROUP BY churn_reason
        ORDER BY lost_mrr DESC
        """.strip(),
        "bar",
        "churn_reason",
        "lost_mrr",
        "Quantifies churned accounts and lost MRR/ARR by primary churn reason.",
    ),
    (
        "churn_by_region",
        ("churn", "region"),
        """
        SELECT r.region_name,
               COUNT(*) AS total_accounts,
               SUM(CASE WHEN s.status = 'Churned' THEN 1 ELSE 0 END) AS churned_accounts,
               ROUND(100.0 * SUM(CASE WHEN s.status = 'Churned' THEN 1 ELSE 0 END) / COUNT(*), 2) AS churn_rate_pct,
               ROUND(SUM(CASE WHEN s.status = 'Churned' THEN s.mrr ELSE 0 END), 2) AS lost_mrr
        FROM fct_subscriptions s
        JOIN dim_regions r ON s.region_id = r.region_id
        GROUP BY r.region_name
        ORDER BY churn_rate_pct DESC
        """.strip(),
        "bar",
        "region_name",
        "churn_rate_pct",
        "Compares account churn rate and lost MRR across regions.",
    ),
    (
        "churn_by_segment",
        ("churn", "segment"),
        """
        SELECT c.segment,
               COUNT(*) AS total_accounts,
               SUM(CASE WHEN s.status = 'Churned' THEN 1 ELSE 0 END) AS churned_accounts,
               ROUND(100.0 * SUM(CASE WHEN s.status = 'Churned' THEN 1 ELSE 0 END) / COUNT(*), 2) AS churn_rate_pct,
               ROUND(SUM(CASE WHEN s.status = 'Churned' THEN s.mrr ELSE 0 END), 2) AS lost_mrr
        FROM fct_subscriptions s
        JOIN dim_customers c ON s.customer_id = c.customer_id
        GROUP BY c.segment
        ORDER BY churn_rate_pct DESC
        """.strip(),
        "bar",
        "segment",
        "churn_rate_pct",
        "Analyzes churn rate and MRR loss by customer segment.",
    ),
    (
        "mrr_by_tier",
        ("mrr", "tier"),
        """
        SELECT plan_tier,
               COUNT(*) AS active_accounts,
               ROUND(SUM(mrr), 2) AS active_mrr,
               ROUND(SUM(mrr) * 12, 2) AS active_arr,
               ROUND(AVG(mrr), 2) AS arpu
        FROM fct_subscriptions
        WHERE status = 'Active'
        GROUP BY plan_tier
        ORDER BY active_mrr DESC
        """.strip(),
        "bar",
        "plan_tier",
        "active_mrr",
        "Computes active MRR, ARR, and ARPU across subscription plan tiers.",
    ),
    (
        "mrr_by_region",
        ("mrr", "region"),
        """
        SELECT r.region_name,
               COUNT(*) AS active_accounts,
               ROUND(SUM(s.mrr), 2) AS active_mrr,
               ROUND(AVG(s.mrr), 2) AS arpu
        FROM fct_subscriptions s
        JOIN dim_regions r ON s.region_id = r.region_id
        WHERE s.status = 'Active'
        GROUP BY r.region_name
        ORDER BY active_mrr DESC
        """.strip(),
        "bar",
        "region_name",
        "active_mrr",
        "Calculates active MRR and ARPU per region.",
    ),
    (
        "revenue_by_segment",
        ("segment",),
        """
        SELECT c.segment,
               COUNT(DISTINCT c.customer_id) AS customers,
               COUNT(o.order_id) AS orders,
               ROUND(SUM(o.net_revenue), 2) AS net_revenue,
               ROUND(AVG(o.net_revenue), 2) AS avg_order_value,
               ROUND(100.0 * SUM(o.gross_profit) / NULLIF(SUM(o.net_revenue), 0), 2) AS gross_margin_pct
        FROM fct_orders o
        JOIN dim_customers c ON o.customer_id = c.customer_id
        GROUP BY c.segment
        ORDER BY net_revenue DESC
        """.strip(),
        "bar",
        "segment",
        "net_revenue",
        "Evaluates revenue, AOV, and gross margin by customer segment.",
    ),
    (
        "revenue_by_channel",
        ("channel",),
        """
        SELECT c.acquisition_channel,
               COUNT(DISTINCT c.customer_id) AS customers,
               ROUND(SUM(o.net_revenue), 2) AS net_revenue,
               ROUND(SUM(o.net_revenue) / COUNT(DISTINCT c.customer_id), 2) AS rev_per_customer,
               ROUND(100.0 * AVG(o.discount_pct), 2) AS avg_discount_pct
        FROM fct_orders o
        JOIN dim_customers c ON o.customer_id = c.customer_id
        GROUP BY c.acquisition_channel
        ORDER BY net_revenue DESC
        """.strip(),
        "bar",
        "acquisition_channel",
        "net_revenue",
        "Assesses acquisition channel performance on revenue and discount efficiency.",
    ),
    (
        "revenue_by_industry",
        ("industry",),
        """
        SELECT c.industry,
               COUNT(DISTINCT c.customer_id) AS customers,
               ROUND(SUM(o.net_revenue), 2) AS net_revenue,
               ROUND(SUM(o.gross_profit), 2) AS gross_profit,
               ROUND(100.0 * SUM(o.gross_profit) / NULLIF(SUM(o.net_revenue), 0), 2) AS gross_margin_pct
        FROM fct_orders o
        JOIN dim_customers c ON o.customer_id = c.customer_id
        GROUP BY c.industry
        ORDER BY net_revenue DESC
        """.strip(),
        "bar",
        "industry",
        "net_revenue",
        "Shows revenue and margin distribution across customer industries.",
    ),
    (
        "top_customers",
        ("top", "customer"),
        """
        SELECT c.company_name,
               c.segment,
               c.industry,
               COUNT(o.order_id) AS orders,
               ROUND(SUM(o.net_revenue), 2) AS lifetime_revenue,
               ROUND(SUM(o.gross_profit), 2) AS gross_profit
        FROM fct_orders o
        JOIN dim_customers c ON o.customer_id = c.customer_id
        GROUP BY c.company_name, c.segment, c.industry
        ORDER BY lifetime_revenue DESC
        LIMIT 10
        """.strip(),
        "bar",
        "company_name",
        "lifetime_revenue",
        "Identifies top 10 accounts by cumulative net revenue.",
    ),
    (
        "genai_adoption",
        ("genai",),
        """
        SELECT o.quarter,
               COUNT(o.order_id) AS orders,
               SUM(o.quantity) AS seat_packs,
               ROUND(SUM(o.net_revenue), 2) AS net_revenue,
               ROUND(100.0 * SUM(o.gross_profit) / NULLIF(SUM(o.net_revenue), 0), 2) AS gross_margin_pct
        FROM fct_orders o
        JOIN dim_products p ON o.product_id = p.product_id
        WHERE p.category = 'GenAI'
        GROUP BY o.quarter
        ORDER BY o.quarter
        """.strip(),
        "line",
        "quarter",
        "net_revenue",
        "Tracks GenAI add-on quarterly adoption, revenue, and margin.",
    ),
    (
        "high_discount_orders",
        ("high", "discount"),
        """
        SELECT o.order_id,
               o.order_date,
               r.region_name,
               c.segment,
               p.product_name,
               ROUND(100.0 * o.discount_pct, 2) AS discount_pct,
               ROUND(o.net_revenue, 2) AS net_revenue,
               ROUND(o.gross_profit, 2) AS gross_profit
        FROM fct_orders o
        JOIN dim_regions r ON o.region_id = r.region_id
        JOIN dim_customers c ON o.customer_id = c.customer_id
        JOIN dim_products p ON o.product_id = p.product_id
        WHERE o.discount_pct > r.target_discount_cap + 0.08
        ORDER BY o.discount_pct DESC
        LIMIT 25
        """.strip(),
        "table",
        None,
        None,
        "Flags discount outliers exceeding each region's target cap by more than 8 percentage points.",
    ),
    (
        "yoy_comparison",
        ("yoy",),
        """
        SELECT SUBSTR(year_month, 1, 4) AS year,
               COUNT(order_id) AS orders,
               ROUND(SUM(net_revenue), 2) AS net_revenue,
               ROUND(SUM(gross_profit), 2) AS gross_profit,
               ROUND(100.0 * SUM(gross_profit) / NULLIF(SUM(net_revenue), 0), 2) AS gross_margin_pct
        FROM fct_orders
        GROUP BY SUBSTR(year_month, 1, 4)
        ORDER BY year
        """.strip(),
        "bar",
        "year",
        "net_revenue",
        "Compares full-year revenue, gross profit, and gross margin year over year.",
    ),
    (
        "executive_kpis",
        ("kpi",),
        """
        SELECT ROUND(SUM(net_revenue), 2) AS total_net_revenue,
               ROUND(SUM(gross_profit), 2) AS total_gross_profit,
               ROUND(100.0 * SUM(gross_profit) / NULLIF(SUM(net_revenue), 0), 2) AS overall_margin_pct,
               COUNT(DISTINCT customer_id) AS ordering_customers,
               COUNT(order_id) AS total_orders,
               ROUND(AVG(net_revenue), 2) AS avg_order_value
        FROM fct_orders
        """.strip(),
        "table",
        None,
        None,
        "Returns headline executive KPIs across the full warehouse.",
    ),
]


def _normalize_question(question: str) -> str:
    q = question.lower().strip()
    q = re.sub(r"\byear over year\b", "yoy", q)
    q = re.sub(r"\bai copilot\b|\bai add-on\b|\bgen ai\b", "genai", q)
    q = re.sub(r"\bmonthly\b|\bover time\b", "month trend", q)
    q = re.sub(r"\bquarterly\b", "quarter trend", q)
    q = re.sub(r"\bregions\b|\bregional\b", "region", q)
    q = re.sub(r"\bproducts\b", "product", q)
    q = re.sub(r"\bcustomers\b|\baccounts\b", "customer", q)
    q = re.sub(r"\bchannels\b", "channel", q)
    q = re.sub(r"\bsegments\b", "segment", q)
    q = re.sub(r"\bindustries\b", "industry", q)
    q = re.sub(r"\bdiscounts\b|\bdiscounting\b", "discount", q)
    q = re.sub(r"\breasons\b", "reason", q)
    q = re.sub(r"\btiers\b|\bplan\b", "tier", q)
    q = re.sub(r"\boverview\b|\bsummary\b|\bheadline\b", "kpi", q)
    return q


def _try_openai_sql(question: str) -> QueryPlan | None:
    """Optional live LLM SQL generation when OPENAI_API_KEY is configured."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    prompt = (
        f"You are a senior Business Analyst generating SQLite SELECT queries.\n"
        f"{SCHEMA_DESCRIPTION}\n"
        "Respond strictly in JSON with keys: sql, chart_type (bar|line|table), x_col, y_col, explanation.\n"
        f"Question: {question}"
    )
    payload = json.dumps(
        {
            "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = json.loads(data["choices"][0]["message"]["content"])
        return QueryPlan(
            intent="llm_custom",
            sql=content["sql"],
            chart_type=content.get("chart_type", "table"),
            x_col=content.get("x_col"),
            y_col=content.get("y_col"),
            explanation=content.get("explanation", "Generated by LLM."),
            source="llm",
        )
    except Exception:
        return None


def plan_query(question: str, use_llm: bool = False) -> QueryPlan:
    """Convert a natural-language business question into a SQL QueryPlan."""
    if use_llm:
        llm_plan = _try_openai_sql(question)
        if llm_plan is not None:
            return llm_plan

    normalized = _normalize_question(question)
    tokens = set(re.findall(r"[a-z0-9]+", normalized))

    best_score = -1
    best_entry = INTENT_PATTERNS[-1]
    for entry in INTENT_PATTERNS:
        _, keywords, *_ = entry
        hits = sum(1 for kw in keywords if kw in tokens or kw in normalized)
        if hits == len(keywords):
            score = len(keywords) * 10 + hits
            if score > best_score:
                best_score = score
                best_entry = entry

    intent, _, sql, chart_type, x_col, y_col, explanation = best_entry
    return QueryPlan(
        intent=intent,
        sql=sql,
        chart_type=chart_type,
        x_col=x_col,
        y_col=y_col,
        explanation=explanation,
        source="semantic-planner",
    )
