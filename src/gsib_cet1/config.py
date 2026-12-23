"""Sample definition, source URLs, and extraction settings."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUT_DIR = ROOT / "outputs"

# SEC asks automated clients to declare a User-Agent with a contact email.
# The GitHub noreply address was rejected with HTTP 403 from this environment.
SEC_USER_AGENT = "Matin Akbarli Research matin.akbarli.research@example.com"
DEFAULT_USER_AGENT = SEC_USER_AGENT

# US G-SIBs on the FSB November 2025 list. Figures come from Form 10-K XBRL.
US_BANKS = [
    {"bank_id": "JPM", "name": "JPMorgan Chase", "cik": "0000019617", "country": "US", "region": "US"},
    {"bank_id": "BAC", "name": "Bank of America", "cik": "0000070858", "country": "US", "region": "US"},
    {"bank_id": "C", "name": "Citigroup", "cik": "0000831001", "country": "US", "region": "US"},
    {"bank_id": "GS", "name": "Goldman Sachs", "cik": "0000886982", "country": "US", "region": "US"},
    {"bank_id": "MS", "name": "Morgan Stanley", "cik": "0000895421", "country": "US", "region": "US"},
    {"bank_id": "WFC", "name": "Wells Fargo", "cik": "0000072971", "country": "US", "region": "US"},
    {"bank_id": "BK", "name": "BNY Mellon", "cik": "0001390777", "country": "US", "region": "US"},
    {"bank_id": "STT", "name": "State Street", "cik": "0000093751", "country": "US", "region": "US"},
]

# EU G-SIBs on the FSB November 2025 list. Figures come from EBA Transparency Exercise CSVs.
EU_BANKS = [
    {"bank_id": "BNP", "name": "BNP Paribas", "lei": "R0MUWSFPU8MPRO8K5P83", "country": "FR", "region": "EU"},
    {"bank_id": "DB", "name": "Deutsche Bank", "lei": "7LTWFZYICNSX8D621K86", "country": "DE", "region": "EU"},
    {"bank_id": "GCA", "name": "Groupe Credit Agricole", "lei": "FR969500TJ5KRTCJQWXH", "country": "FR", "region": "EU"},
    {"bank_id": "BPCE", "name": "Groupe BPCE", "lei": "FR9695005MSX1OYEMGDF", "country": "FR", "region": "EU"},
    {"bank_id": "ING", "name": "ING Groep", "lei": "549300NYKK9MWM7GGW15", "country": "NL", "region": "EU"},
    {"bank_id": "SAN", "name": "Banco Santander", "lei": "5493006QMFDDMYWIAM13", "country": "ES", "region": "EU"},
    {"bank_id": "SG", "name": "Societe Generale", "lei": "O2RNE8IBXP4R0TD8PU41", "country": "FR", "region": "EU"},
]

# UK G-SIBs appear in the EBA files through the 2020 exercise (year-end 2019).
UK_BANKS = [
    {"bank_id": "HSBC", "name": "HSBC", "lei": "MLU0ZO3ML4LN2LL2TL39", "country": "GB", "region": "UK"},
    {"bank_id": "BCS", "name": "Barclays", "lei": "G5GSEF7VJP5I7OUK5573", "country": "GB", "region": "UK"},
    {"bank_id": "STAN", "name": "Standard Chartered", "lei": "U4LOSYZ7YG4W3S5F2G91", "country": "GB", "region": "UK"},
]

EBA_FILES = {
    2016: "https://www.eba.europa.eu/sites/default/files/documents/10180/1681546/de2d50e2-5dac-4592-b57c-1503f5f5a600/tr_oth.csv",
    2017: "https://www.eba.europa.eu/sites/default/files/documents/10180/2027702/acf4b8b4-07d7-40fe-a0b1-7dd067041a71/tr_oth.csv",
    2018: "https://www.eba.europa.eu/sites/default/files/documents/10180/2518657/85f729ae-90cd-4eb3-ad78-8e87081e157e/tr_oth.csv",
    2019: "https://www.eba.europa.eu/sites/default/files/document_library/Risk%20Analysis%20and%20Data/EU%20Wide%20Transparency%20Exercise/2019/Full%20database/tr_oth.csv",
    2020: "https://eba.europa.eu/sites/default/files/document_library/Risk%20Analysis%20and%20Data/EU%20Wide%20Transparency%20Exercise/2020/Full%20database/885655/tr_oth.csv",
    2021: "https://www.eba.europa.eu/assets/TE2021/Full_database/tr_oth.csv",
    2022: "https://www.eba.europa.eu/assets/TE2022/Full_database/tr_oth.csv",
    2023: "https://www.eba.europa.eu/assets/TE2023/Full_database/837203/tr_oth.csv",
    2024: "https://www.eba.europa.eu/assets/TE2024/Full_database/256109/tr_oth.csv",
    2025: "https://www.eba.europa.eu/assets/TE2025/Full_database/883401/tr_oth.csv",
}

FSB_LIST_URL = "https://www.fsb.org/2025/11/2025-list-of-global-systemically-important-banks-g-sibs/"
FSB_LIST_PDF = "https://www.fsb.org/uploads/P271125.pdf"

# Fiscal years covered by US 10-K filings used here.
US_FISCAL_YEARS = list(range(2015, 2026))
# Year-end dates covered by EBA exercises 2016-2025.
EU_FISCAL_YEARS = list(range(2015, 2025))
