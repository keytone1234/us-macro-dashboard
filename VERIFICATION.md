# Evidence of verification

## 1. Data checks against original sources

The dashboard retrieves every series through FRED (Federal Reserve Bank of St. Louis). To confirm FRED reproduces the original releases faithfully, `scripts/verify_sources.py` downloads the **same observation directly from each original publisher** and compares it with the value shown on the dashboard. It runs after every scheduled refresh. The full table, with links to each source, is in [verification/verification_report.md](verification/verification_report.md), and the raw results are in [verification/verification_results.csv](verification/verification_results.csv).

**Result of the run on 2026-12-01 01:47 UTC: 30 of 30 checks match.**

| Indicator | Series checked | Obs. date | Dashboard | Original source (retrieved directly) | Source value | Result |
|---|---|---|---|---|---|---|
| Inflation | CPI-U all items, NSA (`CPIAUCNS`) | Oct 2026 | 337.511 | BLS API, `CUUR0000SA0` | 337.511 | ✅ |
| Inflation | CPI-U core, NSA (`CPILFENS`) | Oct 2026 | 339.921 | BLS API, `CUUR0000SA0L1E` | 339.921 | ✅ |
| Inflation (transformed) | Headline CPI 12-month % change | Sep 2026 | 3.74% | Re-derived from BLS `CUUR0000SA0` levels (Sep 2026 ÷ Sep 2025) | 3.74% | ✅ |
| Healthcare | CPI-U medical care, NSA (`CPIMEDNS`) | Oct 2026 | 595.467 | BLS API, `CUUR0000SAM` | 595.467 | ✅ |
| Energy | CPI-U energy, NSA (`CPIENGNS`) | Oct 2026 | 340.061 | BLS API, `CUUR0000SA0E` | 340.061 | ✅ |
| Energy | Regular gasoline (`GASREGW`) | Nov 23, 2026 | $3.642 | EIA weekly retail price table | $3.642 | ✅ |
| Yield curve | 1M, 3M, 6M, 1Y, 2Y, 3Y, 5Y, 7Y, 10Y, 20Y, 30Y (`DGS*`) | Nov 27, 2026 | 4.27 … 5.33 | Treasury Daily Par Yield Curve CSV | identical (11/11) | ✅ |
| Yield curve | 10y−2y spread (`T10Y2Y`) | Nov 30, 2026 | 0.19 | Treasury CSV: 4.93 − 4.74 | 0.19 | ✅ |
| Yield curve | 10-yr TIPS real yield (`DFII10`) | Nov 27, 2026 | 2.79 | Treasury Daily Par Real Yield Curve CSV | 2.79 | ✅ |
| Housing | FHFA purchase-only HPI, SA (`HPIPONM226S`) | Sep 2026 | 444.44 | FHFA monthly HPI workbook, "USA (SA)" | 444.44 | ✅ |
| Housing | CPI rent of primary residence, SA (`CUSR0000SEHA`) | Oct 2026 | 451.337 | BLS API | 451.337 | ✅ |
| Housing | CPI-U all items, SA (`CPIAUCSL`, deflator) | Oct 2026 | 337.476 | BLS API, `CUSR0000SA0` | 337.476 | ✅ |
| Housing | 30-yr mortgage rate (`MORTGAGE30US`) | Nov 25, 2026 | 7.21 | Freddie Mac PMMS weekly workbook | 7.21 | ✅ |
| Labor | U-3 (`UNRATE`) | Oct 2026 | 4.1 | BLS API, `LNS14000000` | 4.1 | ✅ |
| Labor | U-6 (`U6RATE`) | Oct 2026 | 7.9 | BLS API, `LNS13327709` | 7.9 | ✅ |
| Growth | Real GDP per capita (`A939RX0Q048SBEA`) | 2026 Q3 | 71,909 | BEA NIPA flat file, series `A939RX` | 71,909 | ✅ |
| Distribution | Top 1% net-worth share (`WFRBST01134`) | 2026 Q2 | 32.5 | Fed DFA `dfa-networth-shares.csv`: TopPt1 (15.0) + RemainingTop1 (17.5) | 32.5 | ✅ |
| Distribution | 90th–99th (`WFRBSN09161`) | 2026 Q2 | 36.4 | Fed DFA, "Next9" | 36.4 | ✅ |
| Distribution | 50th–90th (`WFRBSN40188`) | 2026 Q2 | 28.8 | Fed DFA, "Next40" | 28.8 | ✅ |
| Distribution | Bottom 50% (`WFRBSB50215`) | 2026 Q2 | 2.3 | Fed DFA, "Bottom50" | 2.3 | ✅ |

