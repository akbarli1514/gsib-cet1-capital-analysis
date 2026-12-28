# Data notes

I built the panel from public regulatory and accounting disclosures. I did not fill gaps with estimated or hand-typed capital figures.

## Sources

1. US G-SIBs: SEC EDGAR Form 10-K XBRL instance documents for JPMorgan Chase, Bank of America, Citigroup, Goldman Sachs, Morgan Stanley, Wells Fargo, BNY Mellon and State Street. Filing indexes come from the EDGAR company atom feeds. I take the holding-company figure and, where both are tagged, the Basel III Standardized approach. Total assets come from `us-gaap:Assets` on the consolidated, undimensioned year-end context. Common dividends and common share repurchases come from the same 10-K instances.
2. EU G-SIBs, and UK G-SIBs while they were still in the sample: EBA EU-wide Transparency Exercise `tr_oth.csv` files for the 2016-2025 exercises. I use fully loaded CET1 capital, the fully loaded CET1 ratio, total risk exposure amount, fully phased-in leverage ratio, profit attributable to owners of the parent, total equity and total assets.
3. Sample definition: FSB list of G-SIBs published on 27 November 2025.

## Coverage

- US: fiscal years 2015-2025, from 10-K filings.
- EU: year-end 2015-2024, from the Transparency Exercise.
- UK: year-end 2015-2019, while HSBC, Barclays and Standard Chartered were still in the EBA files.

EBA amounts are published in EUR million. I store them in euro units in the processed panel. US 10-K amounts are in US dollars. Ratio comparisons do not need a currency conversion. Level comparisons of capital or RWA across regions do.

## Processed files

- `processed/us_10k_extract.csv`
- `processed/us_payouts.csv`
- `processed/eba_extract.csv`
- `processed/gsib_cet1_panel.csv`
- `processed/gsib_cet1_decomposition.csv`
- `processed/cet1_decomposition.csv`

The three-way file uses CET1 capital, RWA and total assets. US total assets are the `Assets` tag from the same 10-K XBRL instances. EBA total assets are present from 2018. I treat total assets as a balance-sheet proxy for leverage exposure.

Each panel row keeps the source URL and the extraction date.

## US payout tags

I take annual facts with a fiscal year ending 31 December. Cash-flow amounts are stored as non-negative outflows.

Common dividends, in order:

1. `PaymentsOfDividendsCommonStock`, used by Wells Fargo and BNY Mellon.
2. `DividendsCommonStockCash`, used by Bank of America and State Street. Bank of America does not tag `PaymentsOfDividends` or `PaymentsOfDividendsCommonStock` in this window.
3. `PaymentsOfDividends` minus preferred dividends, when the cash-flow total includes preferred stock. JPMorgan Chase, Citigroup, Goldman Sachs, Morgan Stanley and, as a check, State Street use a total dividend cash-flow line. I subtract `PaymentsOfDividendsPreferredStockAndPreferenceStock`, then `DividendsPreferredStockCash`, then `DividendsPreferredStock`.
4. `PaymentsOfDividends` alone, only if no preferred amount is tagged.
5. `PaymentsOfOrdinaryDividends` minus preferred dividends, as a last fallback.

Common share repurchases, in order:

1. `PaymentsForRepurchaseOfCommonStock`.
2. `StockRepurchasedAndRetiredDuringPeriodValue`.
3. `StockRepurchasedDuringPeriodValue`. Morgan Stanley does not tag `PaymentsForRepurchaseOfCommonStock` in this window. Its cash-flow repurchase line also includes employee tax withholding, so I use the common-stock repurchase amount from the equity statement.

The payout file keeps the tag or method used for each bank-year.

## Reproduction

```bash
python scripts/run_analysis.py
```

Raw downloads are written under `data/raw/` and are not stored in git.

## SEC access note

SEC EDGAR asks automated clients to send a User-Agent with a contact email. The GitHub noreply address was rejected with HTTP 403 from this environment, so the fetch code uses a declared name-and-email User-Agent.
