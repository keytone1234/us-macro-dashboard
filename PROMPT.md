# Prompts used to build the dashboard

Tool: Claude Code (Anthropic), desktop app. The dashboard came out of a short planning conversation followed by a build request. Part A lists the prompts in order. Part B is a single consolidated prompt that would reproduce the result in one go.

## Part A: Conversation prompts (in order)

**1. Planning: choosing indicators and checking data availability**
> Before we start building help me plan a bit. I am doing a class assignment, the instructions are as follows: *[assignment text pasted]*. I would like your help first in determining which indicators I should track for a cohesive story, and whether primary source data exists for these that can be updated automatically. For the dashboard, I would like to use: Country: USA. Objective: Understand key macro indicators as it pertains to personal investing. Potential proposed indicators: CPI, Bond yield curve, Real housing index vs. rent price index (if possible), Energy index, Consumer confidence, Something to measure healthcare inflation.

*Outcome:* the agent mapped each indicator to a primary source with an automatable endpoint. It flagged that the Conference Board confidence index is proprietary, recommended FHFA (a federal agency) over S&P Case-Shiller, and recommended NSA CPI for 12-month changes so values match BLS.

**2. Revising the indicator set**
> Lets drop consumer confidence. Unemployment (but also want a measure of underemployment), the distribution of GDP per capita would be interesting ones too. What do you think?

*Outcome:* U-3 and U-6 were added. The agent pointed out that GDP per capita is an average with no distribution of its own, and proposed real GDP per capita (BEA) plus the Federal Reserve's Distributional Financial Accounts wealth shares. The mortgage rate and 10-year real yield were folded into existing charts to keep the count at 7.

**3. Testing the story**
> Before we build, let's vet the story more. I think a potential hypothetical story could be: Look, inflation is up. Healthcare costs are going up even more, energy is spiking. Yield curve is inverting so we might see a recession. Housing is at all time high, labor market not great. Real GDP per capita shifting towards the wealthy. What would be the takeaway for me as an investor though? What should I do?

*Outcome:* the agent advised treating each claim as a question the data answers rather than a conclusion, and identified the "inflation up + growth down = stagflation" tension. It proposed a growth × inflation regime framework with a rules-based summary panel, and noted that it gives educational context, not personal investment advice.

**4. Build**
> Yes, add and build

## Part B: Consolidated single prompt

> Build an automatically refreshing macroeconomic dashboard for the **United States**. The guiding question is *"What is inflation doing to my purchasing power, and what are rates, housing, jobs and growth signaling about the investing environment?"*
>
> **Indicators (7), from primary sources, retrieved through the FRED CSV endpoint (no API key):**
> 1. Headline and core CPI-U (BLS; `CPIAUCNS`, `CPILFENS`): 12-month % change from NSA indexes, with a 2% reference line.
> 2. Healthcare: CPI-U medical care (`CPIMEDNS`) vs. headline, both 12-month % change.
> 3. Energy: CPI-U energy (`CPIENGNS`) 12-month % change, plus EIA weekly regular gasoline (`GASREGW`) in $/gal.
> 4. Treasury yield curve (`DGS1MO`…`DGS30`): latest curve vs. one year earlier; 10y–2y spread (`T10Y2Y`) over time; 10-year nominal vs. 10-year TIPS real yield (`DFII10`).
> 5. Housing: FHFA purchase-only HPI (`HPIPONM226S`), real HPI (÷ CPI-U SA), and CPI rent of primary residence (`CUSR0000SEHA`), all rebased to Jan 2000 = 100; a price-to-rent ratio; and the Freddie Mac 30-year mortgage rate (`MORTGAGE30US`).
> 6. Labor: U-3 (`UNRATE`) and U-6 (`U6RATE`).
> 7. Growth and distribution: BEA real GDP per capita (`A939RX0Q048SBEA`) and Federal Reserve DFA net-worth shares (top 1%, 90–99, 50–90, bottom 50) as a stacked area.
>
> **Requirements:**
> - Sample from January 2000. Shade NBER recessions (`USREC`). Add a shared time-range filter (Since 2000 / 10Y / 5Y) that rescales the y-axes.
> - For every chart, show units, frequency, original source (with link), FRED ID, latest observation date and latest value, and explain each transformation. State that no FX series are used.
> - At the top, add a rules-based **regime panel**. Inflation direction = core CPI YoY vs. 6 months earlier (±0.1 pp). Growth = Sahm-style unemployment gap plus GDP-per-capita growth plus yield-curve signals. Classify into Goldilocks / Overheating / Stagflation risk / Disinflationary slowdown, print the rules on the page, and add a not-investment-advice disclaimer. Show key stat tiles. Generate the narrative sentences on each card from the data so they update automatically.
> - Show the **last successful refresh timestamp** separately from the latest observation dates.
> - Keep missing observations as visible gaps, never interpolate (e.g. the October 2025 BLS shutdown gap).
> - Python standard library only. The refresh must be all-or-nothing: if any series fails, leave the page unchanged and log a FAILED row. Append every attempt to `logs/refresh_log.csv`.
> - Write a verification script that compares the latest value of every series with the **original publisher** (BLS API, Treasury yield-curve CSV, FHFA workbook, EIA table, Freddie Mac workbook, BEA NIPA flat file, Fed DFA zip), re-derives one transformed value, and writes a report.
> - Add a GitHub Actions workflow that runs the refresh and verification twice daily and commits the results, served by GitHub Pages from `/docs`.
> - Follow good chart practice: a single y-axis per chart, a colorblind-safe palette, light and dark modes, hover tooltips, and data tables.
