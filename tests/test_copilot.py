"""Unit tests for AI BI & Text-to-SQL Copilot."""

from __future__ import annotations

import pathlib
import tempfile
import unittest

from src.copilot import ask_copilot
from src.seed_data import seed_warehouse
from src.sql_guard import validate_sql


class TestSQLGuard(unittest.TestCase):
    def test_allows_select_and_adds_limit(self) -> None:
        res = validate_sql("SELECT region_name FROM dim_regions")
        self.assertTrue(res.is_valid)
        self.assertIn("LIMIT 200", res.sanitized_sql)
        self.assertEqual(res.tables_referenced, ("dim_regions",))

    def test_blocks_destructive_keywords(self) -> None:
        for bad in [
            "DROP TABLE fct_orders",
            "DELETE FROM dim_customers WHERE customer_id = 1",
            "SELECT * FROM dim_regions; DROP TABLE dim_regions;",
            "UPDATE dim_products SET list_price = 0",
            "PRAGMA table_info(fct_orders)",
        ]:
            res = validate_sql(bad)
            self.assertFalse(res.is_valid, f"Should have blocked: {bad}")

    def test_blocks_unknown_tables(self) -> None:
        res = validate_sql("SELECT * FROM sqlite_master")
        self.assertFalse(res.is_valid)
        self.assertIn("Unknown or disallowed", res.error or "")


class TestCopilotPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.db_path = pathlib.Path(cls._tmp.name) / "test_warehouse.db"
        cls.counts = seed_warehouse(cls.db_path, seed=42)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_seed_counts(self) -> None:
        self.assertEqual(self.counts["dim_regions"], 4)
        self.assertEqual(self.counts["dim_products"], 10)
        self.assertEqual(self.counts["dim_customers"], 420)
        self.assertEqual(self.counts["fct_orders"], 2600)

    def test_west_q3_margin_anomaly(self) -> None:
        resp = ask_copilot("Why did West region gross margin drop in Q3?", db_path=self.db_path)
        self.assertIsNone(resp.error)
        self.assertEqual(resp.plan.intent, "west_q3_margin_drop")
        q3 = next(r for r in resp.rows if r["quarter"] == "2026-Q3")
        self.assertGreater(q3["avg_discount_pct"], 18.0)
        self.assertIn("Headline:", resp.executive_memo)

    def test_churn_and_mrr_queries(self) -> None:
        churn = ask_copilot("Show churn reasons and lost MRR", db_path=self.db_path)
        self.assertIsNone(churn.error)
        self.assertGreaterEqual(len(churn.rows), 3)

        mrr = ask_copilot("What is active MRR by plan tier?", db_path=self.db_path)
        self.assertIsNone(mrr.error)
        self.assertEqual(len(mrr.rows), 3)


if __name__ == "__main__":
    unittest.main()
