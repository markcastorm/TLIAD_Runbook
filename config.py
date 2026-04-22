# config.py
# TLIAD — Acquisitions of Investments by Life Insurance Industry (Taiwan TII)
# All constants, paths, column mappings, and settings

import os
import pandas as pd
from datetime import datetime

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_DIR  = os.path.join(BASE_DIR, 'downloads')
OUTPUT_DIR    = os.path.join(BASE_DIR, 'output')
MASTER_DIR    = os.path.join(BASE_DIR, 'Master data')
MASTER_FILE   = os.path.join(MASTER_DIR, 'Master_TLIAD_DATA.csv')

# ── Timestamped folders ──────────────────────────────────────────────────────
RUN_TIMESTAMP = datetime.now().strftime('%Y%m%d_%H%M%S')

DOWNLOAD_RUN_DIR = os.path.join(DOWNLOAD_DIR, RUN_TIMESTAMP)
OUTPUT_RUN_DIR   = os.path.join(OUTPUT_DIR, RUN_TIMESTAMP)
LATEST_OUTPUT_DIR = os.path.join(OUTPUT_DIR, 'latest')

# ── Source ────────────────────────────────────────────────────────────────────
BASE_URL = 'https://www.tii.org.tw/tii/english/actuarial/ins3/'

PROVIDER_NAME = 'TII'
DATASET_NAME  = 'TLIAD'
DATA_UNIT     = 'NT$1,000'

# ── Browser ───────────────────────────────────────────────────────────────────
HEADLESS_MODE      = True
WAIT_TIMEOUT       = 60
PAGE_LOAD_DELAY    = 5
DOWNLOAD_WAIT_TIME = 120

# ── Output filenames ─────────────────────────────────────────────────────────
DATA_FILE_PATTERN = 'TLIAD_ANNUAL_DATA_{timestamp}.xls'
META_FILE_PATTERN = 'TLIAD_ANNUAL_META_{timestamp}.xls'
ZIP_FILE_PATTERN  = 'TLIAD_ANNUAL_{timestamp}.zip'

# ── Download settings ────────────────────────────────────────────────────────
MAX_DOWNLOAD_RETRIES = 3
RETRY_DELAY          = 3.0

# =============================================================================
# SEARCH CATEGORY — "The Statistics of Life Insurance Finance"
# =============================================================================
SEARCH_CATEGORY    = '52'
SEARCH_CATEGORY_LABEL = 'The Statistics of Life Insurance Finance'

# Target PDF link text (partial match)
TARGET_PDF_LABEL = 'Acquisitions  of  Investments  by  Life  Insurance  Industry  in  Taiwan  Area'

# =============================================================================
# COLUMN / SERIES DEFINITIONS (absolute — exact order matters)
# =============================================================================

# Each entry: (series_code_suffix, english_label_in_pdf)
# The english_label_in_pdf is used for matching against the PDF table rows
# Order here = exact column order in the output

SERIES_DEFINITIONS = [
    ('CASHBANK',       'Cash in Bank'),
    ('SECUR',          'Securities'),
    ('GOVBONDTREASBILL', 'Government Bonds and Treasury Bills'),
    ('FINBONDDEP',     'Financial Bonds, Deposit, Banker\'s Acceptances, Commercial Promissory Notes'),
    ('STOCKCERT',      'Stock Certificates'),
    ('CORPBOND',       'Corporate Bonds'),
    ('FUNDBENEFCERT',  'Funds and Benefit Certificates'),
    ('SECURPROD',      'Securitization Products and Other Marketable Securities'),
    ('DEPREC',         'Deposit for Recognizance'),
    ('REALEST',        'Real Estate'),
    ('INVREALEST',     'Investment on Real Estate'),
    ('OWNREALEST',     'Own Use on Real Estate'),
    ('LOANPOLIC',      'Loan to Policyholders'),
    ('LOAN',           'Loans'),
    ('FORINV',         'Foreign Investments'),
    ('AUTHORPROJ',     'Authorized Projects or Public Investment'),
    ('INVINSRELBUS',   'Investments in Insurance-related Businesses'),
    ('DERTRAD',        'Derivatives Trading'),
    ('OTHERFUNDALL',   'Other Funds Allocations as Approved by the Competent Authority'),
    ('TOTAL',          'Total'),
]

# Derived lookup structures
SERIES_CODES = [
    f'{DATASET_NAME}.{suffix}.A' for suffix, _ in SERIES_DEFINITIONS
]

SERIES_CODE_MNEMONICS = [
    f'{DATASET_NAME}.{suffix}' for suffix, _ in SERIES_DEFINITIONS
]

SERIES_DESCRIPTIONS = [
    label for _, label in SERIES_DEFINITIONS
]

# Mapping from PDF english label (lowercase, normalized) → index in SERIES_DEFINITIONS
# Used by the extractor to match PDF rows to output columns
PDF_LABEL_TO_INDEX = {}
for idx, (_, label) in enumerate(SERIES_DEFINITIONS):
    # Normalize: lowercase, collapse whitespace
    normalized = ' '.join(label.lower().split())
    PDF_LABEL_TO_INDEX[normalized] = idx

# =============================================================================
# PDF EXTRACTION SETTINGS
# =============================================================================

# The PDF table is on page 1 (0-indexed: page 0)
PDF_TABLE_PAGE = 0

# The "Amount" column header text (used to identify the right column)
AMOUNT_COLUMN_KEYWORDS = ['amount', 'nt$', '金額']

# =============================================================================
# MASTER DATA
# =============================================================================

def get_last_master_year():
    """Read the master CSV and return the last year present."""
    if not os.path.exists(MASTER_FILE):
        return None
    df = pd.read_csv(MASTER_FILE)
    # First column is years (unnamed or empty header)
    year_col = df.columns[0]
    years = df[year_col].dropna().astype(int).tolist()
    return max(years) if years else None

# =============================================================================
# META FILE CONFIGURATION
# =============================================================================

METADATA_COLUMNS = [
    'CODE',
    'CODE_MNEMONIC',
    'DESCRIPTION',
    'FREQUENCY',
    'MULTIPLIER',
    'AGGREGATION_TYPE',
    'UNIT_TYPE',
    'DATA_TYPE',
    'DATA_UNIT',
    'SEASONALLY_ADJUSTED',
    'ANNUALIZED',
    'PROVIDER_MEASURE_URL',
    'PROVIDER',
    'SOURCE',
    'SOURCE_DESCRIPTION',
    'COUNTRY',
    'DATASET',
]

METADATA_DEFAULTS = {
    'FREQUENCY':            'A',
    'MULTIPLIER':           0.0,
    'AGGREGATION_TYPE':     'END_OF_PERIOD',
    'UNIT_TYPE':            'LEVEL',
    'DATA_TYPE':            'AMOUNT',
    'DATA_UNIT':            DATA_UNIT,
    'SEASONALLY_ADJUSTED':  'NSA',
    'ANNUALIZED':           False,
    'PROVIDER_MEASURE_URL': BASE_URL,
    'PROVIDER':             'AfricaAI',
    'SOURCE':               'TII',
    'SOURCE_DESCRIPTION':   'Taiwan Insurance Institute',
    'COUNTRY':              'TWN',
    'DATASET':              DATASET_NAME,
}
