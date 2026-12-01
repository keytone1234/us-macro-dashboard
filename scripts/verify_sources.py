#!/usr/bin/env python3
"""
Cross-check the dashboard against ORIGINAL publishers (not FRED).

For every series on the dashboard, take the latest observation the dashboard
shows (docs/data.json) and compare it with the value published by the
original agency for the same date:

  BLS        Public Data API v2            (CPI series, U-3, U-6)
  Treasury   Daily Treasury Par Yield / Real Yield Curve CSV
  FHFA       Monthly purchase-only HPI workbook (USA, SA column)
  EIA        Weekly U.S. regular gasoline retail price table
  Freddie    PMMS historical weekly workbook (30-yr FRM)
  BEA        NIPA flat file NipaDataQ.txt (series A939RX = real GDP per capita)
  Fed Board  Distributional Financial Accounts zip (net worth shares)

Also re-derives one TRANSFORMED value (headline CPI 12-month % change) from
BLS index levels. Writes verification/verification_report.md and .csv.
Standard library only.
"""
from __future__ import annotations

import csv
import io
import json
import re
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "verification"
DATA = json.loads((ROOT / "docs" / "data.json").read_text())
TOL = 0.006  # values are published to 2-3 decimals; allow rounding only


def get(url, data=None, headers=None, timeout=120):
    # Some agency sites (Freddie Mac, Federal Reserve Board) reject Python's default agent
    h = {"User-Agent": "Mozilla/5.0 (compatible; data-verifier/1.0)"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def excel_date(serial) -> str:
    return (date(1899, 12, 30) + timedelta(days=int(float(serial)))).isoformat()


def xlsx_rows(blob: bytes):
    """Minimal .xlsx reader (first sheet) -> list of {col_letter: value}."""
    z = zipfile.ZipFile(io.BytesIO(blob))
    ss = []
    if "xl/sharedStrings.xml" in z.namelist():
        x = z.read("xl/sharedStrings.xml").decode()
        ss = [re.sub("<[^>]+>", "", s) for s in re.findall(r"<si>(.*?)</si>", x, re.S)]
    x = z.read("xl/worksheets/sheet1.xml").decode()
    rows = []
    for r in re.findall(r"<row[^>]*>(.*?)</row>", x, re.S):
        cells = {}
        for col, attrs, v in re.findall(r'<c r="([A-Z]+)\d+"([^>]*)>(?:<f>.*?</f>)?<v>([^<]*)</v>', r):
            cells[col] = ss[int(v)] if 't="s"' in attrs else v
        rows.append(cells)
    return rows


# --------------------------------------------------------------- dashboard values
meta = {}
for chart in DATA["charts"].values():
    for m in chart["meta"]:
        meta[m["id"]] = m

results = []


def check(fred_id, source, source_series, obs_date, source_value, url, note=""):
    m = meta[fred_id]
    dash = m["latest_value"]
    if m["latest_obs"] != obs_date:
        status = "DATE MISMATCH"
    elif source_value is None:
        status = "NOT FOUND"
    else:
        status = "MATCH" if abs(float(source_value) - float(dash)) <= TOL else "MISMATCH"
    results.append(dict(series=fred_id, name=m["name"], obs_date=m["latest_obs"], dashboard_value=dash,
                        source=source, source_series=source_series, source_date=obs_date,
                        source_value=source_value, status=status, source_url=url, note=note))
    print(f"  {status:<13} {fred_id:<16} {m['latest_obs']}  dashboard={dash}  source={source_value}")


# --------------------------------------------------------------- BLS
print("BLS API ...")
BLS = {"CPIAUCNS": "CUUR0000SA0", "CPILFENS": "CUUR0000SA0L1E", "CPIMEDNS": "CUUR0000SAM",
       "CPIENGNS": "CUUR0000SA0E", "CUSR0000SEHA": "CUSR0000SEHA", "CPIAUCSL": "CUSR0000SA0",
       "UNRATE": "LNS14000000", "U6RATE": "LNS13327709"}
this_year = datetime.now(timezone.utc).year
payload = json.dumps({"seriesid": list(BLS.values()), "startyear": str(this_year - 1), "endyear": str(this_year)}).encode()
bls = json.loads(get("https://api.bls.gov/publicAPI/v2/timeseries/data/", payload, {"Content-Type": "application/json"}))
bls_vals = {}
for s in bls["Results"]["series"]:
    bls_vals[s["seriesID"]] = {f"{d['year']}-{d['period'][1:]}-01": float(d["value"])
                               for d in s["data"] if d["period"].startswith("M") and d["value"] not in ("-", "")}
for fid, bid in BLS.items():
    d = meta[fid]["latest_obs"]
    check(fid, "BLS Public Data API v2", bid, d, bls_vals[bid].get(d),
          f"https://data.bls.gov/timeseries/{bid}")

# Transformation check: headline CPI 12-month % change, re-derived from BLS index levels
hl = [p for p in DATA["charts"]["inflation"]["series"]["headline"] if p[1] is not None][-1]
y, mth, _ = hl[0].split("-")
prev = f"{int(y) - 1}-{mth}-01"
src_yoy = round((bls_vals["CUUR0000SA0"][hl[0]] / bls_vals["CUUR0000SA0"][prev] - 1) * 100, 2)
st = "MATCH" if abs(src_yoy - hl[1]) <= 0.011 else "MISMATCH"
results.append(dict(series="CPI 12-mo % (transformed)", name="Headline CPI YoY shown on dashboard", obs_date=hl[0],
                    dashboard_value=hl[1], source="Re-derived from BLS CUUR0000SA0 levels", source_series="CUUR0000SA0",
                    source_date=f"{hl[0]} vs {prev}", source_value=src_yoy, status=st,
                    source_url="https://data.bls.gov/timeseries/CUUR0000SA0", note="checks the YoY transformation"))
print(f"  {st:<13} CPI YoY transform  {hl[0]}  dashboard={hl[1]}  source={src_yoy}")

# --------------------------------------------------------------- Treasury
print("Treasury ...")
TCOL = {"DGS1MO": "1 Mo", "DGS3MO": "3 Mo", "DGS6MO": "6 Mo", "DGS1": "1 Yr", "DGS2": "2 Yr", "DGS3": "3 Yr",
        "DGS5": "5 Yr", "DGS7": "7 Yr", "DGS10": "10 Yr", "DGS20": "20 Yr", "DGS30": "30 Yr"}


def treasury(kind, year):
    url = (f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
           f"{year}/all?type={kind}&field_tdr_date_value={year}&page&_format=csv")
    rows = list(csv.DictReader(io.StringIO(get(url).decode("utf-8-sig"))))
    return {datetime.strptime(r["Date"], "%m/%d/%Y").date().isoformat(): r for r in rows}, url


nom, nom_url = treasury("daily_treasury_yield_curve", this_year)
for fid, col in TCOL.items():
    d = meta[fid]["latest_obs"]
    v = nom.get(d, {}).get(col)
    check(fid, "U.S. Treasury Daily Par Yield Curve", col, d, float(v) if v else None, nom_url)
d = meta["T10Y2Y"]["latest_obs"]
row = nom.get(d)
spread = round(float(row["10 Yr"]) - float(row["2 Yr"]), 2) if row else None
check("T10Y2Y", "U.S. Treasury Daily Par Yield Curve", "10 Yr minus 2 Yr", d, spread, nom_url, "spread computed from Treasury yields")
real, real_url = treasury("daily_treasury_real_yield_curve", this_year)
d = meta["DFII10"]["latest_obs"]
v = real.get(d, {}).get("10 YR")
check("DFII10", "U.S. Treasury Daily Par Real Yield Curve", "10 YR", d, float(v) if v else None, real_url)

# --------------------------------------------------------------- FHFA
print("FHFA ...")
url = "https://www.fhfa.gov/hpi/download/monthly/hpi_po_monthly_hist.xlsx"
rows = xlsx_rows(get(url))
hdr = next(r for r in rows if r.get("A") == "Month")
col = next(c for c, v in hdr.items() if v.startswith("USA") and "(SA)" in v)
fhfa = {excel_date(r["A"]): float(r[col]) for r in rows if r.get("A", "").replace(".", "").isdigit() and col in r}
d = meta["HPIPONM226S"]["latest_obs"]
check("HPIPONM226S", "FHFA monthly purchase-only HPI workbook", "USA (SA)", d, fhfa.get(d), url)

# --------------------------------------------------------------- EIA
print("EIA ...")
url = "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=EMM_EPMR_PTE_NUS_DPG&f=W"
html = get(url).decode("latin-1")
eia = {}
for ym, body in re.findall(r"class='B6'>(?:&nbsp;)*(\d{4}-\w{3})</td>(.*?)</tr>", html, re.S):
    year = int(ym[:4])
    for md, val in re.findall(r"class='B5'>(\d\d/\d\d)&nbsp;</td>\s*<td class='B3'>([\d.]+)", body):
        mo, dy = map(int, md.split("/"))
        eia[date(year, mo, dy).isoformat()] = float(val)
d = meta["GASREGW"]["latest_obs"]
check("GASREGW", "EIA weekly retail gasoline prices", "EMM_EPMR_PTE_NUS_DPG", d, eia.get(d), url)

# --------------------------------------------------------------- Freddie Mac
print("Freddie Mac ...")
url = "https://www.freddiemac.com/pmms/docs/historicalweeklydata.xlsx"
pm = {excel_date(r["A"]): float(r["B"]) for r in xlsx_rows(get(url))
      if r.get("A", "").replace(".", "").isdigit() and r.get("B")}
d = meta["MORTGAGE30US"]["latest_obs"]
check("MORTGAGE30US", "Freddie Mac PMMS historical weekly data", "30 yr FRM", d, pm.get(d), url)

# --------------------------------------------------------------- BEA
print("BEA ...")
url = "https://apps.bea.gov/national/Release/TXT/NipaDataQ.txt"
d = meta["A939RX0Q048SBEA"]["latest_obs"]
q = f"{d[:4]}Q{(int(d[5:7]) - 1) // 3 + 1}"
val = None
for line in get(url, timeout=300).decode("latin-1").splitlines():
    if line.startswith(f"A939RX,{q},"):
        val = float(line.split(",", 2)[2].strip('"').replace(",", ""))
check("A939RX0Q048SBEA", "BEA NIPA flat file (Table 7.1)", f"A939RX {q}", d, val, url)

# --------------------------------------------------------------- Fed DFA
print("Federal Reserve DFA ...")
url = "https://www.federalreserve.gov/releases/z1/dataviz/download/zips/dfa.zip"
z = zipfile.ZipFile(io.BytesIO(get(url)))
dfa = {}
for r in csv.DictReader(io.StringIO(z.read("dfa-networth-shares.csv").decode("utf-8-sig"))):
    dfa[(r["Date"], r["Category"])] = float(r["Net worth"])
DFA = {"WFRBST01134": (["TopPt1", "RemainingTop1"], "Top 1% = TopPt1 + RemainingTop1"),
       "WFRBSN09161": (["Next9"], ""), "WFRBSN40188": (["Next40"], ""), "WFRBSB50215": (["Bottom50"], "")}
for fid, (cats, note) in DFA.items():
    d = meta[fid]["latest_obs"]
    qd = f"{d[:4]}:Q{(int(d[5:7]) - 1) // 3 + 1}"
    vals = [dfa.get((qd, c)) for c in cats]
    v = round(sum(vals), 2) if None not in vals else None
    check(fid, "Federal Reserve DFA (dfa-networth-shares.csv)", "+".join(cats) + f" {qd}", d, v, url, note)

# --------------------------------------------------------------- write report
OUT.mkdir(exist_ok=True)
now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
with (OUT / "verification_results.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
    w.writeheader()
    w.writerows(results)
n_ok = sum(r["status"] == "MATCH" for r in results)
lines = [f"# Source verification report", "",
         f"Run: **{now}** · Dashboard refresh checked: **{DATA['refreshed_utc']}** · "
         f"Result: **{n_ok}/{len(results)} checks match**", "",
         "Each row compares the latest value shown on the dashboard (retrieved via FRED) with the value "
         "downloaded directly from the original publisher for the same date.", "",
         "| Series | Obs. date | Dashboard | Original source | Source value | Status |", "|---|---|---|---|---|---|"]
for r in results:
    lines.append(f"| `{r['series']}` {r['name']} | {r['obs_date']} | {r['dashboard_value']} | "
                 f"[{r['source']}]({r['source_url']}) ({r['source_series']}) | {r['source_value']} | {r['status']} |")
lines += ["", "`USREC` (NBER recession shading) is checked by hand against the NBER business-cycle "
          "chronology; see VERIFICATION.md."]
(OUT / "verification_report.md").write_text("\n".join(lines) + "\n")
print(f"\n{n_ok}/{len(results)} checks match. Report: verification/verification_report.md")
