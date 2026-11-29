"""Data Health & Schema Audit utilities."""
import pandas as pd
import numpy as np
from typing import Dict, Any, List


def run_data_health_audit(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Run a full data health audit on a DataFrame.

    Returns
    -------
    dict with keys:
      - schema_df: per-column audit table (DataFrame)
      - duplicate_count: int
      - outlier_warnings: list of dicts
      - health_score_pct: float 0-100
    """
    n_rows = len(df)

    # ---- Per-column stats ----
    col_records = []
    for col in df.columns:
        series = df[col]
        null_count = int(series.isna().sum())
        null_pct = round(null_count / n_rows * 100, 1) if n_rows > 0 else 0.0
        unique_count = int(series.nunique(dropna=True))
        sample_vals = series.dropna().head(3).tolist()
        col_records.append({
            "Column": col,
            "Dtype": str(series.dtype),
            "Null Count": null_count,
            "Null %": null_pct,
            "Unique Values": unique_count,
            "Sample Values": ", ".join(str(v) for v in sample_vals),
        })
    schema_df = pd.DataFrame(col_records)

    # ---- Duplicate rows ----
    duplicate_count = int(df.duplicated().sum())

    # ---- IQR-based outlier detection for numeric columns ----
    outlier_warnings: List[Dict[str, Any]] = []
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    for col in numeric_cols:
        series = df[col].dropna()
        if len(series) < 4:
            continue
        q1, q3 = series.quantile(0.25), series.quantile(0.75)
        iqr = q3 - q1
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        outlier_rows = df[(df[col] < lower) | (df[col] > upper)]
        if not outlier_rows.empty:
            outlier_warnings.append({
                "column": col,
                "outlier_count": len(outlier_rows),
                "lower_fence": round(lower, 2),
                "upper_fence": round(upper, 2),
                "outlier_values": outlier_rows[col].tolist(),
            })

    # ---- Health score ----
    total_cells = n_rows * len(df.columns) if len(df.columns) > 0 else 1
    null_cells = int(df.isna().sum().sum())
    null_penalty = (null_cells / total_cells) * 40          # max -40 pts
    dup_penalty = min((duplicate_count / max(n_rows, 1)) * 30, 30)  # max -30 pts
    outlier_penalty = min(len(outlier_warnings) * 10, 30)   # max -30 pts
    health_score_pct = max(0.0, round(100 - null_penalty - dup_penalty - outlier_penalty, 1))

    return {
        "schema_df": schema_df,
        "duplicate_count": duplicate_count,
        "outlier_warnings": outlier_warnings,
        "health_score_pct": health_score_pct,
    }
