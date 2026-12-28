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

![CET1 trajectories](outputs/cet1_trajectory.png)

![Numerator and denominator decomposition](outputs/cet1_decomposition.png)

![CET1 and ROE](outputs/cet1_vs_roe.png)

The bank-level table is in `outputs/bank_window_summary.csv`. The regression table is in `outputs/profitability_regressions.csv`. The lagged robustness table is in `outputs/profitability_lagged_robustness.csv`.

## How to run

```bash
python3 -m pip install -r requirements.txt
python3 scripts/run_analysis.py
python3 scripts/run_analysis.py --from-processed
python3 -m pytest tests -q
```

The first run downloads the SEC instances and EBA files into `data/raw/`. Later runs reuse those files. The script writes the processed panel, the US payout extract, the decomposition, the tables and the four charts.

## Limitations

The sample is not the full FSB list. US Standardized ratios, US Advanced ratios and EU fully loaded CRR ratios are close cousins, not the same measure. US 10-K tagging is not uniform across banks or years, so the extractor has to choose among holding-company, subsidiary, Standardized, Advanced and transitional facts. EBA coverage stops at year-end 2024 for EU banks and at year-end 2019 for UK banks. ROE uses accounting equity, not CET1 capital. I treat the regressions as a first look, not as a paper result.

The payout check covers the eight US G-SIBs only. The EBA files used here have no comparable public buyback series for the EU and UK banks. Cash-flow dividends and buybacks are amounts paid during the year, while the CET1 ratio is a year-end stock, so the timing of a capital action and the reported ratio can differ. Buybacks in this period were also constrained by CCAR and, later, by the stress capital buffer, including the 2020 repurchase suspension. Those rules limit how freely a bank can choose its payout. The sample is small.
