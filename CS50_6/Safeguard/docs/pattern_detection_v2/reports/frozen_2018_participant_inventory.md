# Frozen-2018 Weekly Backtest Participant Inventory

## Scope

- Point-in-time snapshot date: `2018-08-17`.
- Nasdaq-100 securities: `103`.
- S&P 100/OEX securities: `102`.
- Deduplicated source securities: `177`.
- Price-qualified participants: `158`.
- Explicit data exclusions: `19`.
- Reusable candidate tickers: `74`.
- Incremental detector tickers: `84`.

This is a frozen starting cohort, not a weekly reconstituted index universe. Every exclusion is retained below so Yahoo/data-availability failures cannot disappear silently.

## Participating securities

| Analysis ticker | 2018 ticker | Company at snapshot | NDX | OEX | Mapping | Price source | Price start | Price end | Candidate work |
|---|---|---|---:|---:|---|---|---|---|---|
| AAL | AAL | American Airlines Group | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| AAPL | AAPL | Apple Inc. | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| ABBV | ABBV | AbbVie Inc. | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| ABT | ABT | Abbott Laboratories | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| ACN | ACN | Accenture plc | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| ADBE | ADBE | Adobe Systems Incorporated | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| ADI | ADI | Analog Devices | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| ADP | ADP | Automatic Data Processing, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| ADSK | ADSK | Autodesk, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| AIG | AIG | American International Group Inc. | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| ALGN | ALGN | Align Technology, Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| ALL | ALL | Allstate Corp. | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| AMAT | AMAT | Applied Materials, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| AMGN | AMGN | Amgen Inc. | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| AMZN | AMZN | Amazon.com, Inc. | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| ASML | ASML | ASML Holding | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| AVGO | AVGO | Broadcom Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| AXP | AXP | American Express | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| BA | BA | Boeing Co. | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| BAC | BAC | Bank of America Corp | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| BIDU | BIDU | Baidu.com, Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| BIIB | BIIB | Biogen, Inc | 1 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| BKNG | BKNG | Booking Holdings | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| BLK | BLK | BlackRock Inc | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| BMRN | BMRN | BioMarin Pharmaceutical, Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| BMY | BMY | Bristol-Myers Squibb | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| BRK.B | BRK.B | Berkshire Hathaway | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| C | C | Citigroup Inc | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| CAT | CAT | Caterpillar Inc. | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| CDNS | CDNS | Cadence Design Systems, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| CHKP | CHKP | Check Point Software Technologies Ltd. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| CHTR | CHTR | Charter Communications, Inc. | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| CL | CL | Colgate-Palmolive | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| CMCSA | CMCSA | Comcast Corporation | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| COF | COF | Capital One Financial Corp. | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| COP | COP | ConocoPhillips | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| COST | COST | Costco Wholesale Corporation | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| CSCO | CSCO | Cisco Systems, Inc. | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| CSX | CSX | CSX Corporation | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| CTAS | CTAS | Cintas Corporation | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| CTSH | CTSH | Cognizant Technology Solutions Corporation | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| CVS | CVS | CVS Health | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| CVX | CVX | Chevron Corporation | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| DHR | DHR | Danaher Corporation | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| DIS | DIS | The Walt Disney Company | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| DLTR | DLTR | Dollar Tree, Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| DUK | DUK | Duke Energy | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| EA | EA | Electronic Arts | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| EBAY | EBAY | eBay Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| EMR | EMR | Emerson Electric Co. | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| EXC | EXC | Exelon | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| EXPE | EXPE | Expedia, Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| F | F | Ford Motor Company | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| FAST | FAST | Fastenal Company | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| FDX | FDX | FedEx | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| FI | FISV | Fiserv, Inc. | 1 | 0 | ticker_rename | yahoo_chart_alias | 2016-08-01 | 2026-08-07 | incremental_detector |
| GD | GD | General Dynamics | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| GE | GE | General Electric | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| GEN | SYMC | Symantec Corporation | 1 | 0 | ticker_rename | yahoo_chart_alias | 2016-08-01 | 2026-08-07 | incremental_detector |
| GILD | GILD | Gilead Sciences, Inc. | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| GM | GM | General Motors | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| GOOG | GOOG | Alphabet Inc. Class C | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| GOOGL | GOOGL | Alphabet Inc. Class A | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| GS | GS | Goldman Sachs | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| HAL | HAL | Halliburton | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| HAS | HAS | Hasbro, Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| HD | HD | Home Depot | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| HON | HON | Honeywell | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| HSIC | HSIC | Henry Schein, Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| IBM | IBM | International Business Machines | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| IDXX | IDXX | IDEXX Laboratories, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| ILMN | ILMN | Illumina, Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| INCY | INCY | Incyte Corporation | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| INTC | INTC | Intel Corporation | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| INTU | INTU | Intuit, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| ISRG | ISRG | Intuitive Surgical Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| JBHT | JBHT | J.B. Hunt Transport Services, Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| JD | JD | JD.com | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| JNJ | JNJ | Johnson & Johnson | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| JPM | JPM | JPMorgan Chase & Co. | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| KHC | KHC | The Kraft Heinz Company | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| KLAC | KLAC | KLA-Tencor Corporation | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| KMI | KMI | Kinder Morgan | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| KO | KO | The Coca-Cola Company | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| LBTYA | LBTYA | Liberty Global plc Ordinary A | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| LBTYK | LBTYK | Liberty Global plc Ordinary C | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| LLY | LLY | Eli Lilly and Company | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| LMT | LMT | Lockheed Martin | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| LOW | LOW | Lowe's | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| LRCX | LRCX | Lam Research, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| MA | MA | MasterCard Inc | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| MAR | MAR | Marriott International, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| MCD | MCD | McDonald's Corp | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| MCHP | MCHP | Microchip Technology | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| MDLZ | MDLZ | Mondelēz International | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| MDT | MDT | Medtronic plc | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| MELI | MELI | MercadoLibre | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| MET | MET | MetLife Inc. | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| META | FB | Facebook, Inc. | 1 | 1 | ticker_rename | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| MMM | MMM | 3M Company | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| MNST | MNST | Monster Beverage | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| MO | MO | Altria Group | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| MRK | MRK | Merck & Co. | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| MS | MS | Morgan Stanley | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| MSFT | MSFT | Microsoft Corporation | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| MU | MU | Micron Technology, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| NEE | NEE | NextEra Energy | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| NFLX | NFLX | Netflix | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| NKE | NKE | Nike, Inc. | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| NTES | NTES | NetEase, Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| NVDA | NVDA | NVIDIA Corporation | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| ORCL | ORCL | Oracle Corporation | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| ORLY | ORLY | O'Reilly Automotive, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| OXY | OXY | Occidental Petroleum Corp. | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| PAYX | PAYX | Paychex, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| PCAR | PCAR | PACCAR Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| PEP | PEP | PepsiCo, Inc. | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| PFE | PFE | Pfizer Inc | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| PG | PG | Procter & Gamble Co | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| PM | PM | Philip Morris International | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| PYPL | PYPL | PayPal Holdings, Inc. | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| QCOM | QCOM | QUALCOMM Incorporated | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| REGN | REGN | Regeneron Pharmaceuticals | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| ROST | ROST | Ross Stores Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| RTX | UTX | United Technologies | 0 | 1 | merger_successor | yahoo_chart_alias | 2016-08-01 | 2026-08-07 | incremental_detector |
| SBUX | SBUX | Starbucks Corporation | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| SIRI | SIRI | Sirius XM Radio, Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| SLB | SLB | Schlumberger | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| SNPS | SNPS | Synopsys, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| SO | SO | Southern Company | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| SPG | SPG | Simon Property Group, Inc. | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| STX | STX | Seagate Technology Holdings | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| SWKS | SWKS | Skyworks Solutions, Inc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| T | T | AT&T Inc | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| TCOM | CTRP | CTrip International | 1 | 0 | ticker_rename | yahoo_chart_alias | 2016-08-01 | 2026-08-07 | incremental_detector |
| TGT | TGT | Target Corporation | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| TMUS | TMUS | T-Mobile US | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| TSLA | TSLA | Tesla, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| TTWO | TTWO | Take-Two Interactive, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| TXN | TXN | Texas Instruments, Inc. | 1 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| ULTA | ULTA | Ulta Beauty | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| UNH | UNH | UnitedHealth Group | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| UNP | UNP | Union Pacific Corporation | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| UPS | UPS | United Parcel Service | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| USB | USB | U.S. Bancorp | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| V | V | Visa Inc. | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| VOD | VOD | Vodafone Group, plc. | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| VRSK | VRSK | Verisk Analytics | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| VRTX | VRTX | Vertex Pharmaceuticals | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| VTRS | MYL | Mylan N.V. | 1 | 0 | merger_successor | yahoo_chart_alias | 2016-08-01 | 2026-08-07 | incremental_detector |
| VZ | VZ | Verizon Communications | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| WDAY | WDAY | Workday, Inc. | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| WDC | WDC | Western Digital | 1 | 0 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| WFC | WFC | Wells Fargo | 0 | 1 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| WMT | WMT | Walmart | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| WYNN | WYNN | Wynn Resorts | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |
| XOM | XOM | Exxon Mobil Corp. | 0 | 1 | same_ticker | reused_yfinance_cache | 2016-08-08 | 2026-08-07 | reused_base_store |
| XRAY | XRAY | Dentsply Sirona | 1 | 0 | same_ticker | yahoo_chart | 2016-08-01 | 2026-08-07 | incremental_detector |

