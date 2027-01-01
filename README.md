# CET1 capital ratios of G-SIBs

I work in risk reporting, and I started this project because I want a clean public-data view of how large banks rebuilt Common Equity Tier 1 (CET1) after Basel III, and whether higher CET1 ratios line up with profitability.

The sample follows the Financial Stability Board list of G-SIBs published on 27 November 2025. I could download complete, machine-readable series for 18 of those banks:

- United States, Form 10-K XBRL from SEC EDGAR, fiscal years 2015-2025: JPMorgan Chase, Bank of America, Citigroup, Goldman Sachs, Morgan Stanley, Wells Fargo, BNY Mellon, State Street.
- European Union, EBA Transparency Exercise, year-end 2015-2024: BNP Paribas, Deutsche Bank, Groupe Credit Agricole, Groupe BPCE, ING, Santander, Societe Generale.
- United Kingdom, EBA files while those banks were still in the exercise, year-end 2015-2019: HSBC, Barclays, Standard Chartered. Standard Chartered is missing from the 2016 exercise file, so its series starts in 2016.

I did not include the Chinese, Japanese, Canadian or Swiss G-SIBs. I could not get a comparable public bulk file for those banks from the endpoints that were reachable here. UBS, HSBC and the other non-US banks that file 20-F reports with the SEC do not expose CET1 in the companyfacts API, because the figures sit in dimensional notes or custom tags.

## Data

US figures come from the XBRL instance in each Form 10-K. I keep the holding-company number. Where the filing tags both approaches, I keep the Standardized approach, except when the reported CET1 ratio matches the Advanced approach more closely. That happens for BNY Mellon in several years. The ratio used in the analysis is CET1 capital divided by risk-weighted assets from the same filing. I checked it against the tagged ratio. The largest gap in the finished panel is under 5 basis points.

EU and UK figures come from the EBA `tr_oth.csv` files for the 2016-2025 exercises. I use fully loaded CET1 capital, the fully loaded CET1 ratio, and total risk exposure amount. EBA amounts are in euro million. US amounts are in dollars. Ratios do not need a currency conversion.

Profitability is net income divided by average equity (ROE) and average assets (ROA). For the first year of a bank series I use year-end equity or assets. EBA files before the 2021 exercise do not report total equity, so ROE is missing for EU banks in 2015-2019 and for the UK banks in this sample.

Every processed row keeps the source URL and the extraction date (28 December 2026). The source notes are in `data/README.md`.

## Method

If the CET1 ratio is capital divided by RWA, the annual log change splits exactly into a numerator term and a denominator term:

`d log(CET1 ratio) = d log(CET1 capital) - d log(RWA)`

That is the accounting identity behind the Basel III capital-adjustment discussion in Cohen and Scatigna (2016). A positive numerator contribution means CET1 capital rose. A negative denominator contribution means RWA rose and pulled the ratio down.

I also split the same ratio change three ways. RWA density is RWA divided by total assets, so

`CET1 ratio = CET1 capital / total assets / RWA density`

and

`d log(CET1 ratio) = d log(CET1 capital) - d log(total assets) - d log(RWA density)`

The capital contribution is `+d log(CET1 capital)`. The exposure contribution is `-d log(total assets)`. The density contribution is `-d log(RWA density)`. The three terms add back to the log change in the ratio. I then map those log contributions into CET1 percentage points by scaling each term by `(change in the CET1 ratio in percentage points) / (log change in the CET1 ratio)` when the log change is not zero. If the log change is zero, I use a Shapley split of the level change. Readers can therefore read the drivers in log points and in CET1 percentage points.

I also run simple OLS regressions of ROE and ROA on the CET1 ratio, with and without bank and year fixed effects. These are descriptive. They are not a causal estimate of the cost of capital.

## Results

The finished panel has 172 bank-year rows and 18 banks. Mean CET1 in the sample is 13.17%.

| Group | Start | End | Mean CET1 at start | Mean CET1 at end |
| --- | ---: | ---: | ---: | ---: |
| US | 2015 | 2025 | 12.81% | 12.82% |
| EU | 2015 | 2024 | 11.75% | 14.18% |
| UK | 2015 | 2019 | 11.62% | 13.91% |

