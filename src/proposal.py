"""Auto-detect column roles and build proposal metrics (KPIs, trend, Pareto)."""
import pandas as pd
import numpy as np
from typing import Dict, Any, Optional, Tuple


def auto_detect_columns(df: pd.DataFrame) -> Dict[str, Optional[str]]:
    """
    Heuristically detect date, category, and primary numeric column names.

    Returns dict with keys: date_col, cat_col, num_col  (None if not found).
    """
    date_col: Optional[str] = None
    cat_col: Optional[str] = None
    num_col: Optional[str] = None

    # Date column: datetime dtype first, then object columns with 'date'/'time' in name
    for col in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            date_col = col
            break
    if date_col is None:
        for col in df.columns:
            if any(kw in col.lower() for kw in ("date", "time", "day", "month", "year")):
                date_col = col
                break

    # Numeric column: prefer name containing revenue/sales/amount/value/cost/price/profit
    revenue_keywords = ("revenue", "sales", "amount", "value", "cost", "price", "profit",
                        "income", "spend", "total", "gmv")
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    for col in numeric_cols:
        if any(kw in col.lower() for kw in revenue_keywords):
            num_col = col
            break
    if num_col is None and numeric_cols:
        num_col = numeric_cols[0]

    # Category column: string/object dtype, prefer name with category/segment/type/product/region/channel
    cat_keywords = ("category", "segment", "type", "product", "region", "channel",
                    "department", "group", "brand", "source")
    for col in df.columns:
        if col == date_col or col == num_col:
            continue
        if pd.api.types.is_string_dtype(df[col]) or df[col].dtype == object:
            if any(kw in col.lower() for kw in cat_keywords):
                cat_col = col
                break
    if cat_col is None:
        for col in df.columns:
            if col == date_col or col == num_col:
                continue
            if (pd.api.types.is_string_dtype(df[col]) or df[col].dtype == object) and df[col].nunique() <= 20:
                cat_col = col
                break

    return {"date_col": date_col, "cat_col": cat_col, "num_col": num_col}


def build_proposal_metrics(
    df: pd.DataFrame,
    date_col: Optional[str],
    cat_col: Optional[str],
    num_col: Optional[str],
) -> Tuple[Dict[str, Any], pd.DataFrame, pd.DataFrame]:
    """
    Build:
      - kpi_dict: total_revenue, record_count, top_category
      - trend_df:  date vs aggregated num_col  (or index if no date)
      - pareto_df: cat_col ranked by num_col with cumulative %

    Returns (kpi_dict, trend_df, pareto_df)
    """
    # ---- KPIs ----
    total_revenue = df[num_col].sum() if num_col and num_col in df.columns else 0.0
    record_count = len(df)
    top_category = "N/A"
    if cat_col and cat_col in df.columns and num_col and num_col in df.columns:
        grouped = df.groupby(cat_col)[num_col].sum()
        if not grouped.empty:
            top_category = str(grouped.idxmax())

    kpi_dict = {
        "total_revenue": total_revenue,
        "record_count": record_count,
        "top_category": top_category,
    }

    # ---- Trend DF ----
    if date_col and date_col in df.columns and num_col and num_col in df.columns:
        tmp = df.copy()
        tmp[date_col] = pd.to_datetime(tmp[date_col], errors="coerce")
        tmp = tmp.dropna(subset=[date_col])
        # Group by month
        tmp["_period"] = tmp[date_col].dt.to_period("M").dt.to_timestamp()
        trend_df = tmp.groupby("_period")[num_col].sum().reset_index()
        trend_df.columns = ["Period", "Value"]
        trend_df = trend_df.sort_values("Period")
    elif num_col and num_col in df.columns:
        trend_df = df[num_col].reset_index()
        trend_df.columns = ["Period", "Value"]
    else:
        trend_df = pd.DataFrame({"Period": [], "Value": []})

    # ---- Pareto DF ----
    if cat_col and cat_col in df.columns and num_col and num_col in df.columns:
        pareto_df = (
            df.groupby(cat_col)[num_col]
            .sum()
            .reset_index()
            .rename(columns={cat_col: "Category", num_col: "Value"})
            .sort_values("Value", ascending=False)
            .reset_index(drop=True)
        )
        total = pareto_df["Value"].sum()
        pareto_df["Cumulative %"] = (pareto_df["Value"].cumsum() / total * 100).round(1)
    else:
        pareto_df = pd.DataFrame({"Category": [], "Value": [], "Cumulative %": []})

    return kpi_dict, trend_df, pareto_df
