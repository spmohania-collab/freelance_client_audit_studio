"""Unit tests for Freelance Client Audit & Proposal Mockup Studio."""
import sys
import os
import unittest
import sqlite3

import pandas as pd
import numpy as np

# Add project root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.sample_data import generate_messy_client_sample
from src.auditor import run_data_health_audit
from src.cleaner import auto_clean_dataframe
from src.sql_sandbox import load_into_sqlite, run_sql_query
from src.proposal import auto_detect_columns, build_proposal_metrics


class TestMesslySample(unittest.TestCase):

    def setUp(self):
        self.df = generate_messy_client_sample()

    def test_messy_sample_has_expected_issues(self):
        """Sample must contain nulls, duplicates, and $ currency strings."""
        # At least one null
        self.assertGreater(self.df.isna().sum().sum(), 0,
                           "Expected nulls in messy sample")
        # At least one duplicate
        self.assertGreater(self.df.duplicated().sum(), 0,
                           "Expected duplicate rows in messy sample")
        # Currency strings ($)
        revenue_col = "revenue"
        self.assertIn(revenue_col, self.df.columns)
        has_dollar = self.df[revenue_col].dropna().astype(str).str.contains(r"\$").any()
        self.assertTrue(has_dollar, "Expected $ currency strings in revenue column")

    def test_messy_sample_mixed_date_formats(self):
        """Sample must contain at least two distinct date format patterns."""
        date_col = "sale_date"
        self.assertIn(date_col, self.df.columns)
        dates = self.df[date_col].dropna().astype(str).tolist()
        iso_fmt = sum(1 for d in dates if d.count("-") == 2 and len(d) == 10)
        slash_fmt = sum(1 for d in dates if "/" in d)
        self.assertGreater(iso_fmt, 0, "Expected ISO date format (YYYY-MM-DD)")
        self.assertGreater(slash_fmt, 0, "Expected slash date format (DD/MM/YYYY)")


class TestAutoCleaner(unittest.TestCase):

    def setUp(self):
        self.raw = generate_messy_client_sample()
        self.cleaned, self.log = auto_clean_dataframe(self.raw)

    def test_no_duplicates_after_clean(self):
        self.assertEqual(self.cleaned.duplicated().sum(), 0,
                         "Cleaned df should have zero duplicate rows")

    def test_revenue_is_numeric_after_clean(self):
        """Revenue column should be float after stripping $."""
        self.assertIn("revenue", self.cleaned.columns)
        self.assertTrue(
            pd.api.types.is_numeric_dtype(self.cleaned["revenue"]),
            "Revenue column should be numeric after cleaning"
        )

    def test_no_nulls_in_key_columns(self):
        """Key columns should have no nulls after auto-fill."""
        for col in ["category", "region", "revenue"]:
            if col in self.cleaned.columns:
                self.assertEqual(self.cleaned[col].isna().sum(), 0,
                                 f"Column {col!r} should have no nulls after cleaning")

    def test_change_log_is_non_empty(self):
        self.assertGreater(len(self.log), 0, "Change log must record at least one step")


class TestSQLSandbox(unittest.TestCase):

    def setUp(self):
        raw = generate_messy_client_sample()
        cleaned, _ = auto_clean_dataframe(raw)
        self.conn = load_into_sqlite(cleaned, "client_data")
        self.cleaned = cleaned

    def tearDown(self):
        self.conn.close()

    def test_table_exists_in_sqlite(self):
        result = pd.read_sql_query(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='client_data'",
            self.conn,
        )
        self.assertEqual(len(result), 1)

    def test_select_star_returns_correct_rows(self):
        result = run_sql_query(self.conn, "SELECT * FROM client_data")
        self.assertEqual(len(result), len(self.cleaned))

    def test_aggregate_query_works(self):
        result = run_sql_query(
            self.conn,
            "SELECT COUNT(*) AS n FROM client_data WHERE revenue > 0",
        )
        self.assertIn("n", result.columns)
        self.assertGreater(result["n"].iloc[0], 0)

    def test_bad_sql_raises_value_error(self):
        with self.assertRaises(ValueError):
            run_sql_query(self.conn, "SELECT * FROM nonexistent_table_xyz")


class TestProposalDetection(unittest.TestCase):

    def setUp(self):
        raw = generate_messy_client_sample()
        self.cleaned, _ = auto_clean_dataframe(raw)

    def test_auto_detect_finds_date_column(self):
        detected = auto_detect_columns(self.cleaned)
        self.assertIsNotNone(detected["date_col"], "Should detect a date column")

    def test_auto_detect_finds_numeric_column(self):
        detected = auto_detect_columns(self.cleaned)
        self.assertIsNotNone(detected["num_col"], "Should detect a numeric column")

    def test_auto_detect_finds_category_column(self):
        detected = auto_detect_columns(self.cleaned)
        self.assertIsNotNone(detected["cat_col"], "Should detect a category column")

    def test_build_proposal_metrics_returns_valid_kpis(self):
        d = auto_detect_columns(self.cleaned)
        kpis, trend_df, pareto_df = build_proposal_metrics(
            self.cleaned, d["date_col"], d["cat_col"], d["num_col"]
        )
        self.assertGreater(kpis["total_revenue"], 0)
        self.assertGreater(kpis["record_count"], 0)
        self.assertNotEqual(kpis["top_category"], "N/A")
        self.assertFalse(pareto_df.empty)
        # Pareto cumulative % should end at or near 100
        self.assertGreaterEqual(pareto_df["Cumulative %"].max(), 90)


if __name__ == "__main__":
    unittest.main()