JPMorgan Chase moves from 11.97% in 2015 to 14.56% in 2025. The 2025 Standardized figures in the 10-K are CET1 capital of USD 288,469 million and RWA of USD 1,981,692 million, which is a 14.56% ratio against the tagged 14.6%. BNP Paribas fully loaded CET1 rises from 10.94% in 2015 to 12.87% in 2024.

Across 154 consecutive annual changes, the average log increase in the CET1 ratio is 0.0111. The average capital contribution is +0.0211 and the average RWA contribution is -0.0100. In 57% of those changes, the capital term is larger in absolute value than the RWA term. EU banks show the clearer pattern: capital accumulation is larger than the drag from RWA growth. In the US, capital growth and RWA growth roughly offset each other, so the average US ratio is almost unchanged between 2015 and 2025.

In the 116 bank-years with ROE, the plain OLS slope of ROE on the CET1 ratio (in percentage points) is -0.00035 (p = 0.82). With bank and year fixed effects the slope is +0.0037 (p = 0.17). I do not read either result as evidence that higher CET1 reduces or raises profitability in this sample. The panel is small, the US and EU definitions are not identical, and ROE is missing for the early EU years.

I also ran the same ROE check on lagged CET1, so this year's profit is not paired with a CET1 ratio that already includes this year's retained earnings. In 108 bank-years, the bank and year fixed-effects slope of ROE on lagged CET1 (in percentage points) is -0.0033, with an HC1 p-value of 0.33 and a bank-clustered p-value of 0.48. I still do not read that as a clear profitability effect.

## Payout check

I added a US-only check of shareholder payout against RWA growth and the CET1 ratio. For each US G-SIB year I take common dividends and common share buybacks from the same 10-K XBRL instances. The payout ratio is (common dividends + common buybacks) / net income. I then look at the annual change in the CET1 ratio and the log change in RWA. This is the numerator-versus-denominator question in Cohen and Scatigna (2016): a bank can support the ratio by retaining earnings, or it can see the ratio fall when RWA grows.

Tagging is uneven. Wells Fargo and BNY Mellon report `PaymentsOfDividendsCommonStock`. Bank of America and State Street report `DividendsCommonStockCash`. The other banks report a total dividend cash-flow line, so I subtract preferred dividends. Morgan Stanley does not tag `PaymentsForRepurchaseOfCommonStock` in this window, so I use `StockRepurchasedDuringPeriodValue`. The method notes are in `data/README.md`.

The payout file has 88 US bank-years for 2015-2025. After I keep consecutive years and drop Citigroup 2017, when net income was negative, 79 bank-years remain. The mean payout ratio is 86.4% and the median is 82.5%. In 19 of those 79 years, payout exceeded net income. Mean common buybacks across the eight banks fell from USD 13.7 billion in 2019 to USD 3.1 billion in 2020, when the Federal Reserve suspended share repurchases for large banks, and the mean US CET1 ratio rose by 0.78 percentage points in 2020.

The correlation between the payout ratio and the change in the CET1 ratio is -0.53. The correlation between RWA log growth and the CET1 change is -0.42. In the bank fixed-effects regression of the CET1 change on the payout ratio and RWA growth, the payout coefficient is -0.0126 (HC1 p-value 0.00003) and the RWA-growth coefficient is -0.0745 (HC1 p-value 0.0000004). The R-squared is 0.51. A higher payout ratio and faster RWA growth both line up with a weaker CET1 change in this sample. I read that as a descriptive pattern. Eight banks and 79 changes are a small sample, so I treat the regression as a first look at the association.

![Payout, RWA growth, and CET1 changes](outputs/payout_vs_rwa.png)

The payout summary and regression table are in `outputs/payout_vs_rwa.csv`. The extracted cash amounts are in `data/processed/us_payouts.csv`.

## Three-way CET1 decomposition

