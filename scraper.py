# scraper.py
# Downloads the "Acquisitions of Investments by Life Insurance Industry"
# PDF from the Taiwan Insurance Institute (TII) website using Selenium stealth.

import os
import sys
import time
import glob
import logging
import subprocess
import random
import requests

import config

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Chrome version detection (Windows dev + Linux Docker)
# ─────────────────────────────────────────────────────────────────────────────

def get_chrome_version():
    """Detect Chrome major version — works on Windows (dev) and Linux (Docker)."""
    if sys.platform == 'win32':
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r'Software\Google\Chrome\BLBeacon',
            )
            return winreg.QueryValueEx(key, 'version')[0].split('.')[0]
        except Exception:
            pass
    for cmd in ['google-chrome', 'google-chrome-stable',
                'chromium', 'chromium-browser']:
        try:
            out = subprocess.check_output(
                [cmd, '--version'], stderr=subprocess.DEVNULL
            ).decode()
            return out.strip().split()[-1].split('.')[0]
        except Exception:
            continue
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Helper: wait utilities
# ─────────────────────────────────────────────────────────────────────────────

def _human_delay(lo=0.4, hi=1.2):
    """Small random pause to mimic human speed."""
    time.sleep(random.uniform(lo, hi))


def _wait_and_click(driver, by, value, timeout=None, description='element'):
    """Wait for an element to be clickable, scroll into view, then click."""
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    timeout = timeout or config.WAIT_TIMEOUT
    wait = WebDriverWait(driver, timeout)
    el = wait.until(EC.element_to_be_clickable((by, value)))
    driver.execute_script('arguments[0].scrollIntoView({block:"center"});', el)
    _human_delay()
    el.click()
    logger.debug(f'Clicked: {description}')
    return el


def _wait_for(driver, by, value, timeout=None, description='element'):
    """Wait for element presence and return it."""
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    timeout = timeout or config.WAIT_TIMEOUT
    wait = WebDriverWait(driver, timeout)
    el = wait.until(EC.presence_of_element_located((by, value)))
    logger.debug(f'Found: {description}')
    return el


# ─────────────────────────────────────────────────────────────────────────────
# Build driver
# ─────────────────────────────────────────────────────────────────────────────

