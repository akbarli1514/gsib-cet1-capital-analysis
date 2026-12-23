# Data notes

I built the panel from public regulatory and accounting disclosures. I did not fill gaps with estimated or hand-typed capital figures.

## Sources

1. US G-SIBs: SEC EDGAR Form 10-K XBRL instance documents for JPMorgan Chase, Bank of America, Citigroup, Goldman Sachs, Morgan Stanley, Wells Fargo, BNY Mellon and State Street. Filing indexes come from the EDGAR company atom feeds. I take the holding-company figure and, where both are tagged, the Basel III Standardized approach.
2. EU G-SIBs, and UK G-SIBs while they were still in the sample: EBA EU-wide Transparency Exercise `tr_oth.csv` files for the 2016-2025 exercises. I use fully loaded CET1 capital, the fully loaded CET1 ratio, total risk exposure amount, fully phased-in leverage ratio, profit attributable to owners of the parent, total equity and total assets.
3. Sample definition: FSB list of G-SIBs published on 27 November 2025.

## Coverage

- US: fiscal years 2015-2025, from 10-K filings.
- EU: year-end 2015-2024, from the Transparency Exercise.
- UK: year-end 2015-2019, while HSBC, Barclays and Standard Chartered were still in the EBA files.

EBA amounts are published in EUR million. I store them in euro units in the processed panel. US 10-K amounts are in US dollars. Ratio comparisons do not need a currency conversion. Level comparisons of capital or RWA across regions do.

## Processed files

- `processed/us_10k_extract.csv`
- `processed/eba_extract.csv`
- `processed/gsib_cet1_panel.csv`
- `processed/gsib_cet1_decomposition.csv`

Each panel row keeps the source URL and the extraction date.

## Reproduction

```bash
python scripts/run_analysis.py
```

Raw downloads are written under `data/raw/` and are not stored in git.

## SEC access note

SEC EDGAR asks automated clients to send a User-Agent with a contact email. The GitHub noreply address was rejected with HTTP 403 from this environment, so the fetch code uses a declared name-and-email User-Agent.
