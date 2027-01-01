# Data notes

I built the panel from public regulatory and accounting disclosures. I did not fill gaps with estimated or hand-typed capital figures.

## Sources

1. US G-SIBs: SEC EDGAR Form 10-K XBRL instance documents for JPMorgan Chase, Bank of America, Citigroup, Goldman Sachs, Morgan Stanley, Wells Fargo, BNY Mellon and State Street. Filing indexes come from the EDGAR company atom feeds. I take the holding-company figure and, where both are tagged, the Basel III Standardized approach. Total assets come from `us-gaap:Assets` on the consolidated, undimensioned year-end context. Common dividends and common share repurchases come from the same 10-K instances. Supplementary leverage exposure comes from the holding-company SLR denominator tagged in those instances. The output-floor check keeps both holding-company Standardized and Advanced RWA when both are tagged.
2. EU G-SIBs, and UK G-SIBs while they were still in the sample: EBA EU-wide Transparency Exercise `tr_oth.csv` files for the 2016-2025 exercises. I use fully loaded CET1 capital, the fully loaded CET1 ratio, total risk exposure amount, fully phased-in leverage ratio, profit attributable to owners of the parent, total equity and total assets. The RWA composition check uses the risk-exposure items in the same files. I checked those item codes against the downloaded CSVs and the EBA SDD dictionaries.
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
- `processed/us_leverage_exposure.csv`
- `processed/cet1_leverage_decomposition.csv`
- `processed/us_advanced_standardized_rwa.csv`
- `processed/eba_rwa_composition.csv`

The three-way file uses CET1 capital, RWA and total assets. US total assets are the `Assets` tag from the same 10-K XBRL instances. EBA total assets are present from 2018. I treat total assets as a balance-sheet proxy for leverage exposure.

The leverage-exposure file keeps the tagged SLR denominator, the tagged SLR, Tier 1 capital, and the source URL. Citigroup starts in 2015. JPMorgan Chase and Goldman Sachs start in 2017. Bank of America, Morgan Stanley, Wells Fargo and BNY Mellon start in 2018. State Street does not tag the SLR or the exposure in these XBRL instances. I do not fill that gap from the printed 10-K table. The leverage decomposition uses CET1 capital, RWA and the tagged exposure.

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

## US leverage exposure tags

I take holding-company year-end facts. I skip subsidiary facts and Tier 1 component lines.

Direct exposure tags, as used by the banks in this sample:

1. `TotalLeverageExposure`, used by JPMorgan Chase, Citigroup and Wells Fargo.
2. `SupplementaryLeverageRatioLeverageExposure`, used by Bank of America.
3. `SupplementaryLeverageExposure`, used by Goldman Sachs.
4. `SupplementalLeverageExposure`, used by Morgan Stanley.
5. `LeverageExposureforSLRPurposes`, used by BNY Mellon.

If a direct exposure tag is missing and both Tier 1 capital and the SLR are tagged, I can recover exposure as Tier 1 capital divided by the SLR. In this extract every tagged exposure comes from a direct tag. I also keep `SupplementaryLeverageRatio` and `TierOneRiskBasedCapital` so the tagged SLR can be checked against Tier 1 capital divided by exposure.

The SLR denominator is a quarterly average. Year-end `Assets` is a point-in-time balance-sheet total. BNY Mellon can exclude qualifying central-bank deposits from the SLR denominator, so its tagged exposure can sit below year-end assets.

## US Advanced and Standardized RWA tags

I take holding-company year-end `RiskWeightedAssets` or `TotalRiskWeightedAssets`. I keep a bank-year only when both approaches are tagged. Approach labels come from dimension members such as `StandardizedApproachMember`, `AdvancedApproachMember`, `BaselIIIStandardizedMember` and `BaselIIIAdvancedMember`. Wells Fargo 2015-2016 uses `AdvanceApproachUnderBaselThreeMember`. I skip component RWA lines, including BNY Mellon credit, market and operational risk pieces.

Citigroup tags both approaches from 2018. Morgan Stanley does not tag both holding-company approaches for the same year in these instances. I do not fill those gaps from the printed 10-K table. Where a later filing restates an earlier year, I keep the later figure.

## EBA RWA composition items

I keep year-end rows for the EU and UK G-SIBs in the sample. Amounts are published in EUR million. I store them in euro units.

For the 2016-2018 exercises I use:

- `1620201` / `1720201` / `1820201`: Risk exposure amount for credit exposures
- `1620207` / `1720207` / `1820207`: Risk exposure amount for Credit Valuation Adjustment
- `1620205` / `1720205` / `1820205`: Market risk
- `1620208` / `1720208` / `1820208`: Operational risk
- `1620209` / `1720209` / `1820209`: Other risk exposure amounts
- `1620210` / `1720210` / `1820210`: Total Risk exposure amount

Those files do not report an SA versus IRB credit RWA split. I leave those cells empty.

From the 2019 exercise I use the RWA OV1 items, for example `2520201` to `2520220` in the 2025 file. Credit risk is credit risk excluding CCR and securitisations, plus CCR, settlement risk and banking-book securitisation. CVA stays separate. The SA line is the standardised "of which" item. IRB is foundation IRB plus advanced IRB plus equity IRB. The IRB share uses credit risk excluding CCR and securitisations as the denominator, because that is the line EBA splits.

## Reproduction

```bash
python scripts/run_analysis.py
```

Raw downloads are written under `data/raw/` and are not stored in git.

## SEC access note

SEC EDGAR asks automated clients to send a User-Agent with a contact email. The GitHub noreply address was rejected with HTTP 403 from this environment, so the fetch code uses a declared name-and-email User-Agent.
