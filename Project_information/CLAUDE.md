# TLIAD Runbook — Claude Code Context

This file gives a new Claude session full context to work on the TLIAD runbook without re-reading every file.

## Project Identity

- **Job Name**: TLIAD
- **Full Name**: Acquisitions of Investments by Life Insurance Industry in Taiwan Area
- **Source**: Taiwan Insurance Institute (TII) — https://www.tii.org.tw/tii/english/actuarial/ins3/
- **Frequency**: Annual
- **Data Unit**: NT$1,000 (New Taiwan Dollars, thousands)
- **Country**: TWN (Taiwan)

## Architecture

Follows the standard SIMBA pipeline structure (same as `Runbook_RELPRCLVLINDX`):

```
TLIAD_Runbook/
├── config.py           ← All constants, column mappings, paths, settings
├── scraper.py          ← Selenium stealth browser automation + PDF download
├── extractor.py        ← camelot PDF table parsing + label matching
├── file_generator.py   ← DATA/META/ZIP output + master CSV update
├── orchestrator.py     ← Wires download → extract → generate (returns 0/1)
├── main.py             ← Entry point: python main.py
├── Master data/
│   └── Master_TLIAD_DATA.csv   ← Cumulative data (all years)
├── downloads/
│   └── <timestamp>/           ← PDFs per run
├── output/
│   ├── <timestamp>/           ← DATA, META, ZIP per run
│   └── latest/                ← Always holds the most recent output
└── Project_information/       ← Reference PDFs, CSVs, screenshots
```

## Pipeline Flow (orchestrator.py)

```
Step 1: scraper.download()
  → Navigate to TII site
  → Click "The Statistics of Life Insurance Finance" (category=52)
  → Enter year in search (last_master_year + 1, falls back 5 years)
  → Find "Acquisitions of Investments" PDF link
  → Download PDF (requests HTTPS → Selenium fallback)
  → Returns (pdf_path, data_year)

Step 2: extractor.TIIPdfParser.parse_pdf(pdf_path)
  → camelot.read_pdf(pages='1', flavor='stream') → 4-column table
  → Merge multi-line rows (some English labels span 2-3 PDF rows)
  → Match English labels to config.SERIES_DEFINITIONS
  → Returns {'year': int, 'data': {series_idx: amount_int}}

Step 3: file_generator.FileGenerator.generate_files(year, data, output_dir)
  → Reads previous year from master CSV
  → Creates DATA .xls (2 header rows + 2 year rows)
  → Creates META .xls (1 row per series, 17 metadata columns)
  → Creates ZIP (DATA + META)
  → Copies to output/latest/
  → Appends new year to Master_TLIAD_DATA.csv
```

## config.py — Key Details

### Year Detection Logic
- `get_last_master_year()` reads Master CSV, returns max year
- Scraper searches for `last_master_year + 1`
- If not found, tries previous years (up to 5 back)
- Currently master has: 2022, 2023, 2024 → next run searches 2025

### 20 Series Definitions (absolute order — never changes)
```
Index  Code Suffix       English Label in PDF
─────  ───────────────   ──────────────────────────────────────────
 0     CASHBANK          Cash in Bank
 1     SECUR             Securities
 2     GOVBONDTREASBILL  Government Bonds and Treasury Bills
 3     FINBONDDEP        Financial Bonds, Deposit, Banker's Acceptances, Commercial Promissory Notes
 4     STOCKCERT         Stock Certificates
 5     CORPBOND          Corporate Bonds
 6     FUNDBENEFCERT     Funds and Benefit Certificates
 7     SECURPROD         Securitization Products and Other Marketable Securities
 8     DEPREC            Deposit for Recognizance
 9     REALEST           Real Estate
10     INVREALEST        Investment on Real Estate
11     OWNREALEST        Own Use on Real Estate
12     LOANPOLIC         Loan to Policyholders
13     LOAN              Loans
14     FORINV            Foreign Investments
15     AUTHORPROJ        Authorized Projects or Public Investment
16     INVINSRELBUS      Investments in Insurance-related Businesses
17     DERTRAD           Derivatives Trading
18     OTHERFUNDALL      Other Funds Allocations as Approved by the Competent Authority
19     TOTAL             Total
```

### Series Code Format
- Full code: `TLIAD.<SUFFIX>.A` (e.g. `TLIAD.CASHBANK.A`)
- Mnemonic: `TLIAD.<SUFFIX>` (e.g. `TLIAD.CASHBANK`)

### PDF Labels NOT in Our Output (skipped by extractor)
- **Structured Note** — sub-item under Securitization Products
- **refundable deposits** — separate line item not in the series

### Derived Lookup Structures (auto-built from SERIES_DEFINITIONS)
- `SERIES_CODES` — list of 20 full codes
- `SERIES_CODE_MNEMONICS` — list of 20 mnemonics
- `SERIES_DESCRIPTIONS` — list of 20 English labels
- `PDF_LABEL_TO_INDEX` — dict mapping normalized lowercase English label → index

## scraper.py — Key Details

### Website Navigation Flow
1. **Landing page**: `https://www.tii.org.tw/tii/english/actuarial/ins3/`
   - Shows 6 search categories as `<a>` links
2. **Click**: `a[title="The Statistics of Life Insurance Finance"]` → page reloads with category=52
3. **Year input appears**: `<input id="input1">` — enter year (yyyy >= 1996)
4. **Click Search**: `button[title="Search"][type="submit"]`
5. **Result page**: either "I/O Error" (no data) or "3 statistical records are available"
6. **Find PDF link**: in `.annexBlk.download ul li a`, match text containing "Acquisitions"
7. **PDF URL pattern**: `http://www.tii.org.tw/report_test/2040/PDF2040_<YEAR>.pdf`

