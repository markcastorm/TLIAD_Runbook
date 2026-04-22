# extractor.py
# Parse the downloaded TII PDF and extract "Acquisitions of Investments" data.
# Uses camelot (stream mode) for table extraction.

import os
import re
import logging

import camelot
import pandas as pd

import config

logger = logging.getLogger(__name__)


class TIIPdfParser:
    """
    Parses the TII "Acquisitions of Investments by Life Insurance Industry"
    PDF and extracts the Amount column values mapped to SIMBA series codes.

    Extraction strategy:
      1. Use camelot stream to get a 4-column table (Chinese, English, Amount, %)
      2. Merge multi-line rows (some English labels span 2-3 rows)
      3. Match merged English labels to config.SERIES_DEFINITIONS
      4. Parse amounts (handle commas, negatives, dashes)
    """

    def __init__(self):
        self.logger = logger

    # ─────────────────────────────────────────────────────────────────────
    # Internal helpers
    # ─────────────────────────────────────────────────────────────────────

    def _extract_year_from_table(self, df):
        """
        Detect the data year from the header rows of the camelot table.
        Looks for a 4-digit year (>= 1996) in the first few rows.
        """
        for _, row in df.head(6).iterrows():
            for cell in row:
                cell_str = str(cell).strip()
                match = re.search(r'\b(19\d{2}|20\d{2})\b', cell_str)
                if match:
                    year = int(match.group(1))
                    if year >= 1996:
                        return year
        return None

    def _merge_multiline_rows(self, df):
        """
        Merge rows where English labels span multiple lines.

        Pattern: a row with English text in col1 but no amount in col2
        belongs to the adjacent row that HAS an amount.

        Returns a list of dicts: [{'english': str, 'amount_str': str}, ...]
        """
        # Identify the data rows (skip header rows that contain 'Items', 'Amount', year, etc.)
        data_rows = []
        header_done = False

        for _, row in df.iterrows():
            col0 = str(row.iloc[0]).strip() if pd.notna(row.iloc[0]) else ''
            col1 = str(row.iloc[1]).strip() if len(row) > 1 and pd.notna(row.iloc[1]) else ''
            col2 = str(row.iloc[2]).strip() if len(row) > 2 and pd.notna(row.iloc[2]) else ''

            # Skip header rows
            if not header_done:
                if any(kw in col1.lower() for kw in ['items', 'amount']):
                    continue
                if any(kw in col2.lower() for kw in ['amount', '金']):
                    continue
                if re.match(r'^(19|20)\d{2}$', col2):
                    continue
                if col0 == '' and col1 == '' and col2 == '':
                    continue
                # Check if col0 or col1 has a recognizable label (Chinese or English)
                if col0 or col1:
                    if any(c.isalpha() for c in col0 + col1):
                        header_done = True
                    else:
                        continue

            if header_done:
                data_rows.append({
                    'chinese': col0,
                    'english': col1,
                    'amount_str': col2,
                })

        # Now merge multi-line rows
        merged = []
        i = 0
        while i < len(data_rows):
            row = data_rows[i]
            english = row['english']
            amount_str = row['amount_str']
            chinese = row['chinese']

            # If this row has an amount, it's a complete or start row
            if amount_str and amount_str not in ('', '－', '-'):
                # Check if previous pending text should be prepended
                merged.append({
                    'english': english,
                    'chinese': chinese,
                    'amount_str': amount_str,
                })
                i += 1
            elif english and not amount_str:
                # This is a text-only row — look ahead for the amount
                combined_english = english
                combined_chinese = chinese
                j = i + 1
                found_amount = False

                while j < len(data_rows):
                    next_row = data_rows[j]
                    # Accumulate English text
                    if next_row['english']:
                        combined_english += ' ' + next_row['english']
                    if next_row['chinese']:
                        combined_chinese += ' ' + next_row['chinese']

                    if next_row['amount_str'] and next_row['amount_str'] not in ('', '－', '-'):
                        merged.append({
                            'english': combined_english.strip(),
                            'chinese': combined_chinese.strip(),
                            'amount_str': next_row['amount_str'],
                        })
                        i = j + 1
                        found_amount = True
                        # Consume any trailing text-only rows that belong to this item
                        while i < len(data_rows) and not data_rows[i]['amount_str']:
                            next_eng = data_rows[i]['english']
                            if next_eng:
                                merged[-1]['english'] += ' ' + next_eng
                            i += 1
                        break
                    j += 1

                if not found_amount:
                    # No amount found — skip (might be a continuation after amount)
                    i += 1
            elif chinese and not english and amount_str:
                # Chinese-only row with amount (amount on Chinese line)
                # Look backwards for pending English text
                if merged and not merged[-1].get('_amount_set'):
                    merged[-1]['amount_str'] = amount_str
                    merged[-1]['chinese'] += ' ' + chinese
                    merged[-1]['_amount_set'] = True
                else:
                    merged.append({
                        'english': '',
                        'chinese': chinese,
                        'amount_str': amount_str,
                    })
                i += 1
            else:
                # Skip empty/footnote rows
                i += 1

        return merged

    def _parse_amount(self, amount_str):
        """
        Parse an amount string like '377,449,706' or '-184,025,986' to int.
        Returns None if unparseable.
        """
        if not amount_str:
            return None
        cleaned = amount_str.strip().replace(',', '').replace(' ', '')
        if cleaned in ('', '－', '-', 'n/a'):
            return None
        try:
            return int(cleaned)
        except ValueError:
            try:
                return int(float(cleaned))
            except ValueError:
                return None

    def _match_label(self, english_text):
        """
        Match an English label from the PDF to our SERIES_DEFINITIONS index.
        Uses normalized substring matching.
        Returns the index or None.
        """
        if not english_text:
            return None

        # Normalize: lowercase, collapse whitespace
        normalized = ' '.join(english_text.lower().split())

        # Try exact match first
        if normalized in config.PDF_LABEL_TO_INDEX:
            return config.PDF_LABEL_TO_INDEX[normalized]

        # Try substring match (PDF label contains our target)
        for target_label, idx in config.PDF_LABEL_TO_INDEX.items():
            if target_label in normalized:
                return idx

        # Try reverse (our target contains PDF label) — for truncated labels
        for target_label, idx in config.PDF_LABEL_TO_INDEX.items():
            if normalized in target_label:
                return idx

        return None

    # ─────────────────────────────────────────────────────────────────────
    # Public API
    # ─────────────────────────────────────────────────────────────────────

    def parse_pdf(self, pdf_path):
        """
        Parse the TII PDF and return extracted data.

        Returns:
            dict: {
                'year': int,
                'data': {series_index: amount_int, ...},
                'matched_labels': [str, ...],
                'unmatched_labels': [str, ...],
            }
        """
        self.logger.info(f'Parsing PDF: {pdf_path}')

        # Extract table using camelot stream
        tables = camelot.read_pdf(pdf_path, pages='1', flavor='stream')

        if not tables:
            raise RuntimeError(f'No tables found in PDF: {pdf_path}')

        # Use the largest table (most rows)
        best_table = max(tables, key=lambda t: t.shape[0])
        df = best_table.df
        self.logger.info(
            f'Table extracted: {df.shape[0]} rows x {df.shape[1]} cols, '
            f'accuracy={best_table.accuracy:.1f}%'
        )

        # Detect year
        year = self._extract_year_from_table(df)
        if year:
            self.logger.info(f'Detected year: {year}')
        else:
            self.logger.warning('Could not detect year from PDF table')

        # Merge multi-line rows
        merged_rows = self._merge_multiline_rows(df)
        self.logger.info(f'Merged to {len(merged_rows)} data rows')

        # Match labels and extract amounts
        data = {}
        matched_labels = []
        unmatched_labels = []

        for row in merged_rows:
            english = row['english']
            amount = self._parse_amount(row['amount_str'])

            if amount is None:
                continue

            idx = self._match_label(english)
            if idx is not None:
                data[idx] = amount
                matched_labels.append(english)
                self.logger.debug(
                    f'  [{idx:2d}] {config.SERIES_DEFINITIONS[idx][1]}: {amount:,}'
                )
            else:
                unmatched_labels.append(english)
                self.logger.debug(f'  [--] Unmatched: {english} = {amount:,}')

        # Log summary
        self.logger.info(f'Extraction complete:')
        self.logger.info(f'  Year: {year}')
        self.logger.info(f'  Matched: {len(matched_labels)}/{len(config.SERIES_DEFINITIONS)} series')
        if unmatched_labels:
            self.logger.info(f'  Unmatched (skipped): {unmatched_labels}')

        # Check for missing series
        expected = set(range(len(config.SERIES_DEFINITIONS)))
        found = set(data.keys())
        missing = expected - found
        if missing:
            missing_names = [config.SERIES_DEFINITIONS[i][1] for i in sorted(missing)]
            self.logger.warning(f'  Missing series: {missing_names}')

        return {
            'year': year,
            'data': data,
            'matched_labels': matched_labels,
            'unmatched_labels': unmatched_labels,
        }
