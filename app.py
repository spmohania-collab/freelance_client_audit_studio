import os
import sqlite3
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import plotly.express as px
import streamlit as st

APP_DIR = os.path.dirname(os.path.abspath(__file__))
SAMPLE_PATH = os.path.join(APP_DIR, "sample_messy.csv")
DB_PATH = os.path.join(APP_DIR, "cleaned_data.db")


# ---------- Helper Functions ----------

def load_uploaded_file(uploaded_file):
    """Load CSV or multi-sheet XLSX into a DataFrame and sheet metadata."""
    if uploaded_file is None:
        return None, None
    name = uploaded_file.name.lower()
    if name.endswith(".csv"):
        df = pd.read_csv(uploaded_file)
        return df, ["CSV"]
    if name.endswith(".xlsx"):
        sheets = pd.read_excel(uploaded_file, sheet_name=None)
        if len(sheets) == 1:
            sheet_name = next(iter(sheets))
            return sheets[sheet_name], [sheet_name]
        frames = []
        for sheet_name, sheet_df in sheets.items():
            copy = sheet_df.copy()
            copy["_source_sheet"] = sheet_name
            frames.append(copy)
        return pd.concat(frames, ignore_index=True), list(sheets.keys())
    st.error("Unsupported file type. Please upload a .csv or .xlsx file.")
    return None, None


def try_parse_numeric(series):
    """Attempt to parse a series (possibly with $ and commas) into numeric."""
    if pd.api.types.is_numeric_dtype(series):
        return series, True
    cleaned = (
        series.dropna()
        .astype(str)
        .str.strip()
        .str.replace(r"[\$,\s]", "", regex=True)
        .replace({"": np.nan, "nan": np.nan, "None": np.nan})
    )
    if cleaned.empty:
        return series, False
    parsed = pd.to_numeric(cleaned, errors="coerce")
    if parsed.notna().mean() >= 0.6:
        full_cleaned = (
            series.astype(str)
            .str.strip()
            .str.replace(r"[\$,\s]", "", regex=True)
            .replace({"": np.nan, "nan": np.nan, "None": np.nan})
        )
        return pd.to_numeric(full_cleaned, errors="coerce"), True
    return series, False


