"""
Freelance Client Audit & Proposal Mockup Studio
================================================
Port 8521 | Dark theme | Fully self-contained (no external DB)
"""
import sys
import os
import io

import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import streamlit as st

# Allow running from project root
sys.path.insert(0, os.path.dirname(__file__))

from src.sample_data import generate_messy_client_sample
from src.auditor import run_data_health_audit
from src.cleaner import auto_clean_dataframe
from src.sql_sandbox import load_into_sqlite, run_sql_query
from src.proposal import auto_detect_columns, build_proposal_metrics

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Client Audit & Proposal Studio",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  .kpi-card {
    background: #1A1A2E; border: 1px solid #7C3AED;
    border-radius: 12px; padding: 20px 24px; text-align: center;
  }
  .kpi-label { font-size: 0.85rem; color: #94A3B8; text-transform: uppercase; letter-spacing: 0.08em; }
  .kpi-value { font-size: 2.0rem; font-weight: 700; color: #A78BFA; margin-top: 4px; }
  .health-pill {
    display: inline-block; padding: 4px 14px;
    border-radius: 20px; font-weight: 600; font-size: 1rem;
  }
  .health-good  { background: #064e3b; color: #34d399; }
  .health-warn  { background: #78350f; color: #fbbf24; }
  .health-bad   { background: #7f1d1d; color: #f87171; }
  .change-log-row { font-family: monospace; font-size: 0.82rem; }
</style>
""", unsafe_allow_html=True)

# ── Session state ─────────────────────────────────────────────────────────────
if "raw_df" not in st.session_state:
    st.session_state.raw_df = None
if "cleaned_df" not in st.session_state:
    st.session_state.cleaned_df = None
if "change_log_df" not in st.session_state:
    st.session_state.change_log_df = None
if "sqlite_conn" not in st.session_state:
    st.session_state.sqlite_conn = None
if "source_label" not in st.session_state:
    st.session_state.source_label = None


# ── Sidebar: data ingestion ───────────────────────────────────────────────────
with st.sidebar:
    st.title("🔍 Client Audit Studio")
    st.markdown("**Load data to begin**")

    st.markdown("---")

    # Messy sample button
    if st.button("📂 Load Messy Client Sample", use_container_width=True):
        st.session_state.raw_df = generate_messy_client_sample()
        st.session_state.cleaned_df = None
        st.session_state.change_log_df = None
        st.session_state.sqlite_conn = None
        st.session_state.source_label = "Messy Client Sample (Demo)"
        st.success("Demo data loaded!")

    st.markdown("**— or upload your own —**")

    uploaded = st.file_uploader(
        "Upload .csv or .xlsx",
        type=["csv", "xlsx"],
        help="Multi-sheet Excel: first sheet is used unless you pick one.",
    )

    if uploaded is not None:
        try:
            if uploaded.name.endswith(".csv"):
                df_upload = pd.read_csv(uploaded)
            else:
                xls = pd.ExcelFile(io.BytesIO(uploaded.read()))
                sheet = st.selectbox("Select sheet", xls.sheet_names)
                df_upload = pd.read_excel(xls, sheet_name=sheet)

            st.session_state.raw_df = df_upload
            st.session_state.cleaned_df = None
            st.session_state.change_log_df = None
            st.session_state.sqlite_conn = None
            st.session_state.source_label = uploaded.name
            st.success(f"Loaded **{uploaded.name}** — {len(df_upload):,} rows")
        except Exception as e:
            st.error(f"Error reading file: {e}")

    st.markdown("---")
    if st.session_state.raw_df is not None:
        st.info(f"**Source:** {st.session_state.source_label}\n\n"
                f"**Rows:** {len(st.session_state.raw_df):,}  |  "
                f"**Cols:** {len(st.session_state.raw_df.columns)}")


# ── No data yet ───────────────────────────────────────────────────────────────
if st.session_state.raw_df is None:
    st.markdown("## 👈 Load data from the sidebar to get started")
    st.info("Use **Load Messy Client Sample** to try the demo, or upload your own .csv / .xlsx file.")
    st.stop()

raw_df = st.session_state.raw_df

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab1, tab2, tab3 = st.tabs([
    "🏥 Data Health & Schema Audit",
    "🔧 Auto-Cleaner & SQL Sandbox",
    "📊 Client Proposal Mockup",
])


# ════════════════════════════════════════════════════════════════════════════
# TAB 1 — Data Health & Schema Audit
# ════════════════════════════════════════════════════════════════════════════
with tab1:
    st.header("🏥 Data Health & Schema Audit")
    st.caption(f"Source: **{st.session_state.source_label}**  •  {len(raw_df):,} rows × {len(raw_df.columns)} columns")

    audit = run_data_health_audit(raw_df)
    score = audit["health_score_pct"]

    # Health score pill
    if score >= 75:
        pill_class, label = "health-good", "HEALTHY"
    elif score >= 45:
        pill_class, label = "health-warn", "NEEDS REVIEW"
    else:
        pill_class, label = "health-bad", "POOR"

    col_score, col_dup, col_out = st.columns(3)
    with col_score:
        st.markdown(f"""
        <div class="kpi-card">
          <div class="kpi-label">Overall Health Score</div>
          <div class="kpi-value">{score}%</div>
          <span class="health-pill {pill_class}">{label}</span>
        </div>""", unsafe_allow_html=True)
    with col_dup:
        st.markdown(f"""
        <div class="kpi-card">
          <div class="kpi-label">Duplicate Rows</div>
          <div class="kpi-value">{audit['duplicate_count']}</div>
        </div>""", unsafe_allow_html=True)
    with col_out:
        st.markdown(f"""
        <div class="kpi-card">
          <div class="kpi-label">Outlier Warnings</div>
          <div class="kpi-value">{len(audit['outlier_warnings'])}</div>
        </div>""", unsafe_allow_html=True)

    st.markdown("---")

    # Schema table
    st.subheader("📋 Column Schema & Null Profile")
    schema_df = audit["schema_df"]
    st.dataframe(
        schema_df.style.background_gradient(
            subset=["Null %"], cmap="RdYlGn_r", vmin=0, vmax=100
        ),
        use_container_width=True,
        height=min(400, 55 + 35 * len(schema_df)),
    )

    # Null heatmap
    st.subheader("🌡️ Null Value Heatmap")
    null_matrix = raw_df.isna().astype(int)
    if null_matrix.values.sum() == 0:
        st.success("✅ No null values found in the dataset.")
    else:
        fig_null = px.imshow(
            null_matrix.T,
            color_continuous_scale=["#1A1A2E", "#7C3AED"],
            labels=dict(x="Row Index", y="Column", color="Is Null"),
            title="Null Value Map (purple = null)",
            aspect="auto",
        )
        fig_null.update_layout(
            height=max(250, 40 * len(raw_df.columns)),
            plot_bgcolor="#0F0F1A",
            paper_bgcolor="#0F0F1A",
            font_color="#E2E8F0",
        )
        st.plotly_chart(fig_null, use_container_width=True)

    # Outlier details
    if audit["outlier_warnings"]:
        st.subheader("⚠️ Outlier Warnings (IQR Method)")
        for w in audit["outlier_warnings"]:
            with st.expander(f"Column: **{w['column']}** — {w['outlier_count']} outlier(s)"):
                st.markdown(f"- **IQR fences:** [{w['lower_fence']}, {w['upper_fence']}]")
                st.markdown(f"- **Outlier values:** {w['outlier_values']}")
    else:
        st.success("✅ No IQR-based outliers detected in numeric columns.")

    # Raw data preview
    with st.expander("👁 Raw Data Preview"):
        st.dataframe(raw_df, use_container_width=True)


# ════════════════════════════════════════════════════════════════════════════
# TAB 2 — Auto-Cleaner & SQL Sandbox
# ════════════════════════════════════════════════════════════════════════════
with tab2:
    st.header("🔧 Auto-Cleaner & SQL Sandbox")

    if st.button("⚡ Run Auto-Cleaner", type="primary", use_container_width=True):
        with st.spinner("Cleaning data…"):
            cleaned, change_log = auto_clean_dataframe(raw_df)
            st.session_state.cleaned_df = cleaned
            st.session_state.change_log_df = change_log
            st.session_state.sqlite_conn = load_into_sqlite(cleaned)
        st.success("✅ Data cleaned and loaded into SQLite sandbox!")

    if st.session_state.cleaned_df is not None:
        cleaned_df = st.session_state.cleaned_df
        change_log_df = st.session_state.change_log_df

        # Before / after stats
        col_b, col_a = st.columns(2)
        with col_b:
            st.markdown("**Before Cleaning**")
            st.metric("Rows", len(raw_df))
            st.metric("Nulls", int(raw_df.isna().sum().sum()))
            st.metric("Duplicates", int(raw_df.duplicated().sum()))
        with col_a:
            st.markdown("**After Cleaning**")
            st.metric("Rows", len(cleaned_df), delta=len(cleaned_df) - len(raw_df))
            st.metric("Nulls", int(cleaned_df.isna().sum().sum()))
            st.metric("Duplicates", int(cleaned_df.duplicated().sum()))

        # Change log
        st.subheader("📝 Change Log")
        if not change_log_df.empty:
            st.dataframe(change_log_df, use_container_width=True)
        else:
            st.info("No transformations were applied.")

        # Cleaned data preview
        st.subheader("✅ Cleaned Data Preview")
        st.dataframe(cleaned_df, use_container_width=True)

        # SQL Sandbox
        st.markdown("---")
        st.subheader("🗃️ Live SQL Sandbox")
        st.caption("Query the cleaned data as `client_data` table in SQLite")

        default_sql = "SELECT * FROM client_data LIMIT 10"
        sql_query = st.text_area("Enter SQL:", value=default_sql, height=100)

        if st.button("▶ Run Query", type="primary"):
            try:
                result_df = run_sql_query(st.session_state.sqlite_conn, sql_query)
                st.success(f"Query returned **{len(result_df):,}** row(s)")
                st.dataframe(result_df, use_container_width=True)
            except ValueError as e:
                st.error(str(e))

        # Quick example queries
        with st.expander("💡 Example Queries"):
            st.code("SELECT category, COUNT(*) AS n, SUM(revenue) AS total_revenue FROM client_data GROUP BY category ORDER BY total_revenue DESC", language="sql")
            st.code("SELECT * FROM client_data WHERE revenue > (SELECT AVG(revenue) FROM client_data)", language="sql")
            st.code("SELECT region, AVG(revenue) AS avg_revenue, AVG(units) AS avg_units FROM client_data GROUP BY region", language="sql")
    else:
        st.info("👆 Click **Run Auto-Cleaner** to repair data and enable the SQL sandbox.")


# ════════════════════════════════════════════════════════════════════════════
# TAB 3 — Client Proposal Mockup
# ════════════════════════════════════════════════════════════════════════════
with tab3:
    st.header("📊 Client Proposal Mockup")

    # Use cleaned data if available, else raw
    proposal_df = st.session_state.cleaned_df if st.session_state.cleaned_df is not None else raw_df

    if st.session_state.cleaned_df is None:
        st.info("💡 Run the **Auto-Cleaner** first for best results. Using raw data for preview.")

    detected = auto_detect_columns(proposal_df)
    date_col = detected["date_col"]
    cat_col  = detected["cat_col"]
    num_col  = detected["num_col"]

    # Let user override column selection
    with st.expander("⚙️ Column Detection Override", expanded=False):
        all_cols = ["(none)"] + list(proposal_df.columns)
        date_sel = st.selectbox("Date column", all_cols, index=all_cols.index(date_col) if date_col in all_cols else 0)
        cat_sel  = st.selectbox("Category column", all_cols, index=all_cols.index(cat_col) if cat_col in all_cols else 0)
        num_sel  = st.selectbox("Numeric / Revenue column", all_cols, index=all_cols.index(num_col) if num_col in all_cols else 0)
        date_col = None if date_sel == "(none)" else date_sel
        cat_col  = None if cat_sel  == "(none)" else cat_sel
        num_col  = None if num_sel  == "(none)" else num_sel

    kpi_dict, trend_df, pareto_df = build_proposal_metrics(proposal_df, date_col, cat_col, num_col)

    # ---- 3-KPI Banner ----
    st.subheader("📌 Executive KPI Banner")
    k1, k2, k3 = st.columns(3)
    with k1:
        st.markdown(f"""
        <div class="kpi-card">
          <div class="kpi-label">Total Revenue</div>
          <div class="kpi-value">${kpi_dict['total_revenue']:,.2f}</div>
        </div>""", unsafe_allow_html=True)
    with k2:
        st.markdown(f"""
        <div class="kpi-card">
          <div class="kpi-label">Record Count</div>
          <div class="kpi-value">{kpi_dict['record_count']:,}</div>
        </div>""", unsafe_allow_html=True)
    with k3:
        st.markdown(f"""
        <div class="kpi-card">
          <div class="kpi-label">Top Category</div>
          <div class="kpi-value" style="font-size:1.4rem">{kpi_dict['top_category']}</div>
        </div>""", unsafe_allow_html=True)

    st.markdown("---")

    chart_col1, chart_col2 = st.columns([1, 1])

    # ---- Trend Chart ----
    with chart_col1:
        st.subheader("📈 Revenue Trend Over Time")
        if trend_df.empty or len(trend_df) < 2:
            st.info("Not enough time-series data for a trend chart. Ensure a date column is detected.")
        else:
            fig_trend = go.Figure()
            fig_trend.add_trace(go.Scatter(
                x=trend_df["Period"],
                y=trend_df["Value"],
                mode="lines+markers",
                name="Revenue",
                line=dict(color="#7C3AED", width=2.5),
                marker=dict(size=7, color="#A78BFA"),
                fill="tozeroy",
                fillcolor="rgba(124,58,237,0.12)",
            ))
            fig_trend.update_layout(
                height=350,
                plot_bgcolor="#0F0F1A",
                paper_bgcolor="#0F0F1A",
                font_color="#E2E8F0",
                xaxis=dict(gridcolor="#1E293B", title=date_col or "Period"),
                yaxis=dict(gridcolor="#1E293B", title=num_col or "Value"),
                margin=dict(l=10, r=10, t=30, b=10),
            )
            st.plotly_chart(fig_trend, use_container_width=True)

    # ---- Pareto Chart ----
    with chart_col2:
        st.subheader("📊 80/20 Pareto — Category Concentration")
        if pareto_df.empty:
            st.info("No category column detected for Pareto analysis.")
        else:
            fig_pareto = go.Figure()
            fig_pareto.add_trace(go.Bar(
                x=pareto_df["Category"],
                y=pareto_df["Value"],
                name=num_col or "Value",
                marker_color="#7C3AED",
                opacity=0.85,
            ))
            fig_pareto.add_trace(go.Scatter(
                x=pareto_df["Category"],
                y=pareto_df["Cumulative %"],
                name="Cumulative %",
                yaxis="y2",
                mode="lines+markers",
                line=dict(color="#F59E0B", width=2),
                marker=dict(size=6),
            ))
            # 80% reference line
            fig_pareto.add_hline(
                y=80, yref="y2", line_dash="dot",
                line_color="#34D399", annotation_text="80%",
                annotation_position="top right",
            )
            fig_pareto.update_layout(
                height=350,
                plot_bgcolor="#0F0F1A",
                paper_bgcolor="#0F0F1A",
                font_color="#E2E8F0",
                xaxis=dict(gridcolor="#1E293B", title=cat_col or "Category"),
                yaxis=dict(gridcolor="#1E293B", title=num_col or "Value"),
                yaxis2=dict(
                    title="Cumulative %",
                    overlaying="y",
                    side="right",
                    range=[0, 110],
                    gridcolor="#1E293B",
                    ticksuffix="%",
                ),
                legend=dict(orientation="h", y=1.12),
                margin=dict(l=10, r=60, t=30, b=10),
                barmode="overlay",
            )
            st.plotly_chart(fig_pareto, use_container_width=True)

    # ---- Column detection summary ----
    with st.expander("🔎 Auto-Detected Column Mapping"):
        st.json({
            "date_column": date_col,
            "category_column": cat_col,
            "numeric_column": num_col,
        })
