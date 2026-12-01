#!/usr/bin/env python3
"""
US Macro Dashboard for Personal Investors: data refresh + page build.

Downloads every series from FRED (Federal Reserve Bank of St. Louis), which
redistributes the original releases from BLS, U.S. Treasury, FHFA, EIA,
Freddie Mac, BEA and the Federal Reserve Board. Computes transformations,
the regime summary, and writes:

  docs/data.json         all processed series + metadata
  docs/index.html        the dashboard (data embedded, works offline too)
  logs/refresh_log.csv   one row per refresh attempt (evidence of refresh)

Standard library only, so it runs anywhere (including GitHub Actions)
with no dependencies. If ANY series fails to download, nothing is
overwritten and the script exits non-zero, so the "last successful
refresh" timestamp on the page only ever reflects a complete refresh.
"""
from __future__ import annotations

import csv
import io
import json
import sys
import time
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
LOGS = ROOT / "logs"
TEMPLATE = ROOT / "scripts" / "template.html"

FETCH_START = "1999-01-01"   # one extra year so YoY changes start in 2000
SAMPLE_START = "2000-01-01"  # displayed sample period
FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={id}&cosd={start}"
FRED_PAGE = "https://fred.stlouisfed.org/series/{id}"

# id -> metadata. "source" is the ORIGINAL publisher; FRED is the retrieval channel.
SERIES = {
    # Inflation (NSA, matching how BLS reports official 12-month changes)
    "CPIAUCNS": dict(name="CPI-U: All items", units="Index 1982-84=100, NSA", freq="Monthly",
                     source="U.S. Bureau of Labor Statistics (BLS)", source_url="https://www.bls.gov/cpi/"),
    "CPILFENS": dict(name="CPI-U: All items less food & energy (core)", units="Index 1982-84=100, NSA", freq="Monthly",
                     source="U.S. Bureau of Labor Statistics (BLS)", source_url="https://www.bls.gov/cpi/"),
    "CPIMEDNS": dict(name="CPI-U: Medical care", units="Index 1982-84=100, NSA", freq="Monthly",
                     source="U.S. Bureau of Labor Statistics (BLS)", source_url="https://www.bls.gov/cpi/"),
    "CPIENGNS": dict(name="CPI-U: Energy", units="Index 1982-84=100, NSA", freq="Monthly",
                     source="U.S. Bureau of Labor Statistics (BLS)", source_url="https://www.bls.gov/cpi/"),
    "GASREGW": dict(name="Regular gasoline, U.S. retail price", units="U.S. dollars per gallon", freq="Weekly",
                    source="U.S. Energy Information Administration (EIA)", source_url="https://www.eia.gov/petroleum/gasdiesel/"),
    # Rates (Treasury par yield curve, constant maturity)
    **{sid: dict(name=f"Treasury constant maturity, {lbl}", units="Percent per annum", freq="Daily (business days)",
                 source="U.S. Department of the Treasury",
                 source_url="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve")
       for sid, lbl in [("DGS1MO", "1-month"), ("DGS3MO", "3-month"), ("DGS6MO", "6-month"), ("DGS1", "1-year"),
                        ("DGS2", "2-year"), ("DGS3", "3-year"), ("DGS5", "5-year"), ("DGS7", "7-year"),
                        ("DGS10", "10-year"), ("DGS20", "20-year"), ("DGS30", "30-year")]},
    "T10Y2Y": dict(name="10-year minus 2-year Treasury spread", units="Percentage points", freq="Daily (business days)",
                   source="U.S. Treasury yields; spread computed by FRB St. Louis",
                   source_url="https://home.treasury.gov/resource-center/data-chart-center/interest-rates"),
    "DFII10": dict(name="10-year TIPS (real) yield", units="Percent per annum", freq="Daily (business days)",
                   source="U.S. Department of the Treasury",
                   source_url="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_real_yield_curve"),
    # Housing
    "HPIPONM226S": dict(name="FHFA Purchase-Only House Price Index, U.S.", units="Index Jan 1991=100, SA", freq="Monthly",
                        source="Federal Housing Finance Agency (FHFA)", source_url="https://www.fhfa.gov/data/hpi"),
    "CUSR0000SEHA": dict(name="CPI-U: Rent of primary residence", units="Index 1982-84=100, SA", freq="Monthly",
                         source="U.S. Bureau of Labor Statistics (BLS)", source_url="https://www.bls.gov/cpi/"),
    "CPIAUCSL": dict(name="CPI-U: All items (SA), used to deflate home prices", units="Index 1982-84=100, SA", freq="Monthly",
                     source="U.S. Bureau of Labor Statistics (BLS)", source_url="https://www.bls.gov/cpi/"),
    "MORTGAGE30US": dict(name="30-year fixed mortgage rate average", units="Percent", freq="Weekly (Thursday)",
                         source="Freddie Mac Primary Mortgage Market Survey", source_url="https://www.freddiemac.com/pmms"),
    # Labor
    "UNRATE": dict(name="Unemployment rate (U-3)", units="Percent of labor force, SA", freq="Monthly",
                   source="U.S. Bureau of Labor Statistics (BLS), Current Population Survey", source_url="https://www.bls.gov/cps/"),
    "U6RATE": dict(name="U-6: Unemployed + marginally attached + part-time for economic reasons",
                   units="Percent of labor force + marginally attached, SA", freq="Monthly",
                   source="U.S. Bureau of Labor Statistics (BLS), Current Population Survey", source_url="https://www.bls.gov/cps/"),
    # Growth & distribution
    "A939RX0Q048SBEA": dict(name="Real GDP per capita", units="Chained 2017 dollars, SAAR", freq="Quarterly",
                            source="U.S. Bureau of Economic Analysis (BEA)", source_url="https://www.bea.gov/data/gdp/gross-domestic-product"),
    "WFRBST01134": dict(name="Share of net worth: Top 1%", units="Percent of total household net worth", freq="Quarterly",
                        source="Federal Reserve Board, Distributional Financial Accounts", source_url="https://www.federalreserve.gov/releases/z1/dataviz/dfa/"),
    "WFRBSN09161": dict(name="Share of net worth: 90th-99th percentile", units="Percent of total household net worth", freq="Quarterly",
                        source="Federal Reserve Board, Distributional Financial Accounts", source_url="https://www.federalreserve.gov/releases/z1/dataviz/dfa/"),
    "WFRBSN40188": dict(name="Share of net worth: 50th-90th percentile", units="Percent of total household net worth", freq="Quarterly",
                        source="Federal Reserve Board, Distributional Financial Accounts", source_url="https://www.federalreserve.gov/releases/z1/dataviz/dfa/"),
    "WFRBSB50215": dict(name="Share of net worth: Bottom 50%", units="Percent of total household net worth", freq="Quarterly",
                        source="Federal Reserve Board, Distributional Financial Accounts", source_url="https://www.federalreserve.gov/releases/z1/dataviz/dfa/"),
    # Context
    "USREC": dict(name="NBER recession indicator", units="1 = recession month", freq="Monthly",
                  source="National Bureau of Economic Research (via FRED)", source_url="https://www.nber.org/research/business-cycle-dating"),
}