## Excluded source securities

| 2018 ticker | Company at snapshot | NDX | OEX | Status | Reason/error |
|---|---|---:|---:|---|---|
| AGN | Allergan plc | 0 | 1 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | acquired_by_abbvie_original_series_unavailable |
| ALXN | Alexion Pharmaceuticals | 1 | 0 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | acquired_by_astrazeneca_original_series_unavailable |
| ATVI | Activision Blizzard | 1 | 0 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | acquired_by_microsoft_original_series_unavailable |
| BK | The Bank of New York Mellon | 0 | 1 | FAIL_NO_HISTORY | BK:query1.finance.yahoo.com:http_404;BK:query2.finance.yahoo.com:http_404;BK:query1.finance.yahoo.com:http_404;BK:query2.finance.yahoo.com:http_404;BK:query1.finance.yahoo.com:http_404;BK:query2.finance.yahoo.com:http_404 |
| CA | CA Technologies | 1 | 0 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | acquired_by_broadcom_original_series_unavailable |
| CELG | Celgene Corporation | 1 | 1 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | acquired_by_bristol_myers_original_series_unavailable |
| CERN | Cerner Corporation | 1 | 0 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | acquired_by_oracle_original_series_unavailable |
| CTXS | Citrix Systems, Inc. | 1 | 0 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | taken_private_original_series_unavailable |
| DWDP | DowDuPont | 0 | 1 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | multi_company_separation_no_single_successor_series |
| ESRX | Express Scripts, Inc. | 1 | 0 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | acquired_by_cigna_original_series_unavailable |
| FOX | Twenty-First Century Fox Class B | 1 | 1 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | disney_transaction_and_fox_spinoff_no_continuous_series |
| FOXA | Twenty-First Century Fox Class A | 1 | 1 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | disney_transaction_and_fox_spinoff_no_continuous_series |
| HOLX | Hologic, Inc. | 1 | 0 | FAIL_NO_HISTORY | HOLX:query1.finance.yahoo.com:http_404;HOLX:query2.finance.yahoo.com:http_404;HOLX:query1.finance.yahoo.com:http_404;HOLX:query2.finance.yahoo.com:http_404;HOLX:query1.finance.yahoo.com:http_404;HOLX:query2.finance.yahoo.com:http_404 |
| MXIM | Maxim Integrated Products | 1 | 0 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | acquired_by_analog_devices_original_series_unavailable |
| QRTEA | Qurate Retail Group | 1 | 0 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | delisting_reorganization_original_series_unavailable |
| RTN | Raytheon Co. | 0 | 1 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | raytheon_utx_merger_duplicate_successor_leg |
| SHPG | Shire plc | 1 | 0 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | acquired_by_takeda_original_series_unavailable |
| WBA | Walgreens Boots Alliance | 1 | 1 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | taken_private_original_series_unavailable |
| XLNX | Xilinx, Inc. | 1 | 0 | EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE | acquired_by_amd_original_series_unavailable |

## Source anchors

- Nasdaq-100 immutable article revision: https://en.wikipedia.org/w/index.php?title=Nasdaq-100&oldid=852699124
- S&P 100 immutable article revision: https://en.wikipedia.org/w/index.php?title=S%26P_100&oldid=852593046
- Official June 2018 S&P 100 NVDA/TWX change: https://www.prnewswire.com/news-releases/nvidia-set-to-join-sp-100-fleetcor-technologies-to-join-sp-500-penn-virginia-to-join-sp-smallcap-600-300667280.html
- Nasdaq change-history cross-check: https://en.wikipedia.org/wiki/Nasdaq-100#Changes_in_2018

## Interpretation boundary

The participant pool materially reduces the original current-constituent survivorship problem, but it is not fully survivorship-bias-free because free providers do not preserve every delisted or reorganized security. Results must always be reported together with the explicit exclusion table above.
