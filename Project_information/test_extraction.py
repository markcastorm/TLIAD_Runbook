"""Test the extractor against all sample PDFs and compare with expected CSV."""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import logging
logging.basicConfig(stream=sys.stdout, level=logging.INFO,
                    format='%(asctime)s [%(levelname)s] %(message)s')

import config
from extractor import TIIPdfParser

BASE = os.path.dirname(os.path.abspath(__file__))
PDFS = [
    os.path.join(BASE, 'Project_information', 'pdf samples', 'PDF2040_2022.pdf'),
    os.path.join(BASE, 'Project_information', 'pdf samples', 'PDF2040_2023.pdf'),
    os.path.join(BASE, 'Project_information', 'PDF2040_2024.pdf'),
]

# Expected values from the sample CSV (2023 and 2024 rows)
EXPECTED = {
    2023: [363996308, 5987984507, 1114850387, 545691006, 1919624709, 622968996,
           156541994, 1590301002, -142741362, 1621077218, 1468118875, 152958343,
           617306073, 488671991, 21857811353, 129733974, 12827546, 21610960,
           139395369, 31390732477],
    2024: [377449706, 6212549027, 1053026789, 496808370, 1991678279, 623920960,
           150344341, 1902699332, -184025986, 1652051277, 1500425176, 151626101,
           650649873, 455031507, 23025710216, 145590588, 15209481, -20450490,
           127292579, 32857551163],
}

parser = TIIPdfParser()

for pdf_path in PDFS:
    if not os.path.exists(pdf_path):
        print(f"\nSKIP: {pdf_path}")
        continue

    print(f"\n{'='*70}")
    result = parser.parse_pdf(pdf_path)
    year = result['year']
    data = result['data']

    print(f"\n  RESULTS for {year}:")
    print(f"  {'#':>2}  {'Series Code':<25} {'Label':<55} {'Amount':>20}")
    print(f"  {'─'*2}  {'─'*25} {'─'*55} {'─'*20}")

    for idx, (suffix, label) in enumerate(config.SERIES_DEFINITIONS):
        code = f'TLIAD.{suffix}.A'
        value = data.get(idx)
        val_str = f'{value:>20,}' if value is not None else f'{"MISSING":>20}'
        print(f"  {idx:2d}  {code:<25} {label:<55} {val_str}")

    # Compare with expected if available
    if year in EXPECTED:
        print(f"\n  VERIFICATION vs expected CSV ({year}):")
        expected = EXPECTED[year]
        all_ok = True
        for idx, exp_val in enumerate(expected):
            actual = data.get(idx)
            match = "OK" if actual == exp_val else "MISMATCH"
            if actual != exp_val:
                all_ok = False
                print(f"    [{match}] idx={idx} {config.SERIES_DEFINITIONS[idx][1]}: "
                      f"expected={exp_val:,} actual={actual}")
        if all_ok:
            print(f"    ALL {len(expected)} VALUES MATCH!")