CURVE = [("1M", "DGS1MO", 1/12), ("3M", "DGS3MO", 0.25), ("6M", "DGS6MO", 0.5), ("1Y", "DGS1", 1),
         ("2Y", "DGS2", 2), ("3Y", "DGS3", 3), ("5Y", "DGS5", 5), ("7Y", "DGS7", 7),
         ("10Y", "DGS10", 10), ("20Y", "DGS20", 20), ("30Y", "DGS30", 30)]


# --------------------------------------------------------------------------- fetch
def fetch(series_id: str, retries: int = 4) -> list[tuple[str, float]]:
    url = FRED_CSV.format(id=series_id, start=FETCH_START)
    last_err = None
    for attempt in range(retries):
        try:
            # Use Python's default User-Agent: FRED's CDN stalls some custom agent strings.
            with urllib.request.urlopen(url, timeout=30) as r:
                text = r.read().decode("utf-8")
            rows = list(csv.reader(io.StringIO(text)))
            if not rows or rows[0][0] != "observation_date":
                raise ValueError(f"unexpected response header: {rows[0][:2] if rows else 'empty'}")
            # FRED marks missing values with "." or "" (e.g. market holidays, or the
            # October 2025 BLS gap caused by the federal government shutdown). Keep them
            # as None so charts show a gap instead of silently bridging it.
            out = [(d, None if v in ("", ".") else float(v)) for d, v in rows[1:]]
            if not valid(out):
                raise ValueError("no observations")
            return out
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{series_id}: {last_err}")


