# Freelance Client Audit & Proposal Mockup Studio

> **A reusable, self-contained data audit engine and proposal mockup builder for freelance analytics consultants.**

---

## 🎯 Business Problem

Freelance data analysts frequently receive client datasets that are messy, inconsistently formatted, and poorly documented. Manually profiling, cleaning, and presenting preliminary findings wastes hours of billable time. This studio automates the entire first-engagement workflow:

1. **Audit** the client's raw data in seconds
2. **Clean** it with one click and query it in live SQL
3. **Mock up** a polished client proposal with auto-detected KPIs and charts — ready to screenshot and share

---

## 🏗️ Architecture

```
freelance_client_audit_studio/
├── app.py                      # Streamlit entrypoint (Port 8521)
├── requirements.txt            # Pinned dependencies
├── src/
│   ├── sample_data.py          # Messy demo dataset generator
│   ├── auditor.py              # Schema & health audit logic (IQR outliers, null %)
│   ├── cleaner.py              # Multi-format date parser, currency stripper, deduper
│   ├── sql_sandbox.py          # In-memory SQLite loader & query runner
│   └── proposal.py             # Column auto-detector, KPI/trend/Pareto builder
├── tests/
│   └── test_audit_studio.py    # 9 unit tests (sample, cleaner, SQL, proposal)
└── data/                       # Optional local data drop zone (gitignored)
```

**Data flow:**
```
Upload / Demo Sample → Raw DataFrame
       ↓
  [Tab 1] Auditor   → Health score, null heatmap, outlier warnings
       ↓
  [Tab 2] Cleaner   → Cleaned df + Change log → SQLite → Live SQL queries
       ↓
  [Tab 3] Proposal  → Auto-detected KPIs → 3-banner + Trend chart + Pareto chart
```

No external database, no cloud dependency — everything runs in-process.

---

## 📊 KPI Outcomes

| Metric | Target |
|--------|--------|
| Data Health Score | 0–100% composite (null %, dup %, outlier count) |
| Null % per column | Surfaced in schema table with colour gradient |
| Duplicate row count | Auto-removed by cleaner |
| Outlier count (IQR) | Flagged with fence values and row-level values |
| Total Revenue | Auto-summed from detected numeric column |
| Top Category | Category with highest cumulative revenue |
| Pareto coverage | Which categories drive 80% of revenue |

---

## 🚀 Running Locally

```bash
cd freelance_client_audit_studio
pip install -r requirements.txt
streamlit run app.py --server.port 8521
```

Then open **http://localhost:8521** in your browser.

---

## 🧪 Running Tests

```bash
python -m unittest discover -s tests -v
# Expected: 9 tests, all PASS
```

---

## 📦 Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| streamlit | 1.67.0 | Web UI framework |
| plotly | 7.2.0 | Interactive charts |
| pandas | 3.1.1 | DataFrame operations |
| numpy | 2.5.5 | Numerical utilities |
| openpyxl | 3.1.5 | Excel file reading |

*SQLite is part of Python's standard library — no installation needed.*
