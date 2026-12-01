# US Macro Dashboard for Personal Investors

**Country:** United States
**Question:** What is inflation doing to my purchasing power, and what are rates, housing, jobs and growth signaling about the investing environment?

A static dashboard that refreshes itself twice a day with GitHub Actions and is published on GitHub Pages. It has 7 indicators and a rules-based "economic regime" summary at the top.

| # | Indicator | Series (FRED ID) | Original source | Frequency | Transformation |
|---|---|---|---|---|---|
| 1 | Consumer price inflation | CPI-U all items `CPIAUCNS`, core `CPILFENS` | BLS | Monthly | 12-month % change (NSA) |
| 2 | Healthcare inflation | CPI-U medical care `CPIMEDNS` vs all items | BLS | Monthly | 12-month % change (NSA) |
| 3 | Energy | CPI-U energy `CPIENGNS`; regular gasoline `GASREGW` | BLS; EIA | Monthly; weekly | 12-month % change; $/gal level |
| 4 | Treasury yield curve | `DGS1MO`…`DGS30`, `T10Y2Y`, 10-yr TIPS `DFII10` | U.S. Treasury | Daily | None (curve snapshot vs. 1 year earlier; spread) |
| 5 | Home prices vs. rents | FHFA purchase-only HPI `HPIPONM226S`; CPI rent `CUSR0000SEHA`; CPI `CPIAUCSL`; 30-yr mortgage `MORTGAGE30US` | FHFA; BLS; Freddie Mac | Monthly; weekly | Rebased Jan 2000 = 100; real HPI = HPI ÷ CPI; price-to-rent = HPI ÷ rent |
| 6 | Unemployment and underemployment | U-3 `UNRATE`, U-6 `U6RATE` | BLS (CPS) | Monthly | None |
| 7 | Growth and wealth distribution | Real GDP per capita `A939RX0Q048SBEA`; net-worth shares `WFRBST01134`, `WFRBSN09161`, `WFRBSN40188`, `WFRBSB50215` | BEA; Federal Reserve Board (DFA) | Quarterly | None |

Recession shading uses NBER dates (`USREC`). Sample period: January 2000 to the latest observation. All values are in USD or USD-based indexes. No exchange-rate series are used, so no FX quotation convention applies.

## How it works

```
scripts/build_dashboard.py   fetch 30 FRED series -> transforms -> regime -> docs/index.html + docs/data.json
scripts/template.html        page layout and charts (Plotly); data is injected at build time
scripts/verify_sources.py    compares the latest value of each series with the ORIGINAL publisher
.github/workflows/refresh.yml  runs both scripts at 14:00 and 23:00 UTC and commits the results
logs/refresh_log.csv         one row per refresh attempt (timestamp, status, latest observation dates)
verification/                latest source-verification report (.md and .csv)
```

- Uses only the Python standard library, so there is nothing to install. No API keys are needed.
- **The refresh is all-or-nothing.** If any series fails to download, the page is left unchanged, a `FAILED` row is logged, and the job is marked failed. So "Last successful refresh" on the page only changes after a complete refresh.
- The page shows the **last successful refresh** (date and time, UTC and local) separately from each series' **latest observation date**. The observation dates are in each card's "Sources, units and latest observations" table and under the stat tiles.

## Run locally

```bash
python3 scripts/build_dashboard.py
```

```bash
python3 scripts/verify_sources.py
```

```bash
python3 -m http.server 8765 --directory docs
```

Then open http://localhost:8765. You can also open `docs/index.html` directly, since the data is embedded in the page.

## Hosting

The repository is public. The dashboard is hosted on **Streamlit Community Cloud** with [streamlit_app.py](streamlit_app.py), which serves `docs/index.html`.

- **Refresh:** GitHub Actions rebuilds `docs/index.html` twice a day and commits it. Streamlit redeploys automatically on every push, so the hosted page always shows the latest successful refresh.
- **Manual refresh:** Actions → *Refresh dashboard* → *Run workflow*.
- **Setup (one time):** on share.streamlit.io, choose *Create app*, pick this repository, branch `main`, main file `streamlit_app.py`, then *Deploy*.
- **GitHub Pages:** the same page is also live at https://keytone1234.github.io/us-macro-dashboard/ (served from `main` → `/docs`). It updates within a minute or two of each refresh commit.

## Known data issue

BLS did not collect October 2025 data (CPI and the household survey) because of the federal government shutdown. That month is blank in FRED and on the dashboard, and the 12-month CPI change for October 2026 is also blank because it would use October 2025 as its base. The gap is shown, not filled in.

*Educational class project, not investment advice.*
