"""Auto-cleaner: parse messy dates, strip currency strings, drop dupes, fill nulls."""
import re
import pandas as pd
import numpy as np
from typing import Tuple, List


_DATE_FORMATS = [
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%d-%m-%Y",
    "%m/%d/%Y",
    "%d.%m.%Y",
]


def _try_parse_date(val):
    """Try multiple date formats; return pd.NaT if all fail."""
    if pd.isna(val):
        return pd.NaT
    s = str(val).strip()
    for fmt in _DATE_FORMATS:
        try:
            return pd.to_datetime(s, format=fmt)
        except ValueError:
            pass
    # Last resort: pandas inference
    try:
        return pd.to_datetime(s, infer_datetime_format=True)
    except Exception:
        return pd.NaT


def _is_string_like(series: pd.Series) -> bool:
    """Return True if the series holds string values (object or StringDtype)."""
    return pd.api.types.is_string_dtype(series) or series.dtype == object


def _is_currency_column(series: pd.Series) -> bool:
    """Return True if any non-null value looks like a currency string."""
    sample = series.dropna().astype(str).head(20)
    return sample.str.contains(r"[$£€]|,\d{3}", regex=True).any()


def _parse_currency(val):
    """Strip currency symbols and thousands commas, return float."""
    if pd.isna(val):
        return np.nan
    s = re.sub(r"[$£€,\s]", "", str(val))
    try:
        return float(s)
    except ValueError:
        return np.nan


def auto_clean_dataframe(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Clean the DataFrame in place:
      1. Parse mixed date strings → datetime
      2. Strip currency strings → float
      3. Drop duplicate rows
      4. Fill remaining nulls (numeric → median, categorical → 'Unknown')

    Returns (cleaned_df, change_log_df)
    """
    cleaned = df.copy()
    log: List[dict] = []

    # 1. Date parsing
    for col in cleaned.columns:
        # Identify candidate date columns: string dtype, looks like dates
        if _is_string_like(cleaned[col]):
            sample = cleaned[col].dropna().astype(str).head(10)
            date_like = sample.str.match(
                r"^\d{4}-\d{2}-\d{2}|^\d{2}[\/\-]\d{2}[\/\-]\d{4}|^[A-Za-z]{3}\s\d",
                na=False,
            ).mean()
            if date_like >= 0.4 and not _is_currency_column(cleaned[col]):
                before_nulls = int(cleaned[col].isna().sum())
                cleaned[col] = cleaned[col].apply(_try_parse_date)
                after_nulls = int(cleaned[col].isna().sum())
                log.append({
                    "Step": "Date Parsing",
                    "Column": col,
                    "Detail": f"Converted to datetime; nulls {before_nulls} → {after_nulls}",
                })

    # 2. Currency stripping
    for col in cleaned.columns:
        if _is_string_like(cleaned[col]) and _is_currency_column(cleaned[col]):
            before_nulls = int(cleaned[col].isna().sum())
            cleaned[col] = cleaned[col].apply(_parse_currency)
            after_nulls = int(cleaned[col].isna().sum())
            log.append({
                "Step": "Currency Parsing",
                "Column": col,
                "Detail": f"Stripped $,£,€,commas → float; nulls {before_nulls} → {after_nulls}",
            })

    # 3. Drop duplicates
    before_rows = len(cleaned)
    cleaned = cleaned.drop_duplicates().reset_index(drop=True)
    dropped = before_rows - len(cleaned)
    if dropped:
        log.append({
            "Step": "Deduplication",
            "Column": "ALL",
            "Detail": f"Removed {dropped} duplicate row(s); {len(cleaned)} rows remain",
        })

    # 4. Fill nulls
    for col in cleaned.columns:
        null_count = int(cleaned[col].isna().sum())
        if null_count == 0:
            continue
        if pd.api.types.is_numeric_dtype(cleaned[col]) or pd.api.types.is_datetime64_any_dtype(cleaned[col]):
            if pd.api.types.is_numeric_dtype(cleaned[col]):
                fill_val = cleaned[col].median()
                cleaned[col] = cleaned[col].fillna(fill_val)
                log.append({
                    "Step": "Null Fill (median)",
                    "Column": col,
                    "Detail": f"Filled {null_count} null(s) with median={fill_val:.2f}",
                })
            else:
                # datetime: fill with median timestamp
                median_ts = pd.Timestamp(int(cleaned[col].dropna().astype("int64").median()))
                cleaned[col] = cleaned[col].fillna(median_ts)
                log.append({
                    "Step": "Null Fill (median date)",
                    "Column": col,
                    "Detail": f"Filled {null_count} null date(s) with median timestamp",
                })
        else:
            cleaned[col] = cleaned[col].fillna("Unknown")
            log.append({
                "Step": "Null Fill (Unknown)",
                "Column": col,
                "Detail": f"Filled {null_count} null(s) with 'Unknown'",
            })

    change_log_df = pd.DataFrame(log, columns=["Step", "Column", "Detail"])
    return cleaned, change_log_df