# --------------------------------------------------------------------------- transforms
def valid(obs):
    return [(d, v) for d, v in obs if v is not None]


def latest_valid(obs):
    return valid(obs)[-1]


def yoy(obs):
    """Percent change vs the same date one year earlier, matched by date.
    Returns None where either value is missing (keeps gaps visible)."""
    by_date = dict(valid(obs))
    out = []
    for d, v in obs:
        y, m, dd = d.split("-")
        prev = by_date.get(f"{int(y) - 1:04d}-{m}-{dd}")
        if v is not None and prev is not None:
            out.append((d, round((v / prev - 1) * 100, 2)))
        elif d >= SAMPLE_START:
            out.append((d, None))
    return out


def rebase(obs, base_date: str):
    base = dict(obs)[base_date]
    return [(d, None if v is None else round(v / base * 100, 2)) for d, v in obs]


def since(obs, start=SAMPLE_START):
    return [(d, v) for d, v in obs if d >= start]


def ratio(a, b):
    bd = dict(b)
    return [(d, v / bd[d] if v is not None and bd.get(d) is not None else None) for d, v in a if d in bd]


def value_on_or_before(obs, target: str):
    best = None
    for d, v in obs:
        if d <= target:
            best = (d, v)
        else:
            break
    return best


def recession_bands(usrec):
    bands, start = [], None
    for d, v in usrec:
        if v is None:
            continue
        if v == 1 and start is None:
            start = d
        if v == 0 and start is not None:
            bands.append([start, d])
            start = None
    if start is not None:
        bands.append([start, usrec[-1][0]])
    return [b for b in bands if b[1] >= SAMPLE_START]


def shift_date(d: str, years: int = 0, months: int = 0) -> str:
    y, m, dd = map(int, d.split("-"))
    total = y * 12 + (m - 1) + years * 12 + months
    y2, m2 = divmod(total, 12)
    return f"{y2:04d}-{m2 + 1:02d}-{min(dd, 28):02d}"


# --------------------------------------------------------------------------- regime
def regime(raw, t):
    """Transparent, rules-based classification. Rules are printed on the page."""
    # Inflation direction: core CPI YoY now vs 6 months earlier
    core = valid(t["core_yoy"])
    core_now_d, core_now = core[-1]
    core_6m = value_on_or_before(core, shift_date(core_now_d, months=-6))[1]
    core_chg = core_now - core_6m
    if core_chg > 0.1:
        infl_dir = "Rising"
    elif core_chg < -0.1:
        infl_dir = "Falling"
    else:
        infl_dir = "Flat"
    infl_hot = core_now > 2.5  # meaningfully above the Fed's 2% goal (PCE-based; CPI runs ~0.3-0.5pp higher)

    # Growth: Sahm-rule style gap on U-3 (3-mo avg minus min 3-mo avg of prior 12 months)
    u = [v for _, v in valid(raw["UNRATE"])]  # Oct-2025 gap skipped
    ma3 = [sum(u[i - 2:i + 1]) / 3 for i in range(2, len(u))]
    sahm = ma3[-1] - min(ma3[-13:-1])
    # Real GDP per capita, YoY
    gdp_yoy = latest_valid(yoy(raw["A939RX0Q048SBEA"]))[1]
    # Yield curve: inverted at any point in last 24 months?
    spread = valid(raw["T10Y2Y"])
    spread_now = spread[-1][1]
    cutoff = shift_date(spread[-1][0], years=-2)
    recent_inversion = any(v < 0 for d, v in spread if d >= cutoff)

    weakening_signals = []
    if sahm >= 0.3:
        weakening_signals.append(f"Unemployment gap {sahm:.2f} pp (≥0.30)")
    if gdp_yoy < 1.0:
        weakening_signals.append(f"Real GDP per capita growth {gdp_yoy:.1f}% (<1.0%)")
    if spread_now < 0:
        weakening_signals.append("Yield curve inverted")
    elif recent_inversion:
        weakening_signals.append("Curve re-steepened after an inversion in the past 2 years")
    growth_dir = "Slowing" if len(weakening_signals) >= 2 or sahm >= 0.5 else "Steady"

    inflation_up = infl_dir == "Rising" or (infl_dir == "Flat" and infl_hot)
    quadrant = {
        (False, False): ("Goldilocks", "Steady growth, cooling inflation"),
        (False, True): ("Overheating", "Steady growth, firm or rising inflation"),
        (True, True): ("Stagflation risk", "Slowing growth, firm or rising inflation"),
        (True, False): ("Disinflationary slowdown", "Slowing growth, cooling inflation"),
    }[(growth_dir == "Slowing", inflation_up)]

    return dict(
        inflation=dict(direction=infl_dir, core_now=round(core_now, 2), core_6m=round(core_6m, 2),
                       change=round(core_chg, 2), as_of=core_now_d, hot=infl_hot, up=inflation_up),
        growth=dict(direction=growth_dir, sahm_gap=round(sahm, 2), gdp_pc_yoy=round(gdp_yoy, 2),
                    spread_now=spread_now, recent_inversion=recent_inversion,
                    signals=weakening_signals, as_of=latest_valid(raw["UNRATE"])[0]),
        quadrant=quadrant[0], quadrant_desc=quadrant[1],
    )


