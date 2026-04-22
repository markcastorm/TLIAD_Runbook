# TLIAD Runbook — Acquisitions of Investments by Life Insurance Industry (Taiwan)

Automated pipeline that scrapes the Taiwan Insurance Institute (TII) website, downloads the "Acquisitions of Investments by Life Insurance Industry in Taiwan Area" PDF, extracts the financial table data, and generates SIMBA-standard output files.

## Data Source

- **Website**: [Taiwan Insurance Institute — Life Ins.: Gen. Info](https://www.tii.org.tw/tii/english/actuarial/ins3/)
- **Category**: The Statistics of Life Insurance Finance (category=52)
- **Report**: "Acquisitions of Investments by Life Insurance Industry in Taiwan Area"
- **PDF URL pattern**: `http://www.tii.org.tw/report_test/2040/PDF2040_<YEAR>.pdf`
- **Frequency**: Annual
- **Data Unit**: NT$1,000 (New Taiwan Dollars, thousands)
- **Available years**: 1996 onwards

## Quick Start

```bash
python main.py
```

The pipeline will:
1. Read the master CSV to determine the next year to fetch
2. Navigate the TII website using Selenium stealth
3. Search for the target year's data
4. Download the PDF report
5. Extract the investment data table from page 1
6. Generate DATA, META, and ZIP output files
7. Update the master CSV

## Project Structure

```
TLIAD_Runbook/
├── config.py              # All constants, paths, column mappings, settings
├── scraper.py             # Selenium stealth browser automation + PDF download
├── extractor.py           # camelot PDF table parsing + dynamic label matching
├── file_generator.py      # DATA/META/ZIP generation + master CSV update
├── orchestrator.py        # Pipeline orchestration (download → extract → generate)
├── main.py                # Entry point
│
├── Master data/
│   └── Master_TLIAD_DATA.csv    # Cumulative historical data (all years)
│
├── downloads/
│   └── <YYYYMMDD_HHMMSS>/      # Downloaded PDFs (one subfolder per run)
│
├── output/
│   ├── <YYYYMMDD_HHMMSS>/      # Output files (one subfolder per run)
│   │   ├── TLIAD_ANNUAL_DATA_<timestamp>.xls
│   │   ├── TLIAD_ANNUAL_META_<timestamp>.xls
│   │   └── TLIAD_ANNUAL_<timestamp>.zip
│   └── latest/                  # Always holds the most recent output
│       ├── TLIAD_ANNUAL_DATA_latest.xls
│       ├── TLIAD_ANNUAL_META_latest.xls
│       └── TLIAD_ANNUAL_latest.zip
│
├── Project_information/         # Reference materials (not used by pipeline)
│   ├── information.txt          # Original project brief
│   ├── PDF2040_2024.pdf         # Sample PDF
│   ├── pdf samples/             # Additional sample PDFs (2022, 2023)
│   ├── TLIAD_DATA_20230605 - Sheet1.csv   # Sample expected output
│   ├── image*.png               # Screenshots of the site/PDF
│   └── sample.txt               # HTML snapshot of the landing page
│
├── CLAUDE.md                    # Full technical context for Claude Code sessions
└── README.md                    # This file
```

## Pipeline Steps (Detail)

### Step 1: Scraper (`scraper.py`)

**Website navigation flow:**
1. Opens `https://www.tii.org.tw/tii/english/actuarial/ins3/`
2. Clicks "The Statistics of Life Insurance Finance" link (category=52)
3. Waits for the year input field (`<input id="input1">`) to appear
4. Enters the target year and clicks the Search button
5. Checks results:
   - If "I/O Error" or "Connection reset" → no data for that year
   - If "statistical records are available" → data found
6. If no data: goes back, tries the previous year (up to 5 attempts)
7. When data found: locates the "Acquisitions of Investments" PDF link
8. Downloads the PDF

**Download strategy (dual fallback):**
1. First tries `requests.get()` with HTTPS (faster)
2. If that fails (SSL cert issues on this site), falls back to Selenium:
   - Navigates browser directly to the PDF URL
   - Chrome prefs set `plugins.always_open_pdf_externally: True` so the PDF downloads automatically
   - Polls the download directory until the .pdf file appears

**Anti-detection measures:**
- `selenium_stealth` library for browser fingerprint masking
- `--disable-blink-features=AutomationControlled` Chrome flag
- `navigator.webdriver` property suppressed via CDP command
- Random human-like delays between actions (0.4-5.0 seconds)

### Step 2: Extractor (`extractor.py`)

**Extraction engine:** `camelot.read_pdf(pages='1', flavor='stream')`

The PDF has a table on page 1 with 4 columns:
| Chinese Name | English Name | Amount (NT$1,000) | % |
|---|---|---|---|
| 銀行存款 | Cash in Bank | 377,449,706 | 1.15 |
| 有價證券 | Securities | 6,212,549,027 | 18.91 |
| ... | ... | ... | ... |

**Challenges handled:**
- Some English labels span 2-3 rows in the PDF (e.g., "Financial Bonds, Deposit, Banker's / Acceptances, Commercial Promissory Notes"). The merger algorithm looks ahead for the amount and concatenates text rows.
- Two PDF items are NOT in our output and are dynamically skipped: "Structured Note" and "refundable deposits"
- Negative amounts like `-184,025,986` are parsed correctly
- Japanese em-dash `－` (meaning "no data") is handled as None

**Label matching** uses three-tier strategy:
1. Exact match (normalized lowercase)
2. Substring match (target label within PDF label)
3. Reverse substring (PDF label within target label)

**Accuracy:** 99.4-99.8% table detection accuracy. Verified against expected CSV — all 20 series values match exactly for 2023 and 2024.

### Step 3: File Generator (`file_generator.py`)

**DATA file** (`.xls` via `xlwt`):
- Row 0: Series codes (`TLIAD.CASHBANK.A`, `TLIAD.SECUR.A`, ...)
- Row 1: Series descriptions (`Cash in Bank`, `Securities`, ...)
- Row 2+: Year data rows (previous year + new year = 2 rows)
- Values are raw integers (no comma formatting)

**META file** (`.xls` via `xlwt`):
- 17 metadata columns per series (CODE, CODE_MNEMONIC, DESCRIPTION, FREQUENCY, etc.)
- 20 data rows (one per series)
- Static values: COUNTRY=TWN, SOURCE=TII, PROVIDER=AfricaAI, FREQUENCY=A

**ZIP file**: Bundles DATA + META

**Master CSV update:**
- Appends new year row with comma-formatted amounts
- Skips if year already exists
- Format matches the original `TLIAD_DATA_20230605 - Sheet1.csv`

## 20 Series (Fixed Order)

| # | Code | Description |
|---|---|---|
| 0 | TLIAD.CASHBANK.A | Cash in Bank |
| 1 | TLIAD.SECUR.A | Securities |
| 2 | TLIAD.GOVBONDTREASBILL.A | Government Bonds and Treasury Bills |
| 3 | TLIAD.FINBONDDEP.A | Financial Bonds, Deposit, Banker's Acceptances, Commercial Promissory Notes |
| 4 | TLIAD.STOCKCERT.A | Stock Certificates |
| 5 | TLIAD.CORPBOND.A | Corporate Bonds |
| 6 | TLIAD.FUNDBENEFCERT.A | Funds and Benefit Certificates |
| 7 | TLIAD.SECURPROD.A | Securitization Products and Other Marketable Securities |
| 8 | TLIAD.DEPREC.A | Deposit for Recognizance |
| 9 | TLIAD.REALEST.A | Real Estate |
| 10 | TLIAD.INVREALEST.A | Investment on Real Estate |
| 11 | TLIAD.OWNREALEST.A | Own Use on Real Estate |
| 12 | TLIAD.LOANPOLIC.A | Loan to Policyholders |
| 13 | TLIAD.LOAN.A | Loans |
| 14 | TLIAD.FORINV.A | Foreign Investments |
| 15 | TLIAD.AUTHORPROJ.A | Authorized Projects or Public Investment |
| 16 | TLIAD.INVINSRELBUS.A | Investments in Insurance-related Businesses |
| 17 | TLIAD.DERTRAD.A | Derivatives Trading |
| 18 | TLIAD.OTHERFUNDALL.A | Other Funds Allocations as Approved by the Competent Authority |
| 19 | TLIAD.TOTAL.A | Total |

These are absolute — the order and labels match the PDF table exactly and must not change.

## Configuration Reference (`config.py`)

| Setting | Value | Description |
|---|---|---|
| `BASE_URL` | `https://www.tii.org.tw/tii/english/actuarial/ins3/` | TII statistics page |
| `SEARCH_CATEGORY` | `52` | "The Statistics of Life Insurance Finance" |
| `HEADLESS_MODE` | `True` | Always True (Docker has no display) |
| `WAIT_TIMEOUT` | `60` | Selenium wait timeout in seconds |
| `PAGE_LOAD_DELAY` | `5` | Pause after page navigation |
| `DOWNLOAD_WAIT_TIME` | `120` | Max wait for PDF download |
| `DATASET_NAME` | `TLIAD` | Dataset identifier |
| `DATA_UNIT` | `NT$1,000` | Data unit |

## Environment

- **Development**: Windows 11, Python 3.11
- **Production**: Docker container, Linux Ubuntu, Python 3.11
- All dependencies pre-installed in Docker image (no `requirements.txt`)
- Uses `os.path.join()` for all paths (cross-platform)
- `winreg` import guarded with `sys.platform == 'win32'`

### Required Python Packages (pre-installed)
- `selenium`, `selenium-stealth` — browser automation
- `camelot-py` — PDF table extraction (stream mode)
- `pandas` — data manipulation
- `xlwt` — .xls file generation
- `requests` — HTTP downloads
- `pdfplumber` — available as fallback (not currently used)

## Known Issues

1. **TII SSL certificate**: `requests.get()` fails with `CERTIFICATE_VERIFY_FAILED`. The Selenium fallback handles this automatically.
2. **PDF links use http://**: The TII site serves PDF URLs as `http://` but the site redirects to `https://`. The scraper tries HTTPS first, then falls back.
3. **No duplicate-year skip in scraper**: If the target year has no data, the scraper falls back to previous years that may already be in the master. The master update skips duplicates, but extraction runs unnecessarily.

## Docker / Cron Configuration

```json
{
  "name": "TLIAD",
  "enabled": true,
  "schedule": {
    "days_of_week": ["monday", "thursday"],
    "hour": 15,
    "minute": 0
  },
  "description": "Scrape TII for Acquisitions of Investments by Life Insurance Industry in Taiwan"
}
```