I pulled total assets from the live Form 10-K XBRL instances for the eight US G-SIBs. Every US bank-year from 2015 to 2025 has `us-gaap:Assets`. JPMorgan Chase reports USD 4,424,900 million of total assets at year-end 2025. The EBA `tr_oth.csv` files already contain total assets from 2018 onward, so I also compute the three-way split for EU banks in 2019-2024 and for UK banks in 2019. EBA files do not report total assets for 2015-2017, and they do not report the Basel III leverage-exposure amount, so those bank-years stay out of the three-way sample. The usable file has 125 annual changes: 80 US, 42 EU and 3 UK.

The accounting identity holds in the finished file. The largest absolute residual between the log change in the CET1 ratio and the sum of the three log contributions is 6.3e-15. The percentage-point attributions add back to the annual CET1 change.

Across the 80 US changes, the average log change in the CET1 ratio is 0.000087. The average capital contribution is +0.0198, the average exposure contribution is -0.0453, and the average density contribution is +0.0256. In percentage points, the average annual CET1 change is +0.0017. Capital adds +0.27 percentage points, asset growth subtracts 0.60 percentage points, and the fall in RWA density adds +0.34 percentage points. Mean US total assets rise from USD 1,288 billion in 2015 to USD 2,089 billion in 2025. Mean US RWA density falls from 57.4% to 44.2%. In 55 of the 80 US changes, RWA density fell and supported the ratio. Asset growth is the largest absolute driver in 32 of those 80 changes.

The sub-periods are uneven. In 2016-2019 the mean US CET1 change is -0.10 percentage points. In 2020-2021 it is +0.23 percentage points: capital adds +0.80, assets subtract 1.53, and density adds +0.95. The 2020 US mean CET1 increase is 0.78 percentage points, with a large balance-sheet expansion and a sharp drop in RWA density. In 2022-2025 the mean US CET1 change is -0.01 percentage points.

JPMorgan Chase is the clearest US rebuild. Its CET1 ratio rises by 2.59 percentage points from 2015 to 2025. The cumulative capital contribution is +6.87 percentage points, asset growth contributes -8.41 percentage points, and lower RWA density contributes +4.13 percentage points. Citigroup and Wells Fargo are the two US banks whose cumulative capital contribution is negative. For Citigroup the ratio falls by 1.42 percentage points even though lower density contributes +5.47 percentage points.

EU banks with total assets show a different mix. Across 42 changes from 2019 to 2024, the mean CET1 increase is 0.16 percentage points. Capital adds +0.39, assets subtract 0.50, and density adds +0.26. Groupe Credit Agricole and Societe Generale account for much of the EU increase. Deutsche Bank is almost unchanged over that window.

![Cumulative CET1 ratio drivers](outputs/cet1_decomposition.png)

The bank-year file is `data/processed/cet1_decomposition.csv`. The bank and sub-period table is `outputs/cet1_decomposition_summary.csv`. The earlier numerator-versus-RWA chart is still in `outputs/cet1_capital_rwa_decomposition.png`.

## Leverage exposure instead of total assets

I kept the total-assets split and added a second US split that uses the Basel III supplementary leverage exposure. I took the figures from the same Form 10-K XBRL instances. Seven banks tag the SLR denominator directly. The tag names differ: `TotalLeverageExposure`, `SupplementaryLeverageRatioLeverageExposure`, `LeverageExposureforSLRPurposes`, `SupplementaryLeverageExposure` and `SupplementalLeverageExposure`. I keep the holding-company fact. Where a later filing restates an earlier year, I keep the later figure.

Citigroup tags the exposure from 2015. JPMorgan Chase and Goldman Sachs tag it from 2017. Bank of America, Morgan Stanley, Wells Fargo and BNY Mellon tag it from 2018. State Street prints an SLR table in the 10-K, but the XBRL instance does not tag the ratio or the exposure, so State Street stays out of this split. The extract has 61 tagged bank-years. After I keep consecutive years, 54 annual changes remain.

JPMorgan Chase reports total leverage exposure of USD 5,302,001 million and an SLR of 5.8% at year-end 2025. The tagged XBRL figures match that table. Tier 1 capital of USD 307,630 million divided by the tagged exposure is 5.80%. Across the 61 tagged bank-years, the largest gap between Tier 1 capital / exposure and the tagged SLR is 4.9 basis points.

