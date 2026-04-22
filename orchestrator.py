# orchestrator.py
# Wires the full TLIAD pipeline: download → extract → generate.

import sys
import logging

import config
from scraper import download
from extractor import TIIPdfParser
from file_generator import FileGenerator

logger = logging.getLogger(__name__)


def main():
    """Run the full pipeline. Returns 0 on success, 1 on failure."""
    logging.basicConfig(
        stream=sys.stdout,
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
    )

    # Silence noisy third-party loggers
    for noisy in ('selenium', 'selenium.webdriver', 'urllib3',
                   'urllib3.connectionpool', 'camelot', 'pdfminer'):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    try:
        logger.info('=== TLIAD pipeline started ===')
        logger.info(f'Timestamp: {config.RUN_TIMESTAMP}')
        logger.info(f'Source:    {config.BASE_URL}')
        logger.info(f'Master:   {config.MASTER_FILE}')

        # ── Step 1: Download ─────────────────────────────────────────────
        logger.info('Step 1: Downloading PDF from TII...')
        pdf_path, data_year = download()
        logger.info(f'Downloaded: {pdf_path} (year: {data_year})')

        # ── Step 2: Extract ──────────────────────────────────────────────
        logger.info('Step 2: Extracting data from PDF...')
        parser = TIIPdfParser()
        parsed = parser.parse_pdf(pdf_path)

        if not parsed or not parsed.get('data'):
            logger.error('No data extracted — aborting')
            return 1

        extracted_year = parsed['year'] or data_year
        extracted_data = parsed['data']

        logger.info(
            f'Extracted: {len(extracted_data)}/{len(config.SERIES_DEFINITIONS)} '
            f'series for year {extracted_year}'
        )

        # ── Step 3: Generate output files ────────────────────────────────
        logger.info('Step 3: Generating output files...')
        generator = FileGenerator()
        output_files = generator.generate_files(
            extracted_year, extracted_data, config.OUTPUT_RUN_DIR
        )

        # ── Summary ──────────────────────────────────────────────────────
        logger.info('=== TLIAD pipeline completed successfully ===')
        logger.info(f'Output dir:  {config.OUTPUT_RUN_DIR}')
        logger.info(f'Latest dir:  {config.LATEST_OUTPUT_DIR}')
        logger.info(f'DATA: {output_files["data_file"]}')
        logger.info(f'META: {output_files["meta_file"]}')
        logger.info(f'ZIP:  {output_files["zip_file"]}')

        return 0

    except Exception as e:
        logger.exception(f'Pipeline failed: {e}')
        return 1