**Manual check: recession shading (`USREC`).** The dashboard shades April–November 2001, January 2008–June 2009 and March–April 2020. These match the NBER business-cycle chronology (https://www.nber.org/research/data/us-business-cycle-expansions-and-contractions): peaks in March 2001, December 2007 and February 2020; troughs in November 2001, June 2009 and April 2020. Shading starts the month after each peak and ends at the trough, which is FRED's convention.

### Data-quality finding during verification

Every BLS series is **blank for October 2025**. BLS did not collect CPI or household-survey data that month because of the federal government shutdown. The dashboard keeps this as a visible gap rather than interpolating, and explains it on the inflation and labor cards. One consequence: the 12-month CPI change for **October 2026** can't be computed the standard way, because its base month is missing. The latest 12-month change shown is therefore **September 2026**, while the latest index level is October 2026.

## 2. Automated refresh

- **Schedule:** `.github/workflows/refresh.yml` runs at 14:00 and 23:00 UTC every day, and on demand through the "Run workflow" button.
- **Steps:** fetch all 30 series, rebuild the page, run source verification, then commit `docs/`, `logs/` and `verification/`. GitHub Pages then serves the updated page.
- **Two separate timestamps on the page:** "Last successful refresh" (set by the job, shown in UTC and local time) and each series' "Latest observation" date (in each card's sources table and under the stat tiles).
- **Failure handling:** if any series fails to download, the page is not overwritten and a `FAILED` row is logged. The "last successful refresh" time therefore always reflects a complete refresh.

### Refresh log ([logs/refresh_log.csv](logs/refresh_log.csv))

```
refresh_utc,status,series_ok,series_total,latest_CPI,latest_UNRATE,latest_DGS10,latest_HPI,latest_GDPpc,latest_DFA,note
2026-12-01T01:36:59Z,OK,30,30,2026-10-01=337.511,2026-10-01=4.1,2026-11-27=4.94,2026-09-01=444.44,2026-07-01=71909.0,2026-04-01=32.5,regime=Overheating; took 22s
2026-12-01T01:38:44Z,OK,30,30,2026-10-01=337.511,2026-10-01=4.1,2026-11-27=4.94,2026-09-01=444.44,2026-07-01=71909.0,2026-04-01=32.5,regime=Overheating; took 7s
2026-12-01T01:39:30Z,OK,30,30,2026-10-01=337.511,2026-10-01=4.1,2026-11-27=4.94,2026-09-01=444.44,2026-07-01=71909.0,2026-04-01=32.5,regime=Overheating; took 7s
2026-12-01T01:47:04Z,OK,30,30,2026-10-01=337.511,2026-10-01=4.1,2026-11-27=4.94,2026-09-01=444.44,2026-07-01=71909.0,2026-04-01=32.5,regime=Overheating; took 21s
2026-12-01T01:48:30Z,OK,30,30,2026-10-01=337.511,2026-10-01=4.1,2026-11-27=4.94,2026-09-01=444.44,2026-07-01=71909.0,2026-04-01=32.5,regime=Overheating; took 6s
```

These five local refreshes succeeded with identical values because no agency released new data between them. As the assignment notes, a successful refresh doesn't need to produce different values. Once the repository is on GitHub, the scheduled runs append rows here automatically. **Add a screenshot** of a green run under the repository's *Actions* tab as the scheduled-refresh evidence.
