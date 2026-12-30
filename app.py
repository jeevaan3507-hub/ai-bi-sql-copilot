"""Streamlit UI for the AI BI & Text-to-SQL Copilot."""

from __future__ import annotations

import os
import sqlite3

import pandas as pd
import plotly.express as px
import streamlit as st

from src.copilot import ask_copilot
from src.seed_data import DEFAULT_DB_PATH, seed_warehouse
from src.semantic_engine import SCHEMA_DESCRIPTION

st.set_page_config(page_title="AI BI SQL Copilot", page_icon="📊", layout="wide")

if not DEFAULT_DB_PATH.exists():
    seed_warehouse(DEFAULT_DB_PATH)

st.title("📊 AI BI & Text-to-SQL Copilot")
st.caption(
    "Ask plain-English business questions over a synthetic SaaS star-schema warehouse. "
    "Read-only SQL guardrails, auto-visualizations, and executive memos."
)

SAMPLE_QUESTIONS = [
    "Why did West region gross margin drop in Q3?",
    "Compare discount and gross margin by region",
    "What are the main churn reasons and lost MRR?",
    "What is active MRR by plan tier?",
    "Show monthly revenue trend",
    "What are the top products by revenue?",
    "Show Gen AI add-on adoption over quarters",
    "Flag orders with high discount outliers",
    "Give me an executive KPI overview",
]

with st.sidebar:
    st.header("Configuration")
    use_llm = st.checkbox(
        "Use OpenAI API (optional)",
        value=False,
        help="Requires OPENAI_API_KEY in environment. Leave unchecked for instant offline semantic planning.",
    )
    if use_llm and not os.getenv("OPENAI_API_KEY"):
        st.warning("OPENAI_API_KEY not found — falling back to offline semantic planner.")

    st.subheader("Quick Questions")
    selected_sample = None
    for q in SAMPLE_QUESTIONS:
        if st.button(q, use_container_width=True):
            selected_sample = q

    with st.expander("Warehouse Schema"):
        st.code(SCHEMA_DESCRIPTION, language="text")

    if st.button("Regenerate Synthetic Data"):
        counts = seed_warehouse(DEFAULT_DB_PATH)
        st.success(f"Re-seeded: {counts}")

query = st.text_input(
    "Ask a business question:",
    value=selected_sample or SAMPLE_QUESTIONS[0],
    placeholder="e.g., Show churn rate by customer segment",
)

if st.button("Run Analysis", type="primary") or selected_sample:
    resp = ask_copilot(query, db_path=DEFAULT_DB_PATH, use_llm=use_llm)

    if resp.error:
        st.error(f"Query Error: {resp.error}")
    else:
        st.subheader("Executive Memo")
        st.markdown(resp.executive_memo)

        df = pd.DataFrame(resp.rows, columns=resp.columns)
        col_left, col_right = st.columns([3, 2])

        with col_left:
            st.subheader("Visualization")
            if resp.plan.chart_type == "line" and resp.plan.x_col in df.columns and resp.plan.y_col in df.columns:
                fig = px.line(df, x=resp.plan.x_col, y=resp.plan.y_col, markers=True)
                st.plotly_chart(fig, use_container_width=True)
            elif resp.plan.chart_type == "bar" and resp.plan.x_col in df.columns and resp.plan.y_col in df.columns:
                fig = px.bar(df, x=resp.plan.x_col, y=resp.plan.y_col, text_auto=True)
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("Tabular view selected for this query.")

        with col_right:
            st.subheader("SQL Transparency")
            st.caption(f"Engine: `{resp.plan.source}` | Intent: `{resp.plan.intent}`")
            st.code(resp.sanitized_sql, language="sql")

        st.subheader(f"Result Table ({len(df)} rows)")
        st.dataframe(df, use_container_width=True)

with st.expander("Preview Raw Warehouse Table Counts"):
    conn = sqlite3.connect(f"file:{DEFAULT_DB_PATH}?mode=ro", uri=True)
    tables = ["dim_regions", "dim_products", "dim_customers", "fct_subscriptions", "fct_orders"]
    stats = [{"table": t, "rows": conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]} for t in tables]
    conn.close()
    st.dataframe(pd.DataFrame(stats), use_container_width=True)