def _build_driver(download_dir):
    """Create a Selenium stealth Chrome driver configured for PDF download."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    try:
        from selenium_stealth import stealth
    except ImportError:
        stealth = None

    abs_dl = os.path.abspath(download_dir)
    os.makedirs(abs_dl, exist_ok=True)

    opts = Options()
    if config.HEADLESS_MODE:
        opts.add_argument('--headless=new')
        opts.add_argument('--disable-gpu')

    opts.add_argument('--no-sandbox')
    opts.add_argument('--disable-dev-shm-usage')
    opts.add_argument('--window-size=1920,1080')
    opts.add_argument('--disable-blink-features=AutomationControlled')
    opts.add_argument(
        'user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/131.0.0.0 Safari/537.36'
    )

    prefs = {
        'download.default_directory': abs_dl,
        'download.prompt_for_download': False,
        'download.directory_upgrade': True,
        'safebrowsing.enabled': False,
        # Disable Chrome's built-in PDF viewer so PDFs download directly
        'plugins.always_open_pdf_externally': True,
    }
    opts.add_experimental_option('prefs', prefs)
    opts.add_experimental_option('excludeSwitches', ['enable-automation'])
    opts.add_experimental_option('useAutomationExtension', False)

    driver = webdriver.Chrome(options=opts)
    driver.set_page_load_timeout(config.WAIT_TIMEOUT * 2)

    # Apply selenium-stealth if available
    if stealth is not None:
        stealth(
            driver,
            languages=['en-US', 'en'],
            vendor='Google Inc.',
            platform='Win32',
            webgl_vendor='Intel Inc.',
            renderer='Intel Iris OpenGL Engine',
            fix_hairline=True,
        )
        logger.info('Selenium stealth applied')

    # Suppress navigator.webdriver flag
    driver.execute_cdp_cmd(
        'Page.addScriptToEvaluateOnNewDocument',
        {'source': 'Object.defineProperty(navigator,"webdriver",'
                    '{get:()=>undefined})'},
    )

    logger.info(f'Chrome driver ready — download dir: {abs_dl}')
    return driver


# ─────────────────────────────────────────────────────────────────────────────
# Step helpers
# ─────────────────────────────────────────────────────────────────────────────

def _click_category(driver):
    """
    Click 'The Statistics of Life Insurance Finance' link on the landing page.
    The link navigates to index.html?category=52.
    """
    from selenium.webdriver.common.by import By

    logger.info(f'Clicking category: {config.SEARCH_CATEGORY_LABEL}')

    # Find the link by its title attribute
    link = _wait_and_click(
        driver, By.CSS_SELECTOR,
        f'a[title="{config.SEARCH_CATEGORY_LABEL}"]',
        description=config.SEARCH_CATEGORY_LABEL,
    )
    _human_delay(2.0, 3.0)
    logger.info('Category selected — page reloaded')


def _enter_year_and_search(driver, year):
    """
    Enter a year into the input field and click Search.
    Returns True if data was found, False if no data (I/O Error or empty).
    """
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    logger.info(f'Searching for year: {year}')

    # Wait for the year input field to appear
    year_input = _wait_for(
        driver, By.CSS_SELECTOR, 'input#input1',
        description='Year input field',
    )

    # Clear and type year
    year_input.clear()
    _human_delay(0.3, 0.6)
    year_input.send_keys(str(year))
    _human_delay(0.5, 1.0)

    # Click the Search button
    _wait_and_click(
        driver, By.CSS_SELECTOR,
        'button[title="Search"][type="submit"]',
        description='Search button',
    )
    _human_delay(3.0, 5.0)

    # Check if data was returned or if we got an error/empty page
    page_source = driver.page_source

    # Check for I/O Error or no data indicators
    if 'I/O Error' in page_source or 'Connection reset' in page_source:
        logger.info(f'No data available for year {year} (I/O Error)')
        return False

    # Check if we got statistical records
    if 'statistical records are available' in page_source:
        logger.info(f'Data found for year {year}')
        return True

    # Check for the download links area
    if 'annexBlk download' in page_source:
        logger.info(f'Data found for year {year}')
        return True

    logger.info(f'No data found for year {year}')
    return False


def _find_and_get_pdf_url(driver):
    """
    Find the 'Acquisitions of Investments...' PDF link and return its URL.
    """
    from selenium.webdriver.common.by import By

    logger.info('Looking for Acquisitions of Investments PDF link...')

    # Find all download links
    links = driver.find_elements(By.CSS_SELECTOR, '.annexBlk.download ul li a')

    for link in links:
        title = link.get_attribute('title') or ''
        text = link.text or ''

        # Match against target PDF label (normalize whitespace for comparison)
        normalized_title = ' '.join(title.split())
        normalized_text = ' '.join(text.split())

        if 'Acquisitions' in normalized_title or 'Acquisitions' in normalized_text:
            pdf_url = link.get_attribute('href')
            logger.info(f'Found PDF link: {pdf_url}')
            return pdf_url

    raise RuntimeError('Acquisitions of Investments PDF link not found on page')


def _download_pdf_directly(pdf_url, download_dir):
    """
    Download the PDF file directly using requests.
    Tries HTTPS first, then HTTP. Returns the path to the saved file.
    """
    os.makedirs(download_dir, exist_ok=True)

    # Extract filename from URL
    filename = pdf_url.split('/')[-1]
    save_path = os.path.join(download_dir, filename)

    headers = {
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/131.0.0.0 Safari/537.36'
        ),
        'Referer': config.BASE_URL,
    }

    # Try HTTPS first (site redirects http→https), then original URL
    urls_to_try = []
    if pdf_url.startswith('http://'):
        urls_to_try.append(pdf_url.replace('http://', 'https://'))
    urls_to_try.append(pdf_url)

    last_error = None
    for url in urls_to_try:
        try:
            logger.info(f'Downloading PDF: {url}')
            response = requests.get(
                url, headers=headers, timeout=90, stream=True, verify=True
            )
            response.raise_for_status()

            with open(save_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)

            file_size = os.path.getsize(save_path)
            logger.info(f'PDF downloaded: {filename} ({file_size:,} bytes)')
            return save_path

        except Exception as e:
            last_error = e
            logger.warning(f'Download failed for {url}: {e}')
            continue

    raise RuntimeError(f'All download attempts failed: {last_error}')


def _download_pdf_via_selenium(driver, pdf_url, download_dir):
    """
    Fallback: use the existing Selenium driver to download the PDF.
    Navigates directly to the PDF URL (Chrome prefs set to auto-download PDFs).
    """
    os.makedirs(download_dir, exist_ok=True)

    # Ensure HTTPS
    url = pdf_url.replace('http://', 'https://') if pdf_url.startswith('http://') else pdf_url
    logger.info(f'Downloading PDF via Selenium: {url}')

    driver.get(url)
    time.sleep(10)

    # Wait for the PDF file to appear in the download directory
    return _wait_for_downloaded_file(download_dir)


def _wait_for_downloaded_file(download_dir, timeout=None):
    """
    Poll the download directory until a .pdf file appears
    (and no .crdownload / .tmp partial files remain).
    """
    timeout = timeout or config.DOWNLOAD_WAIT_TIME
    abs_dir = os.path.abspath(download_dir)
    logger.info(f'Waiting for download in: {abs_dir} (timeout={timeout}s)')

    start = time.time()
    while time.time() - start < timeout:
        partials = (
            glob.glob(os.path.join(abs_dir, '*.crdownload'))
            + glob.glob(os.path.join(abs_dir, '*.tmp'))
        )
        pdf_files = glob.glob(os.path.join(abs_dir, '*.pdf'))

        if pdf_files and not partials:
            pdf_files.sort(key=os.path.getmtime, reverse=True)
            result = pdf_files[0]
            file_size = os.path.getsize(result)
            logger.info(f'Download complete: {os.path.basename(result)} ({file_size:,} bytes)')
            return result

        time.sleep(2)

    raise RuntimeError(f'Download timed out after {timeout}s — no .pdf file in {abs_dir}')


# ─────────────────────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────────────────────

def download():
    """
    Full TII scraping workflow:
    1. Navigate to the TII statistics page
    2. Click 'The Statistics of Life Insurance Finance'
    3. Search for the next year after the last year in master data
    4. If no data, try previous years
    5. Find and download the Acquisitions of Investments PDF
    6. Return (pdf_path, data_year)

    Returns:
        tuple: (pdf_file_path, year) — path to downloaded PDF and the year it covers
    """
    download_dir = config.DOWNLOAD_RUN_DIR
    os.makedirs(download_dir, exist_ok=True)

    # Determine which year to search for
    last_master_year = config.get_last_master_year()
    if last_master_year:
        search_year = last_master_year + 1
        logger.info(f'Last year in master: {last_master_year} — searching for {search_year}')
    else:
        # No master data — start from current year
        search_year = datetime.now().year
        logger.info(f'No master data — searching for current year: {search_year}')

    driver = None
    try:
        driver = _build_driver(download_dir)

        # Navigate to the TII statistics page
        logger.info(f'Navigating to: {config.BASE_URL}')
        driver.get(config.BASE_URL)
        time.sleep(config.PAGE_LOAD_DELAY)
        logger.info('Page loaded')

        # Click on 'The Statistics of Life Insurance Finance'
        _click_category(driver)

        # Try searching for years (start from target, go backwards if needed)
        data_found = False
        data_year = search_year

        for attempt_year in range(search_year, search_year - 5, -1):
            if attempt_year < 1996:
                break

            data_found = _enter_year_and_search(driver, attempt_year)

            if data_found:
                data_year = attempt_year
                break

            # Go back and try previous year
            logger.info(f'Going back to try year {attempt_year - 1}...')
            driver.back()
            _human_delay(2.0, 3.0)

            # Re-click category if needed (page might have reset)
            try:
                from selenium.webdriver.common.by import By
                _wait_for(
                    driver, By.CSS_SELECTOR, 'input#input1',
                    timeout=5, description='Year input',
                )
            except Exception:
                # Page reset — re-navigate
                driver.get(config.BASE_URL)
                time.sleep(config.PAGE_LOAD_DELAY)
                _click_category(driver)

        if not data_found:
            raise RuntimeError(
                f'No data found for years {search_year} to {search_year - 4}'
            )

        logger.info(f'Data available for year: {data_year}')

        # Find the PDF link
        pdf_url = _find_and_get_pdf_url(driver)

        # Download PDF — try requests first, fall back to Selenium
        try:
            pdf_path = _download_pdf_directly(pdf_url, download_dir)
        except Exception as e:
            logger.warning(f'Direct download failed: {e} — trying Selenium fallback')
            pdf_path = _download_pdf_via_selenium(driver, pdf_url, download_dir)

        return pdf_path, data_year

    finally:
        if driver:
            driver.quit()
            logger.info('Browser closed')


# Need this import at module level for the download function's fallback
from datetime import datetime