The identity is the same as the total-assets split, with leverage exposure in place of total assets. RWA density is now RWA divided by leverage exposure. The largest absolute residual in the finished file is 4.9e-15.

Across the 54 changes, the average log change in the CET1 ratio is 0.0020. The average capital contribution is +0.0257, the average exposure contribution is -0.0450, and the average density contribution is +0.0213. In percentage points, the average annual CET1 change is +0.02. Capital adds +0.36 percentage points, growth in leverage exposure subtracts 0.61 percentage points, and the fall in RWA density adds +0.28 percentage points. In 35 of the 54 changes, RWA density fell and supported the ratio. Growth in leverage exposure is the largest absolute driver in 23 of those 54 changes.

I compared the two US splits on the same 54 bank-years. The capital term is the same, +0.36 percentage points. With total assets, the exposure term is -0.74 percentage points and the density term is +0.40 percentage points. With leverage exposure, the exposure drag is smaller and the density support is smaller. The CET1 ratio change is the same in both splits. The mix of the two denominator terms changes because leverage exposure grows more slowly than total assets in this window, and because leverage exposure is a quarterly average that includes off-balance-sheet items.

The tagged exposure exceeds year-end total assets in 52 of the 61 bank-years. BNY Mellon is the exception in every tagged year. It is a custody bank and can exclude qualifying central-bank deposits from the SLR denominator. Bank of America in 2020 is the other exception: tagged exposure is USD 2,786 billion and year-end assets are USD 2,820 billion. I leave those rows in the file.

JPMorgan Chase is again a clear rebuild on this shorter window. From 2017 to 2025 its CET1 ratio rises by 2.33 percentage points. The cumulative capital contribution is +6.33 percentage points, growth in leverage exposure contributes -6.90 percentage points, and lower RWA density contributes +2.90 percentage points. On the same years, the total-assets split assigns -7.50 percentage points to asset growth and +3.50 percentage points to density.

![US CET1 drivers with total assets and leverage exposure](outputs/cet1_leverage_vs_assets.png)

The leverage extract is `data/processed/us_leverage_exposure.csv`. Each row keeps the source URL and the extraction date (30 December 2026). The bank-year split is `data/processed/cet1_leverage_decomposition.csv`. The summary table is `outputs/cet1_leverage_decomposition_summary.csv`. The comparison table is `outputs/cet1_leverage_vs_assets_summary.csv`.

## Advanced vs Standardized RWA and the output floor

I compare the two CET1 RWA totals that US Advanced-approaches banks already disclose. I take holding-company Standardized and Advanced RWA from the same Form 10-K XBRL instances. I keep a bank-year only when both approaches are tagged. Where a later filing restates an earlier year, I keep the later figure.

The Collins Amendment makes the higher of the two RWA totals binding. That is in effect a 100% floor. Basel III's final reform instead floors internal-model RWA at 72.5% of Standardized RWA. For each tagged bank-year I compute Advanced RWA, Standardized RWA, the ratio Advanced/Standardized, which approach binds, the CET1 ratio under each approach, and the hypothetical RWA under a 72.5% floor, `max(Advanced, 0.725 x Standardized)`. I also flag whether that 72.5% floor would sit above Advanced RWA. I read the Advanced/Standardized ratio as a public indicator of how much internal models lower measured risk. It is a measurement-layer comparison of RWA.

Seven of the eight US G-SIBs tag both approaches in at least one year. The extract has 74 bank-years. JPMorgan Chase, Bank of America, Goldman Sachs, Wells Fargo, BNY Mellon and State Street cover 2015-2025. Citigroup tags both approaches from 2018. Morgan Stanley tags one holding-company RWA total in most of these instances, and it does not tag both approaches for the same year, so Morgan Stanley stays out of this check. I do not fill that gap from the printed 10-K table.

