"""Read-only SQL guardrails for safe Text-to-SQL execution."""

from __future__ import annotations

import re
from dataclasses import dataclass

FORBIDDEN_KEYWORDS = (
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "CREATE",
    "TRUNCATE",
    "REPLACE",
    "ATTACH",
    "DETACH",
    "PRAGMA",
    "VACUUM",
    "REINDEX",
    "GRANT",
    "REVOKE",
)

ALLOWED_TABLES = {
    "dim_regions",
    "dim_products",
    "dim_customers",
    "fct_orders",
    "fct_subscriptions",
}


@dataclass(frozen=True)
class ValidationResult:
    is_valid: bool
    sanitized_sql: str
    error: str | None = None
    tables_referenced: tuple[str, ...] = ()


def _strip_comments_and_strings(sql: str) -> str:
    """Remove SQL comments and string literals before keyword scanning."""
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    no_line = re.sub(r"--[^\n]*", " ", no_block)
    no_str = re.sub(r"'(?:''|[^'])*'", "''", no_line)
    return no_str


def validate_sql(raw_sql: str, max_rows: int = 200) -> ValidationResult:
    """Validate that SQL is a single read-only SELECT/CTE query with safe row cap."""
    if not raw_sql or not raw_sql.strip():
        return ValidationResult(False, "", "Query is empty.")

    sql = raw_sql.strip()
    if sql.endswith(";"):
        sql = sql[:-1].strip()

    cleaned = _strip_comments_and_strings(sql)

    # Disallow stacked / multi-statement queries
    if ";" in cleaned:
        return ValidationResult(False, "", "Multiple SQL statements are not allowed.")

    upper = cleaned.upper().lstrip()
    if not (upper.startswith("SELECT ") or upper.startswith("WITH ")):
        return ValidationResult(False, "", "Only read-only SELECT or WITH (CTE) queries are allowed.")

    for kw in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{kw}\b", cleaned, flags=re.IGNORECASE):
            return ValidationResult(False, "", f"Forbidden SQL keyword detected: {kw}")

    # Extract referenced table names after FROM / JOIN
    raw_tables = re.findall(r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)", cleaned, flags=re.IGNORECASE)
    cte_names = {
        m.lower()
        for m in re.findall(r"\b(?:WITH|,)\s*([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(", cleaned, flags=re.IGNORECASE)
    }
    referenced = tuple(sorted({t.lower() for t in raw_tables if t.lower() not in cte_names}))
    unknown = [t for t in referenced if t not in ALLOWED_TABLES]
    if unknown:
        return ValidationResult(False, "", f"Unknown or disallowed table(s): {', '.join(unknown)}")

    # Ensure a safe LIMIT clause exists
    if not re.search(r"\bLIMIT\s+\d+\b", cleaned, flags=re.IGNORECASE):
        sql = f"{sql}\nLIMIT {max_rows}"

    return ValidationResult(True, sql, None, referenced)
