"""Generate a deliberately messy client dataset for demo purposes."""
import pandas as pd
import numpy as np


def generate_messy_client_sample() -> pd.DataFrame:
    """Return a DataFrame with mixed date formats, $ currency strings,
    duplicates, nulls, and outliers — typical of real client exports."""
    np.random.seed(42)

    rows = [
        # (date_str,       category,       revenue_str,    region,      units)
        ("2024-01-15",    "Electronics",  "$1,420.50",    "North",     12),
        ("15/02/2024",    "Apparel",      "$320",         "South",     8),
        ("Mar 5, 2024",   "Electronics",  "$890.00",      "East",      5),
        ("2024-04-22",    "Home & Garden","$2,150.75",    "West",      20),
        ("30-05-2024",    "Apparel",      "$455.00",      "North",     None),  # null units
        ("2024-06-10",    "Electronics",  "$1,100.00",    None,        9),    # null region
        ("Jul 7, 2024",   "Food & Bev",   "$78.25",       "East",      30),
        ("2024-08-19",    "Home & Garden","$3,300.00",    "South",     14),
        ("19/09/2024",    None,           "$210.50",      "West",      7),    # null category
        ("2024-10-01",    "Electronics",  "$985.00",      "North",     11),
        ("01-11-2024",    "Apparel",      "$640.00",      "South",     6),
        ("Nov 28, 2024",  "Food & Bev",   "$92.00",       "East",      25),
        # Duplicate rows (exact copies of rows 0 and 3)
        ("2024-01-15",    "Electronics",  "$1,420.50",    "North",     12),
        ("2024-04-22",    "Home & Garden","$2,150.75",    "West",      20),
        # Outlier row — revenue ~10x typical
        ("2024-12-15",    "Electronics",  "$18,500.00",   "North",     200),
        # Extra nulls
        (None,            "Apparel",      "$310.00",      "South",     4),    # null date
        ("2024-03-11",    "Food & Bev",   None,           "West",      18),   # null revenue
    ]

    df = pd.DataFrame(rows, columns=["sale_date", "category", "revenue", "region", "units"])
    return df