JPMorgan Chase reports Standardized RWA of USD 1,981,692 million and Advanced RWA of USD 2,045,249 million at year-end 2025. CET1 capital is USD 288,469 million under both approaches. The Standardized CET1 ratio is 14.56% against the tagged 14.6%. The Advanced CET1 ratio is 14.10% against the tagged 14.1%. Advanced RWA is higher, so the Advanced approach binds for JPMorgan Chase in 2025. Across the 55 bank-years with a tagged CET1 ratio, the largest gap between CET1 capital / RWA and the tagged ratio is 4.9 basis points.

The Advanced/Standardized ratio ranges from 0.859 to 1.155. The low is Wells Fargo in 2025. The high is BNY Mellon in 2016. The median is 0.976. Standardized RWA is higher in 48 of the 74 bank-years. Advanced RWA is higher in 26. Wells Fargo stays below 1.0 in every tagged year. The 72.5% floor would not bind against Advanced RWA in any of the 74 bank-years. The lowest ratio, 0.859, is still above 0.725. In this sample the Collins rule is the tighter public constraint. A 72.5% floor applied to these totals would not raise Advanced RWA.

![Advanced RWA relative to Standardized RWA](outputs/advanced_vs_standardized_rwa.png)

The bank-year file is `data/processed/us_advanced_standardized_rwa.csv`. Each row keeps the source URL and the extraction date (31 December 2026). The same table is in `outputs/advanced_vs_standardized_rwa.csv`.

## EU and UK RWA by risk type

I added a composition check for the EU and UK G-SIBs, using the same EBA `tr_oth.csv` files as the CET1 panel. For each bank and year-end I split total risk exposure amount into credit risk, CVA, market risk, operational risk and other. In the 2016-2018 exercises, EBA reports one credit-exposure line. That line already includes counterparty credit risk, settlement and banking-book securitisation. From the 2019 exercise the files use the RWA OV1 template, so I add credit risk excluding CCR and securitisations, CCR, settlement risk and banking-book securitisation, and I keep CVA as its own bucket. I checked the item codes against the downloaded files and the EBA SDD dictionaries.

The five shares add to 1. The largest absolute gap in the finished file is 8.9e-10. The file has 84 bank-years and 10 banks. Standard Chartered is missing from the 2016 exercise file, so its series starts in 2016. UK banks leave the sample after year-end 2019.

At year-end 2024 the seven EU banks have a mean credit-risk share of 84.0%. The mean CVA share is 0.5%, the mean market-risk share is 3.4%, the mean operational-risk share is 11.4% and the mean other share is 0.6%. BNP Paribas reports total RWA of EUR 762,247 million. Credit risk is 86.9% of that total. Deutsche Bank has the lowest EU credit share in 2024, 77.5%, and the highest operational-risk share, 16.2%.

From year-end 2018 the OV1 template also splits credit risk excluding CCR and securitisations into the standardised approach, foundation IRB, advanced IRB and equity IRB. I treat F-IRB, A-IRB and equity IRB as IRB. The IRB share is IRB RWA divided by that credit-risk line. The 2016-2018 files do not report this split, so those cells stay empty. I do not fill them. SA plus IRB does not always equal the credit-risk line. I leave the residual unallocated. In 2024 the residual is largest for ING, at 11.2% of credit risk excluding CCR and securitisations.

In 2024 the mean EU IRB share is 66.5%. The low is Banco Santander at 43.0%. The high is Deutsche Bank at 87.7%. BNP Paribas is at 58.5%. A high IRB share is where an output floor would bite, because the floor is defined against standardised amounts. This is a public composition check. It is not a bank-level floor calculation. The UK banks in 2019 have a mean IRB share of 69.0%.

I also attribute the year-on-year change in total RWA to each risk type. The contribution is the change in the component divided by prior total RWA. The five contributions add back to the percentage change in total RWA. Across 74 consecutive changes, the largest absolute residual is 8.9e-10. The mean change in total RWA is +0.11%. The mean credit contribution is +0.52% of prior total RWA. The mean market-risk contribution is -0.15% and the mean operational-risk contribution is -0.18%. Credit risk is the largest absolute driver in 59 of the 74 changes.