# --------------------------------------------------------------------------- build
def build():
    started = datetime.now(timezone.utc)
    raw, errors = {}, []
    for sid in SERIES:
        try:
            raw[sid] = fetch(sid)
            gaps = [d for d, v in raw[sid] if v is None and d >= "2020-01-01" and not SERIES[sid]["freq"].startswith(("Daily", "Weekly"))]
            lv = latest_valid(raw[sid])
            print(f"  ok   {sid:<16} {len(raw[sid]):>6} obs  latest {lv[0]} = {lv[1]}" + (f"  (missing since 2020: {', '.join(gaps)})" if gaps else ""))
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))
            print(f"  FAIL {e}")

    LOGS.mkdir(exist_ok=True)
    log_path = LOGS / "refresh_log.csv"
    new_log = not log_path.exists()

    def log(status, note):
        with log_path.open("a", newline="") as f:
            w = csv.writer(f)
            if new_log:
                w.writerow(["refresh_utc", "status", "series_ok", "series_total", "latest_CPI", "latest_UNRATE",
                            "latest_DGS10", "latest_HPI", "latest_GDPpc", "latest_DFA", "note"])
            g = lambda s: "=".join(map(str, latest_valid(raw[s]))) if s in raw else ""  # noqa: E731
            w.writerow([started.strftime("%Y-%m-%dT%H:%M:%SZ"), status, len(raw), len(SERIES), g("CPIAUCNS"),
                        g("UNRATE"), g("DGS10"), g("HPIPONM226S"), g("A939RX0Q048SBEA"), g("WFRBST01134"), note])

    if errors:
        log("FAILED", "; ".join(errors)[:500])
        print(f"\nRefresh FAILED ({len(errors)} series). Previous dashboard left unchanged.")
        sys.exit(1)

    # ---- transforms
    t = {}
    t["headline_yoy"] = yoy(raw["CPIAUCNS"])
    t["core_yoy"] = yoy(raw["CPILFENS"])
    t["medical_yoy"] = yoy(raw["CPIMEDNS"])
    t["energy_yoy"] = yoy(raw["CPIENGNS"])
    base = "2000-01-01"
    hpi = since(raw["HPIPONM226S"])
    t["hpi_nominal"] = rebase(hpi, base)
    t["hpi_real"] = rebase(ratio(hpi, raw["CPIAUCSL"]), base)
    t["rent"] = rebase(since(raw["CUSR0000SEHA"]), base)
    t["price_to_rent"] = rebase(ratio(hpi, raw["CUSR0000SEHA"]), base)

    # Yield curve snapshots: latest date with all maturities, and ~1 year earlier
    curve_dates = set.intersection(*(set(dict(valid(raw[s])).keys()) for _, s, _ in CURVE))
    latest_curve = max(curve_dates)
    year_ago_target = shift_date(latest_curve, years=-1)
    year_ago_curve = max(d for d in curve_dates if d <= year_ago_target)
    snap = lambda d: [dict(label=l, years=y, value=dict(valid(raw[s]))[d]) for l, s, y in CURVE]  # noqa: E731

    reg = regime(raw, t)
    finished = datetime.now(timezone.utc)

    def latest(sid):
        return latest_valid(raw[sid])[0]

    def meta(*ids):
        return [dict(id=i, **SERIES[i], fred_url=FRED_PAGE.format(id=i), latest_obs=latest(i),
                     latest_value=latest_valid(raw[i])[1]) for i in ids]

    S = lambda obs: [[d, v] for d, v in since(obs)]  # noqa: E731  (monthly: keeps None -> null gaps)
    SV = lambda obs: [[d, v] for d, v in since(valid(obs))]  # noqa: E731  (daily/weekly: drop holidays)
    data = dict(
        refreshed_utc=finished.strftime("%Y-%m-%dT%H:%M:%SZ"),
        sample_start=SAMPLE_START,
        recessions=recession_bands(raw["USREC"]),
        regime=reg,
        charts=dict(
            inflation=dict(series=dict(headline=S(t["headline_yoy"]), core=S(t["core_yoy"])),
                           meta=meta("CPIAUCNS", "CPILFENS")),
            medical=dict(series=dict(medical=S(t["medical_yoy"]), headline=S(t["headline_yoy"])),
                         meta=meta("CPIMEDNS", "CPIAUCNS")),
            energy=dict(series=dict(energy=S(t["energy_yoy"]), gasoline=SV(raw["GASREGW"])),
                        meta=meta("CPIENGNS", "GASREGW")),
            curve=dict(latest=dict(date=latest_curve, points=snap(latest_curve)),
                       year_ago=dict(date=year_ago_curve, points=snap(year_ago_curve)),
                       spread=SV(raw["T10Y2Y"]), nominal10=SV(raw["DGS10"]), real10=SV(raw["DFII10"]),
                       meta=meta(*[s for _, s, _ in CURVE], "T10Y2Y", "DFII10")),
            housing=dict(series=dict(hpi_nominal=t["hpi_nominal"], hpi_real=t["hpi_real"], rent=t["rent"],
                                     price_to_rent=t["price_to_rent"], mortgage=SV(raw["MORTGAGE30US"])),
                         meta=meta("HPIPONM226S", "CUSR0000SEHA", "CPIAUCSL", "MORTGAGE30US")),
            labor=dict(series=dict(u3=S(raw["UNRATE"]), u6=S(raw["U6RATE"])), meta=meta("UNRATE", "U6RATE")),
            growth=dict(series=dict(gdp_pc=S(raw["A939RX0Q048SBEA"]),
                                    top1=S(raw["WFRBST01134"]), next9=S(raw["WFRBSN09161"]),
                                    next40=S(raw["WFRBSN40188"]), bottom50=S(raw["WFRBSB50215"])),
                        meta=meta("A939RX0Q048SBEA", "WFRBST01134", "WFRBSN09161", "WFRBSN40188", "WFRBSB50215")),
        ),
    )

    DOCS.mkdir(exist_ok=True)
    payload = json.dumps(data, separators=(",", ":"))
    (DOCS / "data.json").write_text(json.dumps(data, indent=1))
    html = TEMPLATE.read_text().replace("/*__DATA__*/null", payload)
    (DOCS / "index.html").write_text(html)

    log("OK", f"regime={reg['quadrant']}; took {(finished - started).total_seconds():.0f}s")
    print(f"\nRefresh OK at {data['refreshed_utc']}  ->  regime: {reg['quadrant']}")
    print(f"  inflation: {reg['inflation']}")
    print(f"  growth:    {reg['growth']}")


if __name__ == "__main__":
    build()