def try_parse_dates(series):
    """Attempt to parse a series with potentially mixed date formats."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series, True
    non_null = series.dropna()
    if non_null.empty:
        return series, False
    # Avoid parsing pure numbers as epoch timestamps
    if pd.api.types.is_numeric_dtype(non_null):
        return series, False
    try:
        parsed = pd.to_datetime(series, errors="coerce", format="mixed")
    except TypeError:
        parsed = pd.to_datetime(series, errors="coerce")
    valid_ratio = parsed.notna().sum() / max(len(non_null), 1)
    if valid_ratio >= 0.6:
        return parsed, True
    return series, False


def audit_schema(df):
    """Generate column-level health audit with types, nulls, duplicates, and IQR outliers."""
    rows = []
    for col in df.columns:
        series = df[col]
        dtype = str(series.dtype)
        null_cnt = int(series.isna().sum())
        null_pct = (null_cnt / max(len(df), 1)) * 100
        dup_cnt = int(series.dropna().duplicated().sum())

        outlier_cnt = 0
        warning = "OK"
        num_series, is_num = try_parse_numeric(series)
        if is_num:
            valid = num_series.dropna()
            if len(valid) >= 4:
                q1 = valid.quantile(0.25)
                q3 = valid.quantile(0.75)
                iqr = q3 - q1
                if iqr > 0:
                    lower = q1 - 1.5 * iqr
                    upper = q3 + 1.5 * iqr
                    outlier_cnt = int(((valid < lower) | (valid > upper)).sum())

        warnings_list = []
        if null_pct > 15:
            warnings_list.append(f"High nulls ({null_pct:.1f}%)")
        elif null_cnt > 0:
            warnings_list.append(f"{null_cnt} nulls")
        if outlier_cnt > 0:
            warnings_list.append(f"{outlier_cnt} IQR outliers")
        if dtype == "object" and is_num:
            warnings_list.append("String-formatted numbers/currency")
        if warnings_list:
            warning = " | ".join(warnings_list)

        rows.append(
            {
                "Column": col,
                "Detected Type": dtype,
                "Null Count": null_cnt,
                "Null %": round(null_pct, 2),
                "Value Duplicates": dup_cnt,
                "Outliers (IQR)": outlier_cnt,
                "Health / Warnings": warning,
            }
        )
    return pd.DataFrame(rows)


def clean_data(df):
    """Clean currency strings, mixed dates, exact duplicate rows, and nulls."""
    df_clean = df.copy()
    log = []

    # 1. Strip whitespace on string columns
    for col in df_clean.columns:
        if df_clean[col].dtype == object:
            df_clean[col] = df_clean[col].apply(
                lambda x: x.strip() if isinstance(x, str) else x
            )

    # 2. Convert currency / numeric strings
    for col in df_clean.columns:
        if not pd.api.types.is_numeric_dtype(df_clean[col]):
            parsed_num, ok = try_parse_numeric(df_clean[col])
            if ok:
                df_clean[col] = parsed_num
                log.append(f"Converted `{col}` to numeric (stripped currency/formatting).")

    # 3. Parse mixed date columns
    for col in df_clean.columns:
        if not pd.api.types.is_numeric_dtype(df_clean[col]) and not pd.api.types.is_datetime64_any_dtype(df_clean[col]):
            parsed_dt, ok = try_parse_dates(df_clean[col])
            if ok:
                df_clean[col] = parsed_dt
                log.append(f"Parsed `{col}` as standardized datetime.")

    # 4. Drop exact duplicate rows
    before_rows = len(df_clean)
    df_clean = df_clean.drop_duplicates().reset_index(drop=True)
    removed_dups = before_rows - len(df_clean)
    if removed_dups > 0:
        log.append(f"Removed {removed_dups} exact duplicate row(s).")

    # 5. Impute nulls
    for col in df_clean.columns:
        nulls = int(df_clean[col].isna().sum())
        if nulls > 0:
            if pd.api.types.is_numeric_dtype(df_clean[col]):
                med = df_clean[col].median()
                fill_val = 0.0 if pd.isna(med) else med
                df_clean[col] = df_clean[col].fillna(fill_val)
                log.append(f"Filled {nulls} null(s) in `{col}` with median ({fill_val:,.2f}).")
            elif pd.api.types.is_datetime64_any_dtype(df_clean[col]):
                df_clean[col] = df_clean[col].ffill().bfill()
                log.append(f"Filled {nulls} null(s) in `{col}` via forward/backward fill.")
            else:
                mode_vals = df_clean[col].mode()
                fill_val = mode_vals.iloc[0] if not mode_vals.empty else "Unknown"
                df_clean[col] = df_clean[col].fillna(fill_val)
                log.append(f"Filled {nulls} null(s) in `{col}` with '{fill_val}'.")

    return df_clean, log


def detect_proposal_columns(df):
    """Auto-detect date, category, revenue, and cost columns."""
    date_col = None
    for col in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            date_col = col
            break
    if date_col is None:
        for col in df.columns:
            _, ok = try_parse_dates(df[col])
            if ok:
                date_col = col
                break

    numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    rev_col = None
    cost_col = None

    for c in numeric_cols:
        cl = c.lower()
        if rev_col is None and any(k in cl for k in ["rev", "sales", "income", "amount", "price", "total"]):
            rev_col = c
        elif cost_col is None and any(k in cl for k in ["cost", "expense", "spend", "cogs", "fee"]):
            cost_col = c

    remaining_num = [c for c in numeric_cols if c not in (rev_col, cost_col)]
    if rev_col is None and remaining_num:
        rev_col = remaining_num.pop(0)
    if cost_col is None and remaining_num:
        cost_col = remaining_num.pop(0)

    cat_col = None
    for c in df.columns:
        if c in (date_col, rev_col, cost_col):
            continue
        if df[c].dtype == object or pd.api.types.is_string_dtype(df[c]) or isinstance(df[c].dtype, pd.CategoricalDtype):
            if df[c].nunique(dropna=True) <= max(20, int(0.5 * len(df))):
                cat_col = c
                break

    return date_col, cat_col, rev_col, cost_col


# ---------- UI Entry Point ----------

def main():
    st.set_page_config(
        page_title="Client Data Audit & Proposal Studio",
        page_icon="📊",
        layout="wide",
    )
    st.title("Client Data Audit & Proposal Mockup Engine")
    st.caption("Upload any client CSV or multi-sheet Excel file, audit data health, auto-clean into SQLite, and generate an executive proposal mockup.")

    with st.sidebar:
        st.header("Data Source")
        uploaded_file = st.file_uploader("Upload .csv or .xlsx file", type=["csv", "xlsx"])

        if st.button("Load Messy Client Sample", use_container_width=True):
            if os.path.exists(SAMPLE_PATH):
                sample_df = pd.read_csv(SAMPLE_PATH)
                st.session_state["raw_df"] = sample_df
                st.session_state["data_label"] = "sample_messy.csv"
                st.session_state["sheets"] = ["CSV"]
                st.session_state.pop("cleaned_df", None)
                st.session_state.pop("clean_log", None)
            else:
                st.error(f"Sample file not found at {SAMPLE_PATH}")

    if uploaded_file is not None:
        file_sig = f"{uploaded_file.name}:{uploaded_file.size}"
        if st.session_state.get("uploaded_sig") != file_sig:
            loaded_df, sheets = load_uploaded_file(uploaded_file)
            if loaded_df is not None:
                st.session_state["raw_df"] = loaded_df
                st.session_state["data_label"] = uploaded_file.name
                st.session_state["sheets"] = sheets
                st.session_state["uploaded_sig"] = file_sig
                st.session_state.pop("cleaned_df", None)
                st.session_state.pop("clean_log", None)

    df = st.session_state.get("raw_df")
    if df is None:
        st.info("Upload a `.csv` / `.xlsx` file in the sidebar or click **Load Messy Client Sample** to begin.")
        st.stop()

    with st.sidebar:
        st.success(f"Loaded: **{st.session_state.get('data_label', 'dataset')}**")
        st.write(f"Rows: `{len(df):,}` | Columns: `{len(df.columns)}`")
        sheets = st.session_state.get("sheets") or []
        if len(sheets) > 1:
            st.write(f"Merged sheets ({len(sheets)}): {', '.join(sheets)}")

    # ---------- Main Tabs ----------

    tab1, tab2, tab3 = st.tabs(
        [
            "1. Automated Data Health & Schema Audit",
            "2. One-Click Auto-Cleaner & SQL Sandbox",
            "3. Client Proposal Mockup",
        ]
    )

    with tab1:
        st.subheader("Automated Data Health & Schema Audit")
        exact_dups = int(df.duplicated().sum())
        total_nulls = int(df.isna().sum().sum())
        audit_df = audit_schema(df)
        total_outliers = int(audit_df["Outliers (IQR)"].sum())

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Rows", f"{len(df):,}")
        m2.metric("Columns", f"{len(df.columns)}")
        m3.metric("Exact Duplicate Rows", f"{exact_dups:,}")
        m4.metric("Total Null Cells", f"{total_nulls:,}")

        if exact_dups > 0 or total_outliers > 0 or total_nulls > 0:
            st.warning(
                f"Health Summary: {exact_dups} duplicate row(s), {total_nulls} missing cell(s), and {total_outliers} IQR outlier(s) detected."
            )
        else:
            st.success("No missing values, exact duplicates, or IQR outliers detected.")

        st.dataframe(audit_df, use_container_width=True, hide_index=True)
        with st.expander("Raw Data Preview (first 50 rows)"):
            st.dataframe(df.head(50), use_container_width=True)

    with tab2:
        st.subheader("One-Click Auto-Cleaner & SQL Sandbox")
        if st.button("Auto-Clean Data & Load into SQLite", type="primary"):
            cleaned_df, clean_log = clean_data(df)
            st.session_state["cleaned_df"] = cleaned_df
            st.session_state["clean_log"] = clean_log

            # Store ISO dates as text in SQLite for clean SQL querying
            sql_df = cleaned_df.copy()
            for col in sql_df.columns:
                if pd.api.types.is_datetime64_any_dtype(sql_df[col]):
                    sql_df[col] = sql_df[col].dt.strftime("%Y-%m-%d")

            conn = sqlite3.connect(DB_PATH)
            sql_df.to_sql("client_data", conn, if_exists="replace", index=False)
            conn.close()
            st.success("Data cleaned and loaded into SQLite table `client_data`!")

        if "cleaned_df" in st.session_state:
            cleaned_df = st.session_state["cleaned_df"]
            clean_log = st.session_state.get("clean_log", [])

            if clean_log:
                with st.expander("Cleaning Actions Applied", expanded=True):
                    for item in clean_log:
                        st.markdown(f"- {item}")

            st.write("### Cleaned Data Preview")
            st.dataframe(cleaned_df.head(25), use_container_width=True)

            st.write("### Live SQL Sandbox (`client_data`)")
            default_sql = "SELECT * FROM client_data LIMIT 20;"
            sql_query = st.text_area("SQL Query", value=default_sql, height=110)
            if st.button("Run SQL Query"):
                try:
                    conn = sqlite3.connect(DB_PATH)
                    result_df = pd.read_sql_query(sql_query, conn)
                    conn.close()
                    st.dataframe(result_df, use_container_width=True)
                except Exception as exc:
                    st.error(f"SQL Error: {exc}")
        else:
            st.info("Click **Auto-Clean Data & Load into SQLite** above to repair the dataset and unlock the SQL sandbox.")

    with tab3:
        st.subheader("Client Proposal Mockup")
        if "cleaned_df" not in st.session_state:
            st.info("Run **Auto-Clean Data & Load into SQLite** in Tab 2 first so currency, dates, and duplicates are normalized.")
        else:
            clean_df = st.session_state["cleaned_df"]
            auto_date, auto_cat, auto_rev, auto_cost = detect_proposal_columns(clean_df)

            all_cols = ["(None)"] + list(clean_df.columns)
            with st.expander("Auto-Detected Column Mapping (adjust if needed)", expanded=False):
                c1, c2, c3, c4 = st.columns(4)
                date_col = c1.selectbox("Date Column", all_cols, index=all_cols.index(auto_date) if auto_date in all_cols else 0)
                cat_col = c2.selectbox("Category Column", all_cols, index=all_cols.index(auto_cat) if auto_cat in all_cols else 0)
                rev_col = c3.selectbox("Revenue Column", all_cols, index=all_cols.index(auto_rev) if auto_rev in all_cols else 0)
                cost_col = c4.selectbox("Cost Column", all_cols, index=all_cols.index(auto_cost) if auto_cost in all_cols else 0)

            date_col = None if date_col == "(None)" else date_col
            cat_col = None if cat_col == "(None)" else cat_col
            rev_col = None if rev_col == "(None)" else rev_col
            cost_col = None if cost_col == "(None)" else cost_col

            # 3-KPI Banner
            total_rev = float(clean_df[rev_col].sum()) if rev_col and pd.api.types.is_numeric_dtype(clean_df[rev_col]) else None
            total_cost = float(clean_df[cost_col].sum()) if cost_col and pd.api.types.is_numeric_dtype(clean_df[cost_col]) else None
            net_margin = (total_rev - total_cost) if (total_rev is not None and total_cost is not None) else None

            k1, k2, k3 = st.columns(3)
            k1.metric("Total Revenue", f"${total_rev:,.2f}" if total_rev is not None else "N/A")
            k2.metric("Total Cost", f"${total_cost:,.2f}" if total_cost is not None else "N/A")
            if net_margin is not None and total_rev:
                margin_pct = (net_margin / total_rev) * 100
                k3.metric("Gross Profit", f"${net_margin:,.2f}", delta=f"{margin_pct:.1f}% margin")
            else:
                k3.metric("Gross Profit", f"${net_margin:,.2f}" if net_margin is not None else "N/A")

            chart_left, chart_right = st.columns(2)

            with chart_left:
                if date_col and rev_col:
                    trend_df = clean_df[[date_col, rev_col]].dropna().copy()
                    trend_df[date_col] = pd.to_datetime(trend_df[date_col], errors="coerce")
                    trend_df = trend_df.dropna().groupby(date_col, as_index=False)[rev_col].sum().sort_values(date_col)
                    fig_trend = px.line(
                        trend_df,
                        x=date_col,
                        y=rev_col,
                        markers=True,
                        title=f"{rev_col} Trend Over Time",
                    )
                    st.plotly_chart(fig_trend, use_container_width=True)
                else:
                    st.info("Need both a Date column and a Revenue column to render the trend chart.")

            with chart_right:
                if cat_col and rev_col:
                    pareto_df = (
                        clean_df.groupby(cat_col, as_index=False)[rev_col]
                        .sum()
                        .sort_values(by=rev_col, ascending=False)
                    )
                    total_sum = pareto_df[rev_col].sum()
                    if total_sum > 0:
                        pareto_df["Cumulative %"] = (pareto_df[rev_col].cumsum() / total_sum) * 100
                    else:
                        pareto_df["Cumulative %"] = 0.0

                    fig_pareto = make_subplots(specs=[[{"secondary_y": True}]])
                    fig_pareto.add_trace(
                        go.Bar(x=pareto_df[cat_col], y=pareto_df[rev_col], name=rev_col),
                        secondary_y=False,
                    )
                    fig_pareto.add_trace(
                        go.Scatter(
                            x=pareto_df[cat_col],
                            y=pareto_df["Cumulative %"],
                            mode="lines+markers",
                            name="Cumulative %",
                        ),
                        secondary_y=True,
                    )
                    fig_pareto.add_hline(y=80, line_dash="dash", line_color="red", secondary_y=True)
                    fig_pareto.update_layout(title=f"80/20 Pareto Concentration by {cat_col}")
                    fig_pareto.update_yaxes(title_text=rev_col, secondary_y=False)
                    fig_pareto.update_yaxes(title_text="Cumulative %", range=[0, 105], secondary_y=True)
                    st.plotly_chart(fig_pareto, use_container_width=True)
                else:
                    st.info("Need both a Category column and a Revenue column to render the Pareto chart.")

if __name__ == '__main__':
    main()
