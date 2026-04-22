# file_generator.py
# Generate DATA (.xls), META (.xls), and ZIP output files for TLIAD.
# Also updates the master CSV with new data.

import os
import shutil
import zipfile
import logging

import xlwt
import pandas as pd

import config

logger = logging.getLogger(__name__)


class FileGenerator:
    """
    Generates SIMBA-standard output files:
      - DATA file: 2 header rows (codes + descriptions) + year data rows
      - META file: one row per series with standard metadata columns
      - ZIP file: contains both DATA and META
    Output goes to timestamped folder + 'latest' folder.
    Master CSV is updated with new year's data.
    """

    def __init__(self):
        self.logger = logger

    # ─────────────────────────────────────────────────────────────────────
    # DATA file
    # ─────────────────────────────────────────────────────────────────────

    def create_data_file(self, year_data, output_path):
        """
        Create the DATA Excel file.

        Layout:
            Row 0: [empty] | TLIAD.CASHBANK.A | TLIAD.SECUR.A | ...
            Row 1: [empty] | Cash in Bank      | Securities     | ...
            Row 2: 2023    | 363,996,308       | 5,987,984,507  | ...
            Row 3: 2024    | 377,449,706       | 6,212,549,027  | ...

        Args:
            year_data: dict {year: {series_index: amount, ...}, ...}
            output_path: full path for the output .xls file
        """
        self.logger.info('Creating DATA file...')

        workbook = xlwt.Workbook()
        sheet = workbook.add_sheet('DATA')

        num_series = len(config.SERIES_DEFINITIONS)

        # Row 0: series codes
        sheet.write(0, 0, '')
        for col_idx in range(num_series):
            sheet.write(0, col_idx + 1, config.SERIES_CODES[col_idx])

        # Row 1: series descriptions
        sheet.write(1, 0, '')
        for col_idx in range(num_series):
            sheet.write(1, col_idx + 1, config.SERIES_DESCRIPTIONS[col_idx])

        # Data rows (one per year, sorted)
        years = sorted(year_data.keys())
        for row_offset, year in enumerate(years):
            row_idx = row_offset + 2
            sheet.write(row_idx, 0, year)

            data = year_data[year]
            for col_idx in range(num_series):
                value = data.get(col_idx)
                if value is not None:
                    sheet.write(row_idx, col_idx + 1, value)

        workbook.save(output_path)

        self.logger.info(
            f'DATA file saved: {output_path}  |  '
            f'{len(years)} years x {num_series} series'
        )
        return output_path

    # ─────────────────────────────────────────────────────────────────────
    # META file
    # ─────────────────────────────────────────────────────────────────────

    def create_meta_file(self, output_path):
        """Create the META Excel file. One row per series."""
        self.logger.info('Creating META file...')

        workbook = xlwt.Workbook()
        sheet = workbook.add_sheet('META')

        # Header row
        for col_idx, col_name in enumerate(config.METADATA_COLUMNS):
            sheet.write(0, col_idx, col_name)

        # Data rows
        for series_idx, (suffix, label) in enumerate(config.SERIES_DEFINITIONS):
            row_idx = series_idx + 1

            row_data = {
                'CODE':                 config.SERIES_CODES[series_idx],
                'CODE_MNEMONIC':        config.SERIES_CODE_MNEMONICS[series_idx],
                'DESCRIPTION':          label,
                'FREQUENCY':            config.METADATA_DEFAULTS['FREQUENCY'],
                'MULTIPLIER':           config.METADATA_DEFAULTS['MULTIPLIER'],
                'AGGREGATION_TYPE':     config.METADATA_DEFAULTS['AGGREGATION_TYPE'],
                'UNIT_TYPE':            config.METADATA_DEFAULTS['UNIT_TYPE'],
                'DATA_TYPE':            config.METADATA_DEFAULTS['DATA_TYPE'],
                'DATA_UNIT':            config.METADATA_DEFAULTS['DATA_UNIT'],
                'SEASONALLY_ADJUSTED':  config.METADATA_DEFAULTS['SEASONALLY_ADJUSTED'],
                'ANNUALIZED':           config.METADATA_DEFAULTS['ANNUALIZED'],
                'PROVIDER_MEASURE_URL': config.METADATA_DEFAULTS['PROVIDER_MEASURE_URL'],
                'PROVIDER':             config.METADATA_DEFAULTS['PROVIDER'],
                'SOURCE':               config.METADATA_DEFAULTS['SOURCE'],
                'SOURCE_DESCRIPTION':   config.METADATA_DEFAULTS['SOURCE_DESCRIPTION'],
                'COUNTRY':              config.METADATA_DEFAULTS['COUNTRY'],
                'DATASET':              config.METADATA_DEFAULTS['DATASET'],
            }

            for col_idx, col_name in enumerate(config.METADATA_COLUMNS):
                value = row_data.get(col_name, '')
                sheet.write(row_idx, col_idx, value)

        workbook.save(output_path)

        self.logger.info(
            f'META file saved: {output_path}  |  '
            f'{len(config.SERIES_DEFINITIONS)} series'
        )
        return output_path

    # ─────────────────────────────────────────────────────────────────────
    # ZIP file
    # ─────────────────────────────────────────────────────────────────────

    def create_zip_file(self, data_file, meta_file, zip_path):
        """Bundle DATA and META files into a single ZIP."""
        self.logger.info(f'Creating ZIP: {zip_path}')

        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.write(data_file, os.path.basename(data_file))
            zf.write(meta_file, os.path.basename(meta_file))

        self.logger.info('ZIP created')
        return zip_path

    # ─────────────────────────────────────────────────────────────────────
    # Master data update
    # ─────────────────────────────────────────────────────────────────────

    def update_master(self, new_year, new_data):
        """
        Append new year's data to the master CSV.

        Args:
            new_year: int (e.g. 2024)
            new_data: dict {series_index: amount_int, ...}
        """
        master_path = config.MASTER_FILE
        self.logger.info(f'Updating master: {master_path}')

        if os.path.exists(master_path):
            df = pd.read_csv(master_path)
        else:
            # Create new master with header rows
            cols = [' '] + config.SERIES_CODES
            desc_row = [' '] + config.SERIES_DESCRIPTIONS
            df = pd.DataFrame(columns=cols)
            # Insert description row
            df.loc[0] = desc_row
            df = pd.DataFrame(columns=cols)

        # Check if year already exists
        year_col = df.columns[0]
        existing_years = df[year_col].dropna()
        # Filter out description rows (non-numeric)
        numeric_years = []
        for v in existing_years:
            try:
                numeric_years.append(int(v))
            except (ValueError, TypeError):
                pass

        if new_year in numeric_years:
            self.logger.info(f'Year {new_year} already in master — skipping')
            return

        # Build new row
        new_row = {df.columns[0]: new_year}
        for idx in range(len(config.SERIES_DEFINITIONS)):
            col_name = df.columns[idx + 1] if idx + 1 < len(df.columns) else config.SERIES_CODES[idx]
            value = new_data.get(idx)
            if value is not None:
                new_row[col_name] = f'{value:,}'

        df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
        df.to_csv(master_path, index=False)

        self.logger.info(f'Master updated with year {new_year}')

    # ─────────────────────────────────────────────────────────────────────
    # Generate all outputs
    # ─────────────────────────────────────────────────────────────────────

    def generate_files(self, new_year, new_data, output_dir):
        """
        Generate DATA, META, and ZIP files. The DATA file contains
        the new year + previous year from master (2-year output).

        Args:
            new_year: int
            new_data: dict {series_index: amount_int, ...}
            output_dir: timestamped output directory

        Returns:
            dict with paths to all created files
        """
        os.makedirs(output_dir, exist_ok=True)

        # Build year_data dict: {year: {idx: amount}} for the output
        year_data = {}

        # Get previous year from master
        if os.path.exists(config.MASTER_FILE):
            master_df = pd.read_csv(config.MASTER_FILE)
            year_col = master_df.columns[0]

            for _, row in master_df.iterrows():
                try:
                    row_year = int(row[year_col])
                except (ValueError, TypeError):
                    continue

                # Include previous year
                if row_year == new_year - 1:
                    prev_data = {}
                    for idx in range(len(config.SERIES_DEFINITIONS)):
                        col = master_df.columns[idx + 1] if idx + 1 < len(master_df.columns) else None
                        if col:
                            val = row[col]
                            if pd.notna(val):
                                try:
                                    prev_data[idx] = int(str(val).replace(',', ''))
                                except (ValueError, TypeError):
                                    pass
                    if prev_data:
                        year_data[row_year] = prev_data

        # Add new year
        year_data[new_year] = new_data

        timestamp = config.RUN_TIMESTAMP

        data_filename = config.DATA_FILE_PATTERN.format(timestamp=timestamp)
        meta_filename = config.META_FILE_PATTERN.format(timestamp=timestamp)
        zip_filename  = config.ZIP_FILE_PATTERN.format(timestamp=timestamp)

        data_path = os.path.join(output_dir, data_filename)
        meta_path = os.path.join(output_dir, meta_filename)
        zip_path  = os.path.join(output_dir, zip_filename)

        # Create files
        self.create_data_file(year_data, data_path)
        self.create_meta_file(meta_path)
        self.create_zip_file(data_path, meta_path, zip_path)

        # Copy to 'latest' folder
        latest_dir = config.LATEST_OUTPUT_DIR
        os.makedirs(latest_dir, exist_ok=True)

        latest_data = os.path.join(latest_dir, 'TLIAD_ANNUAL_DATA_latest.xls')
        latest_meta = os.path.join(latest_dir, 'TLIAD_ANNUAL_META_latest.xls')
        latest_zip  = os.path.join(latest_dir, 'TLIAD_ANNUAL_latest.zip')

        shutil.copy2(data_path, latest_data)
        shutil.copy2(meta_path, latest_meta)
        shutil.copy2(zip_path, latest_zip)

        self.logger.info(f'Files copied to latest: {latest_dir}')

        # Update master
        self.update_master(new_year, new_data)

        return {
            'data_file':   data_path,
            'meta_file':   meta_path,
            'zip_file':    zip_path,
            'latest_data': latest_data,
            'latest_meta': latest_meta,
            'latest_zip':  latest_zip,
        }