### Download Strategy (dual fallback)
1. **requests** (HTTPS first, then HTTP) — faster but SSL cert issues on this site
2. **Selenium fallback** — navigates browser directly to PDF URL (Chrome prefs disable PDF viewer, auto-downloads)
   - `plugins.always_open_pdf_externally: True` in Chrome prefs
   - Polls download dir for `.pdf` file (no `.crdownload` partials)

### Browser Setup
- Selenium stealth with `selenium_stealth` library
- `--headless=new`, `--no-sandbox`, `--disable-dev-shm-usage`
- Suppresses `navigator.webdriver` flag via CDP
- Chrome version detection via `winreg` (Windows) or CLI (Linux)
- Human-like delays: `_human_delay(lo, hi)` with random sleep

### Year Search Loop
- Tries `search_year` down to `search_year - 4`
- On "no data": `driver.back()`, re-check if year input is still visible
- If page reset: re-navigate to BASE_URL and re-click category

## extractor.py — Key Details

### PDF Table Structure (page 1 of PDF2040_YYYY.pdf)
The PDF contains a table with 4 visual columns:
```
Column 0: Chinese item name (e.g. 銀行存款)
Column 1: English item name (e.g. Cash in Bank)
Column 2: Amount in NT$1,000 (e.g. 377,449,706)
Column 3: Percentage (e.g. 1.15)
```

### Extraction Engine: camelot stream
- `camelot.read_pdf(pdf_path, pages='1', flavor='stream')` — whitespace-based detection
- Consistently returns 30-34 row tables with 99%+ accuracy
- Lattice mode also works but lumps everything into 4 mega-rows — stream is better

### Multi-line Row Merging
Some English labels span 2-3 rows in the PDF. The merger handles:
- **Text-only row** (English text, no amount): look ahead for next row with amount
- **Trailing text** (continuation after amount): append to previous merged item
- **Chinese-only + amount row**: link to preceding English text

Affected items:
- "Financial Bonds, Deposit, Banker's / Acceptances, Commercial Promissory Notes" (3 rows)
- "Securitization Products and Other / Marketable Securities" (3 rows)
- "Other Funds Allocations as Approved / by the Competent Authority" (3 rows)

### Label Matching (`_match_label`)
Three-tier matching against `config.PDF_LABEL_TO_INDEX`:
1. **Exact match** — normalized lowercase label
2. **Substring** — target label contained in PDF label
3. **Reverse substring** — PDF label contained in target label

### Amount Parsing
- Strips commas and spaces
- Handles negative amounts (e.g. `-184,025,986`, `-20,450,490`)
- Skips `－` (Japanese em-dash, means no data) and `-` alone
- Returns `int` or `None`

### Year Detection
- Scans first 6 rows of camelot table for 4-digit year >= 1996
- The year row typically says "2024" in column 2

## file_generator.py — Key Details

### DATA File Layout (.xls via xlwt)
```
Row 0: ["", "TLIAD.CASHBANK.A", "TLIAD.SECUR.A", ...]     ← series codes
Row 1: ["", "Cash in Bank", "Securities", ...]              ← descriptions
Row 2: [2023, 363996308, 5987984507, ...]                   ← previous year
Row 3: [2024, 377449706, 6212549027, ...]                   ← new year
```
- Always contains 2 years: new year + previous year from master
- Values are raw integers (no comma formatting in .xls)

### META File Layout (.xls via xlwt)
- Header row: CODE, CODE_MNEMONIC, DESCRIPTION, FREQUENCY, MULTIPLIER, ...
- 20 data rows (one per series)
- Static metadata from `config.METADATA_DEFAULTS`
- COUNTRY = TWN, SOURCE = TII, PROVIDER = AfricaAI

### Master CSV Update
- Reads existing `Master data/Master_TLIAD_DATA.csv`
- Checks for duplicate year (skips if already present)
- Appends new row with comma-formatted amounts (e.g. `"377,449,706"`)
- Master CSV has 2 header rows (codes + descriptions) then year rows

### Output File Naming
- Timestamped: `TLIAD_ANNUAL_DATA_20260422_123301.xls`
- Latest: `TLIAD_ANNUAL_DATA_latest.xls`
- ZIP bundles DATA + META

## Known Issues and Quirks

1. **SSL cert failure on TII site**: `requests.get()` fails with `CERTIFICATE_VERIFY_FAILED`. The Selenium fallback handles this — Chrome ignores it.
2. **PDF URL uses http://**: The site serves PDF links as `http://` but the site itself redirects to `https://`. The scraper tries HTTPS first.
3. **No duplicate-year guard in scraper**: If the next year has no data, the scraper falls back to previous years which may already be in the master. The `update_master()` method skips duplicates, but the pipeline still runs extraction needlessly. Consider adding a skip check.
4. **2022 PDF data mismatch**: The sample PDF2040_2022.pdf values don't match the master CSV 2022 row — likely a data revision between publications. This doesn't affect the pipeline.
5. **`get_last_master_year()` casts to int**: The year column has float values (e.g. `2022.0`) due to pandas — `astype(int)` handles this.

## Environment

- **Dev**: Windows 11, Python 3.11
- **Production**: Docker (Linux Ubuntu), Python 3.11
- All packages pre-installed in Docker image (no requirements.txt)
- Entry point: `python main.py`
- Uses `os.path.join()` everywhere — no hardcoded paths
- `winreg` import is guarded with `sys.platform == 'win32'` check

## Test Files

- `test_extraction.py` — Tests extractor against all sample PDFs, verifies amounts match expected CSV
- `test_camelot_*.csv` — Raw camelot output for each year (inspection/debugging)
- These are dev-only files, not part of the production pipeline
