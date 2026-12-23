# Market Memory

**Would your screen have given the same answer with the filings available then?** Replay one reported fact at a historical cutoff. Compare that answer with the last report of the *same period* in a snapshot, and trace every switch to a filing.

For example, Apple reported **$11.89** of diluted earnings per share for FY 2019. A later annual report shows **$2.97** for that same year after a four-for-one stock split. A fixed $5 screen passes on January 1, 2020. Substituting the later figure reverses the result. Annual net income stays at **$55.256 billion** in all three filings.

## Try it in two minutes

Use Python 3.10+ and a modern browser. The demo runs offline with the Python standard library.

```sh
git clone https://github.com/AbhishekSubramanian/market-memory.git
cd market-memory
python -m market_memory
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/). Stop with Ctrl+C. If necessary use `python3` or choose a free port with `--port 0` and open the URL printed in the terminal.

1. Start with the default FY 2019 diluted EPS screen, at least $5. Select the October 30, 2020 cutoff, then October 31. Only the latter includes the 2020 filing.
2. Try $2.97. Both values pass the inclusive rule. Change to **Above** and only the original passes.
3. Choose net income. At $50 billion all three reports pass. Try the final quarter to see why matching only the end date is unsafe.
4. Select any eligibility date in the timeline or open an accession to see the SEC record. Changing the metric or period resets the proposed threshold.

On a phone, download [release.html](release.html) and open it in a browser with JavaScript enabled. It contains an independent interactive walkthrough of the annual example and needs no server. Only following source links requires the internet.

## Audit another U.S. issuer

The local browser queries an in-memory snapshot. It cannot make the server contact arbitrary URLs. Choose the snapshot when starting the app.

**Load a saved SEC Company Concept response** or a JSON array of responses. The included fixture is such an array. Without the demo defaults, the app starts on the latest ending period with a zero threshold. Choose the date, unit, period and threshold relevant to your question.

```sh
python -m market_memory --input market_memory/data/apple.json
```

**Fetch a US-GAAP concept from EDGAR** with the issuer's CIK and a case-sensitive tag. Replace the placeholder below with your real name or organization and monitored contact email. No login or API key is required. The example requests Microsoft's net income.

```sh
export SEC_USER_AGENT="YOUR NAME YOUR_CONTACT_EMAIL"
python -m market_memory --fetch 789019 NetIncomeLoss
```

The fetch command makes one HTTPS request to [Company Concept](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) and keeps the response in memory. The demo makes none. To save a reusable snapshot, open the SEC JSON link in the app's scope section and use your browser's Save command. Never commit personal contact settings. Do not run concurrent download loops. The [SEC fair-access guidance](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) sets an aggregate maximum of 10 requests per second. This tool is for individual lookups. Reuse saved data, stop on access or rate errors and use SEC bulk archives for high volume.

## How the comparison works

- Group by **CIK, taxonomy, exact concept, unit, period start and period end**. Instant facts have no start. Dates are inclusive for duration counts. A 10-K can contain both a 91-day and a 364-day figure ending on the same day. Filing fiscal year, fiscal period and SEC frame are not substitutes for the fact's dates.
- Keep 10-K, 10-Q, 10-K/A and 10-Q/A records. Every distinct accession remains visible. Identical observations within a filing collapse. An amendment only enters a series if it supplies that exact fact.
- Pick the greatest SEC `filed` date **strictly before** the cutoff. A report filed on Friday first counts for a Saturday cutoff under this calendar convention. This is a conservative proxy, with no assumption about acceptance time, market hours or same-day dissemination.
- Group same-day reports together. When they disagree, even within a single accession, show all candidate values and withhold that day's verdict. No accession-based tie break or fallback to an older value. A missing observation also has no verdict.
- Apply the user rule with Python `Decimal` comparisons in the supplied unit. Compare with the newest matching filing day in the loaded data. The timeline also marks switches between successive unambiguous days, including temporary changes that reverse later. A conflict interrupts that comparison.

## Evidence and reproduction

[The offline extract](market_memory/data/apple.json) contains ten observations from the SEC [diluted EPS](https://data.sec.gov/api/xbrl/companyconcept/CIK0000320193/us-gaap/EarningsPerShareDiluted.json) and [net income](https://data.sec.gov/api/xbrl/companyconcept/CIK0000320193/us-gaap/NetIncomeLoss.json) endpoints for Apple Inc., CIK 0000320193. The data were checked against EDGAR on December 23, 2026.

For each response keep only the unit shown below, end date `2019-09-28` and starts `2018-09-30` (FY) or `2019-06-30` (final quarter). Retain the original observation fields and top-level CIK, issuer name, taxonomy, tag, label and units. Descriptions are omitted. The 2021 annual filing has no matching final-quarter observations in these extracts.

| Filing date and accession | FY diluted EPS, USD/shares | FY net income, USD | Q4 EPS, USD/shares | Q4 net income, USD |
| --- | ---: | ---: | ---: | ---: |
| [2019-10-31 · 0000320193-19-000119](https://www.sec.gov/Archives/edgar/data/320193/000032019319000119/a10-k20199282019.htm) | 11.89 | 55,256,000,000 | 3.03 | 13,686,000,000 |
| [2020-10-30 · 0000320193-20-000096](https://www.sec.gov/Archives/edgar/data/320193/000032019320000096/aapl-20200926.htm) | 2.97 | 55,256,000,000 | 0.76 | 13,686,000,000 |
| [2021-10-29 · 0000320193-21-000105](https://www.sec.gov/Archives/edgar/data/320193/000032019321000105/aapl-20210925.htm) | 2.97 | 55,256,000,000 | — | — |

Look for “Earnings Per Share” in the financial notes and “Selected Quarterly Financial Information” in the earlier filings. The [2020 10-K's Common Stock Split disclosure](https://www.sec.gov/Archives/edgar/data/320193/000032019320000096/aapl-20200926.htm#:~:text=Common%20Stock%20Split) explains the retrospective adjustment. Treat the fixed-dollar rule as a demonstration of a basis mismatch. A researcher using split-adjusted history should put comparable thresholds on a consistent share basis.

With the real contact variable set, independently compare the bundled observations against today's SEC data.

```sh
python -m market_memory --verify-demo
```

This requests both concepts sequentially with a one-second pause. It compares the exact contexts, values, accessions, forms and filing dates, ignoring labels and calendar frames. Changed or extra matching periodic facts cause a failure. The command never overwrites the fixture.

## Tests

```sh
python -m unittest discover -s tests -v
```

The default suite runs offline. It exercises leakage, unchanged screens, exact boundary comparisons, missing and conflicting facts, reversals, duration and unit separation, both SEC extracts, the local HTTP routes and a mocked retrieval. It checks that the explainer embeds the fixture exactly. GitHub Actions runs this suite and checks the app JavaScript.

For the optional browser checks, install Playwright in a virtual environment.

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/browser.py
```

The smoke test launches the real module on an available loopback port and opens both interfaces at 320, 390, 768 and 1280 pixels. It disables networking for the explainer. To use an existing compatible Chromium binary, set `CHROMIUM_PATH` to its full path.

## Limits

- This is a forensic teaching tool. For broader point-in-time infrastructure see [Asfiled](https://github.com/paul-weiss/asfiled).
- Current SEC extracts are **not historical snapshots of the SEC database itself**. Backfills, corrections, deletions and tagging changes can affect what is recoverable. “Latest” is relative to the loaded snapshot and selected context. No exact investor knowledge or first public release is inferred.
- Company Concept covers standardized, entity-wide facts. This app excludes custom tags, dimensional detail, earnings releases, 8-Ks and non-periodic sources. No currency conversion, tag harmonization, automatic split normalization or inferred missing quarters.
- A changed number could reflect a revision, reclassification, split or tagging difference. An /A identifies a filing amendment. Neither a difference nor an amendment proves a financial restatement. Inspect the original reports and footnotes.
- The server binds to loopback only. Run it locally with trusted SEC data. There are no prices, orders, portfolios, return simulations or investment recommendations.