![EU and UK G-SIB RWA by risk type](outputs/eba_rwa_composition.png)

The bank-year file is `data/processed/eba_rwa_composition.csv`. Each row keeps the source URL and the extraction date (1 January 2027). The same table is in `outputs/eba_rwa_composition.csv`.

![CET1 trajectories](outputs/cet1_trajectory.png)

![Numerator and denominator decomposition](outputs/cet1_capital_rwa_decomposition.png)

![CET1 and ROE](outputs/cet1_vs_roe.png)

The bank-level table is in `outputs/bank_window_summary.csv`. The regression table is in `outputs/profitability_regressions.csv`. The lagged robustness table is in `outputs/profitability_lagged_robustness.csv`.

## How to run

```bash
python3 -m pip install -r requirements.txt
python3 scripts/run_analysis.py
python3 scripts/run_analysis.py --from-processed
python3 -m pytest tests -q
```

The first run downloads the SEC instances and EBA files into `data/raw/`. Later runs reuse those files. The script writes the processed panel, the US payout extract, the US leverage-exposure extract, the US Advanced and Standardized RWA extract, the EU and UK RWA composition file, the two-way decomposition, the three-way decomposition, the leverage-exposure decomposition, the tables and the charts. `--from-processed` rebuilds the three-way file, the leverage-exposure file, the output-floor table, the RWA composition table, the summary tables and the charts from the processed CSVs without calling SEC or EBA.

## Limitations

The sample is not the full FSB list. US Standardized ratios, US Advanced ratios and EU fully loaded CRR ratios are close cousins, not the same measure. US 10-K tagging is not uniform across banks or years, so the extractor has to choose among holding-company, subsidiary, Standardized, Advanced and transitional facts. EBA coverage stops at year-end 2024 for EU banks and at year-end 2019 for UK banks. ROE uses accounting equity, not CET1 capital. I treat the regressions as a first look, not as a paper result.

The payout check covers the eight US G-SIBs only. The EBA files used here have no comparable public buyback series for the EU and UK banks. Cash-flow dividends and buybacks are amounts paid during the year, while the CET1 ratio is a year-end stock, so the timing of a capital action and the reported ratio can differ. Buybacks in this period were also constrained by CCAR and, later, by the stress capital buffer, including the 2020 repurchase suspension. Those rules limit how freely a bank can choose its payout. The sample is small.

The three-way split uses total assets as a public balance-sheet proxy for Basel III leverage exposure. I keep that split. The additional US split uses the tagged supplementary leverage exposure. That exposure is a quarterly average, and it includes off-balance-sheet items. It is still a different object from year-end total assets. State Street does not tag the SLR denominator in the 10-K XBRL, so the leverage split covers seven US banks. Tagging starts in 2015 for Citigroup, in 2017 for JPMorgan Chase and Goldman Sachs, and in 2018 for the other four banks. US RWA is the Standardized or Advanced figure that matches the CET1 ratio in that filing. EU and UK RWA is the fully loaded total risk exposure amount. Those RWA bases are close, and they are not identical. EBA total assets start in 2018, so the EU three-way window is shorter than the US window, and the UK window is a single year. The EBA files used here do not report the Basel III leverage-exposure amount.

The Advanced versus Standardized check covers years where both holding-company RWA totals are tagged. Morgan Stanley does not tag both approaches for the same year in these XBRL instances. Citigroup starts in 2018. The US Advanced approach is not the same rule set as EU IRB. The US Basel III endgame is not final. I apply the 72.5% floor to total RWA. The Basel floor is defined on exposure-level amounts, so this is a hypothetical on the published totals.

The RWA composition check uses the EBA Transparency Exercise window: EU banks through year-end 2024, and UK banks only through year-end 2019. The 2016-2018 exercises use an older risk-exposure template, and the later exercises use RWA OV1, so the credit-risk definition is not identical across the break. The capital template also reports transitional adjustments included in total risk exposure amount. I use the published RWA template total and I do not rebuild a separate fully loaded composition. The SA and IRB lines start in the 2019 exercise and cover credit risk excluding CCR and securitisations. They do not cover the whole credit bucket.
