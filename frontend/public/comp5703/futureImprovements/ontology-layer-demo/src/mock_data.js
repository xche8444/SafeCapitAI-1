const DEMO_DATA = {
  "meta": {
    "title": "Financial Ontology Layer Demo",
    "as_of": "2026-05-07",
    "note": "All figures are mock data for demo purposes only."
  },
  "objects": [
    {
      "id": "comp_apple",
      "type": "Company",
      "name": "Apple Inc.",
      "country": "United States",
      "sector": "Technology",
      "aliases": [
        "apple",
        "apple inc",
        "apple company"
      ],
      "identifiers": {
        "lei": "MOCK-LEI-APPLE",
        "isin": "MOCK-ISIN-APPLE"
      }
    },
    {
      "id": "eq_aapl",
      "type": "Equity",
      "name": "Apple Inc. common stock",
      "ticker": "AAPL",
      "exchange": "NASDAQ",
      "currency": "USD",
      "aliases": [
        "aapl",
        "apple stock",
        "aapl stock"
      ],
      "links": {
        "issued_by": "comp_apple"
      }
    },
    {
      "id": "comp_toyota",
      "type": "Company",
      "name": "Toyota Motor Corporation",
      "country": "Japan",
      "sector": "Autos",
      "aliases": [
        "toyota",
        "toyota motor",
        "toyota motor corporation"
      ],
      "identifiers": {
        "lei": "MOCK-LEI-TOYOTA",
        "isin": "MOCK-ISIN-TOYOTA"
      }
    },
    {
      "id": "eq_toyota_t",
      "type": "Equity",
      "name": "Toyota Motor local listing",
      "ticker": "7203.T",
      "exchange": "Tokyo Stock Exchange",
      "currency": "JPY",
      "aliases": [
        "7203.t",
        "toyota stock",
        "toyota shares"
      ],
      "links": {
        "issued_by": "comp_toyota"
      }
    },
    {
      "id": "eq_tm_adr",
      "type": "Equity",
      "name": "Toyota Motor ADR",
      "ticker": "TM",
      "exchange": "NYSE",
      "currency": "USD",
      "aliases": [
        "tm",
        "toyota adr",
        "toyota nyse"
      ],
      "links": {
        "issued_by": "comp_toyota",
        "depositary_receipt_of": "eq_toyota_t"
      }
    },
    {
      "id": "comp_tesla",
      "type": "Company",
      "name": "Tesla, Inc.",
      "country": "United States",
      "sector": "Autos",
      "aliases": [
        "tesla",
        "tesla inc",
        "tesla company"
      ],
      "identifiers": {
        "lei": "MOCK-LEI-TESLA",
        "isin": "MOCK-ISIN-TESLA"
      }
    },
    {
      "id": "eq_tsla",
      "type": "Equity",
      "name": "Tesla common stock",
      "ticker": "TSLA",
      "exchange": "NASDAQ",
      "currency": "USD",
      "aliases": [
        "tsla",
        "tesla stock",
        "tsla stock"
      ],
      "links": {
        "issued_by": "comp_tesla"
      }
    },
    {
      "id": "crypto_btc",
      "type": "CryptoAsset",
      "name": "Bitcoin",
      "symbol": "BTC",
      "aliases": [
        "btc",
        "bitcoin"
      ]
    },
    {
      "id": "cur_usd",
      "type": "Currency",
      "name": "US dollar",
      "code": "USD",
      "aliases": [
        "usd",
        "dollar",
        "us dollar"
      ]
    },
    {
      "id": "cur_eur",
      "type": "Currency",
      "name": "Euro",
      "code": "EUR",
      "aliases": [
        "eur",
        "euro"
      ]
    },
    {
      "id": "pair_btcusd",
      "type": "CryptoTradingPair",
      "name": "BTC/USD spot pair",
      "symbol": "BTC/USD",
      "aliases": [
        "btc/usd",
        "btcusd"
      ],
      "links": {
        "base": "crypto_btc",
        "quote": "cur_usd",
        "venue": "venue_mockex"
      }
    },
    {
      "id": "fx_eurusd",
      "type": "FXPair",
      "name": "EUR/USD",
      "symbol": "EUR/USD",
      "aliases": [
        "eur/usd",
        "eurusd",
        "euro dollar"
      ],
      "links": {
        "base": "cur_eur",
        "quote": "cur_usd",
        "central_banks": [
          "cb_ecb",
          "cb_fed"
        ]
      }
    },
    {
      "id": "commodity_gold",
      "type": "Commodity",
      "name": "Gold",
      "aliases": [
        "gold",
        "xau"
      ]
    },
    {
      "id": "future_gold_front",
      "type": "FuturesContract",
      "name": "Gold futures front month",
      "symbol": "GC front",
      "exchange": "COMEX",
      "currency": "USD",
      "aliases": [
        "gold futures",
        "comex gold",
        "gc front",
        "front month gold"
      ],
      "links": {
        "underlying": "commodity_gold"
      }
    },
    {
      "id": "cb_ecb",
      "type": "CentralBank",
      "name": "European Central Bank",
      "aliases": [
        "ecb"
      ]
    },
    {
      "id": "cb_fed",
      "type": "CentralBank",
      "name": "Federal Reserve",
      "aliases": [
        "fed",
        "federal reserve"
      ]
    },
    {
      "id": "venue_mockex",
      "type": "ExchangeVenue",
      "name": "MockEx crypto venue",
      "aliases": [
        "mockex"
      ]
    }
  ],
  "valid_attributes_by_type": {
    "Company": [
      "balance_sheet_strength",
      "balance_sheet_risk",
      "cash",
      "debt",
      "current_ratio",
      "leverage",
      "equity_value",
      "statement_freshness",
      "model_signal",
      "news_sentiment"
    ],
    "Equity": [
      "price",
      "volatility",
      "liquidity_risk",
      "news_sentiment",
      "model_signal",
      "balance_sheet_strength",
      "balance_sheet_risk",
      "cash",
      "debt",
      "current_ratio",
      "leverage"
    ],
    "CryptoAsset": [
      "volatility",
      "funding_stress",
      "whale_flow",
      "news_sentiment",
      "model_signal",
      "liquidity_risk"
    ],
    "CryptoTradingPair": [
      "price",
      "volatility",
      "spread",
      "liquidity_risk",
      "funding_stress",
      "model_signal"
    ],
    "FXPair": [
      "volatility",
      "central_bank_event_risk",
      "carry",
      "liquidity_risk",
      "model_signal",
      "rate_differential"
    ],
    "FuturesContract": [
      "volatility",
      "roll_yield",
      "delivery_risk",
      "liquidity_risk",
      "model_signal",
      "margin_risk"
    ],
    "Currency": [
      "central_bank_event_risk",
      "rate_differential"
    ],
    "Commodity": [
      "inventory_risk",
      "supply_risk"
    ]
  },
  "financial_statements": [
    {
      "id": "bs_apple_2025q4",
      "company_id": "comp_apple",
      "statement_type": "BalanceSheet",
      "period": "FY2025 Q4",
      "filing_date": "2026-01-28",
      "currency": "USD",
      "unit": "USD billions",
      "accounting_standard": "US GAAP",
      "source": "Mock annual filing",
      "quality": {
        "completeness": 0.96,
        "mapping_confidence": 0.94,
        "freshness_days": 99,
        "restatement_risk": "low"
      },
      "line_items": {
        "cash_and_short_term_investments": 162.0,
        "current_assets": 198.4,
        "current_liabilities": 145.3,
        "total_debt": 111.1,
        "total_liabilities": 308.0,
        "shareholders_equity": 78.4,
        "inventory": 6.9
      }
    },
    {
      "id": "bs_toyota_2025h2",
      "company_id": "comp_toyota",
      "statement_type": "BalanceSheet",
      "period": "FY2025 H2",
      "filing_date": "2026-02-14",
      "currency": "JPY",
      "unit": "JPY trillions",
      "accounting_standard": "IFRS",
      "source": "Mock integrated report",
      "quality": {
        "completeness": 0.91,
        "mapping_confidence": 0.88,
        "freshness_days": 84,
        "restatement_risk": "medium"
      },
      "line_items": {
        "cash_and_short_term_investments": 8.6,
        "current_assets": 34.2,
        "current_liabilities": 28.4,
        "total_debt": 26.7,
        "total_liabilities": 44.1,
        "shareholders_equity": 30.6,
        "inventory": 5.4
      }
    },
    {
      "id": "bs_tesla_2025q4",
      "company_id": "comp_tesla",
      "statement_type": "BalanceSheet",
      "period": "FY2025 Q4",
      "filing_date": "2026-01-31",
      "currency": "USD",
      "unit": "USD billions",
      "accounting_standard": "US GAAP",
      "source": "Mock annual filing",
      "quality": {
        "completeness": 0.93,
        "mapping_confidence": 0.92,
        "freshness_days": 96,
        "restatement_risk": "low"
      },
      "line_items": {
        "cash_and_short_term_investments": 32.5,
        "current_assets": 59.7,
        "current_liabilities": 36.6,
        "total_debt": 9.8,
        "total_liabilities": 44.9,
        "shareholders_equity": 69.2,
        "inventory": 15.6
      }
    }
  ],
  "observations": [
    {
      "id": "obs_btc_mkt_001",
      "type": "MarketObservation",
      "target_id": "pair_btcusd",
      "timestamp": "2026-05-07T16:00:00Z",
      "source": "Mock market feed",
      "fields": {
        "price": 68750,
        "volatility_24h_pct": 4.8,
        "spread_bps": 8,
        "liquidity_score": 0.67,
        "open_interest_change_pct": 11.5
      }
    },
    {
      "id": "obs_btc_funding_001",
      "type": "DerivativesObservation",
      "target_id": "crypto_btc",
      "timestamp": "2026-05-07T16:00:00Z",
      "source": "Mock derivatives feed",
      "fields": {
        "funding_rate_pct": 0.06,
        "funding_stress_score": 0.78,
        "liquidations_24h_usd_m": 245
      }
    },
    {
      "id": "obs_btc_chain_001",
      "type": "OnChainFlowObservation",
      "target_id": "crypto_btc",
      "timestamp": "2026-05-07T15:30:00Z",
      "source": "Mock on-chain feed",
      "fields": {
        "exchange_inflow_btc": 18000,
        "large_wallet_netflow_btc": -4200,
        "whale_flow_score": 0.72
      }
    },
    {
      "id": "obs_btc_news_001",
      "type": "SentimentObservation",
      "target_id": "crypto_btc",
      "timestamp": "2026-05-07T15:45:00Z",
      "source": "Mock news/social feed",
      "fields": {
        "news_sentiment": -0.42,
        "social_volume_zscore": 2.1,
        "top_event": "ETF outflow rumour"
      }
    },
    {
      "id": "obs_aapl_mkt_001",
      "type": "MarketObservation",
      "target_id": "eq_aapl",
      "timestamp": "2026-05-07T16:00:00Z",
      "source": "Mock equities feed",
      "fields": {
        "price": 212.4,
        "volatility_24h_pct": 1.1,
        "spread_bps": 3,
        "liquidity_score": 0.91
      }
    },
    {
      "id": "obs_aapl_news_001",
      "type": "SentimentObservation",
      "target_id": "eq_aapl",
      "timestamp": "2026-05-07T15:50:00Z",
      "source": "Mock news feed",
      "fields": {
        "news_sentiment": 0.23,
        "top_event": "Buyback commentary"
      }
    },
    {
      "id": "obs_eurusd_mkt_001",
      "type": "MarketObservation",
      "target_id": "fx_eurusd",
      "timestamp": "2026-05-07T16:00:00Z",
      "source": "Mock FX feed",
      "fields": {
        "price": 1.0835,
        "volatility_24h_pct": 0.7,
        "spread_bps": 1,
        "liquidity_score": 0.95,
        "rate_differential_pct": -1.15
      }
    },
    {
      "id": "obs_eurusd_macro_001",
      "type": "GovernmentEvent",
      "target_id": "fx_eurusd",
      "timestamp": "2026-05-07T11:00:00Z",
      "source": "Mock macro calendar",
      "fields": {
        "central_bank_event_risk": 0.62,
        "next_event": "US CPI release tomorrow",
        "carry_score": -0.18
      }
    },
    {
      "id": "obs_gold_mkt_001",
      "type": "MarketObservation",
      "target_id": "future_gold_front",
      "timestamp": "2026-05-07T16:00:00Z",
      "source": "Mock futures feed",
      "fields": {
        "price": 2418.5,
        "volatility_24h_pct": 1.4,
        "spread_bps": 5,
        "liquidity_score": 0.82,
        "roll_yield_pct": -0.2,
        "delivery_risk_score": 0.41
      }
    },
    {
      "id": "obs_tsla_mkt_001",
      "type": "MarketObservation",
      "target_id": "eq_tsla",
      "timestamp": "2026-05-07T16:00:00Z",
      "source": "Mock equities feed",
      "fields": {
        "price": 185.2,
        "volatility_24h_pct": 2.7,
        "spread_bps": 4,
        "liquidity_score": 0.88
      }
    },
    {
      "id": "obs_toyota_mkt_001",
      "type": "MarketObservation",
      "target_id": "eq_toyota_t",
      "timestamp": "2026-05-07T06:00:00Z",
      "source": "Mock equities feed",
      "fields": {
        "price": 3150,
        "volatility_24h_pct": 1.5,
        "spread_bps": 6,
        "liquidity_score": 0.79
      }
    }
  ],
  "feature_snapshots": [
    {
      "id": "fs_btc_001",
      "target_id": "crypto_btc",
      "as_of": "2026-05-07T16:00:00Z",
      "features": {
        "volatility_24h_pct": 4.8,
        "funding_stress_score": 0.78,
        "whale_flow_score": 0.72,
        "news_sentiment": -0.42,
        "liquidity_score": 0.67
      },
      "lineage": [
        "obs_btc_mkt_001",
        "obs_btc_funding_001",
        "obs_btc_chain_001",
        "obs_btc_news_001"
      ]
    },
    {
      "id": "fs_aapl_001",
      "target_id": "eq_aapl",
      "as_of": "2026-05-07T16:00:00Z",
      "features": {
        "volatility_24h_pct": 1.1,
        "balance_sheet_score": 76,
        "news_sentiment": 0.23,
        "liquidity_score": 0.91
      },
      "lineage": [
        "obs_aapl_mkt_001",
        "obs_aapl_news_001",
        "bs_apple_2025q4"
      ]
    },
    {
      "id": "fs_eurusd_001",
      "target_id": "fx_eurusd",
      "as_of": "2026-05-07T16:00:00Z",
      "features": {
        "volatility_24h_pct": 0.7,
        "central_bank_event_risk": 0.62,
        "rate_differential_pct": -1.15,
        "liquidity_score": 0.95
      },
      "lineage": [
        "obs_eurusd_mkt_001",
        "obs_eurusd_macro_001"
      ]
    },
    {
      "id": "fs_gold_001",
      "target_id": "future_gold_front",
      "as_of": "2026-05-07T16:00:00Z",
      "features": {
        "volatility_24h_pct": 1.4,
        "roll_yield_pct": -0.2,
        "delivery_risk_score": 0.41,
        "liquidity_score": 0.82
      },
      "lineage": [
        "obs_gold_mkt_001"
      ]
    },
    {
      "id": "fs_tsla_001",
      "target_id": "eq_tsla",
      "as_of": "2026-05-07T16:00:00Z",
      "features": {
        "volatility_24h_pct": 2.7,
        "balance_sheet_score": 68,
        "liquidity_score": 0.88
      },
      "lineage": [
        "obs_tsla_mkt_001",
        "bs_tesla_2025q4"
      ]
    },
    {
      "id": "fs_toyota_001",
      "target_id": "eq_toyota_t",
      "as_of": "2026-05-07T06:00:00Z",
      "features": {
        "volatility_24h_pct": 1.5,
        "balance_sheet_score": 62,
        "liquidity_score": 0.79
      },
      "lineage": [
        "obs_toyota_mkt_001",
        "bs_toyota_2025h2"
      ]
    }
  ],
  "model_runs": [
    {
      "id": "mr_btc_orderbook_001",
      "model": "OrderBookModel",
      "version": "0.4.2",
      "target_id": "crypto_btc",
      "target_attribute": "1d_return",
      "prediction": 0.012,
      "unit": "decimal_return",
      "confidence": 0.55,
      "explanation": "Bid depth recovered, but spread remains wider than normal.",
      "feature_snapshot_id": "fs_btc_001"
    },
    {
      "id": "mr_btc_funding_001",
      "model": "FundingStressModel",
      "version": "1.1.0",
      "target_id": "crypto_btc",
      "target_attribute": "risk_score",
      "prediction": 0.82,
      "unit": "0_to_1",
      "confidence": 0.76,
      "explanation": "Funding and open interest indicate crowded long exposure.",
      "feature_snapshot_id": "fs_btc_001"
    },
    {
      "id": "mr_btc_sentiment_001",
      "model": "SentimentEventModel",
      "version": "0.7.9",
      "target_id": "crypto_btc",
      "target_attribute": "event_risk",
      "prediction": 0.69,
      "unit": "0_to_1",
      "confidence": 0.64,
      "explanation": "Negative event cluster from social and news sources.",
      "feature_snapshot_id": "fs_btc_001"
    },
    {
      "id": "mr_aapl_fund_001",
      "model": "BalanceSheetStrengthModel",
      "version": "0.8.1",
      "target_id": "comp_apple",
      "target_attribute": "balance_sheet_strength",
      "prediction": 0.76,
      "unit": "0_to_1",
      "confidence": 0.82,
      "explanation": "High cash balance and strong liquidity offset elevated debt.",
      "feature_snapshot_id": "fs_aapl_001"
    },
    {
      "id": "mr_toyota_fund_001",
      "model": "BalanceSheetStrengthModel",
      "version": "0.8.1",
      "target_id": "comp_toyota",
      "target_attribute": "balance_sheet_strength",
      "prediction": 0.62,
      "unit": "0_to_1",
      "confidence": 0.69,
      "explanation": "Large balance sheet and adequate liquidity; debt load is meaningful.",
      "feature_snapshot_id": "fs_toyota_001"
    },
    {
      "id": "mr_tesla_fund_001",
      "model": "BalanceSheetStrengthModel",
      "version": "0.8.1",
      "target_id": "comp_tesla",
      "target_attribute": "balance_sheet_strength",
      "prediction": 0.68,
      "unit": "0_to_1",
      "confidence": 0.78,
      "explanation": "Low debt and adequate current ratio; inventory intensity is a watch item.",
      "feature_snapshot_id": "fs_tsla_001"
    },
    {
      "id": "mr_fx_macro_001",
      "model": "MacroEventRiskModel",
      "version": "0.3.6",
      "target_id": "fx_eurusd",
      "target_attribute": "risk_score",
      "prediction": 0.44,
      "unit": "0_to_1",
      "confidence": 0.71,
      "explanation": "Upcoming CPI creates event risk, but liquidity is strong.",
      "feature_snapshot_id": "fs_eurusd_001"
    },
    {
      "id": "mr_gold_curve_001",
      "model": "FuturesCurveRiskModel",
      "version": "0.6.3",
      "target_id": "future_gold_front",
      "target_attribute": "risk_score",
      "prediction": 0.55,
      "unit": "0_to_1",
      "confidence": 0.67,
      "explanation": "Mild negative roll yield and moderate delivery risk.",
      "feature_snapshot_id": "fs_gold_001"
    }
  ],
  "signals": [
    {
      "id": "sig_btc_001",
      "target_id": "crypto_btc",
      "risk_score": 82,
      "confidence": 74,
      "action": "Reduce leverage / watch funding",
      "drivers": [
        "High 24h volatility",
        "Crowded funding",
        "Large exchange inflows",
        "Negative news sentiment"
      ],
      "model_run_ids": [
        "mr_btc_orderbook_001",
        "mr_btc_funding_001",
        "mr_btc_sentiment_001"
      ]
    },
    {
      "id": "sig_aapl_001",
      "target_id": "eq_aapl",
      "risk_score": 38,
      "confidence": 80,
      "action": "Maintain / monitor earnings",
      "drivers": [
        "Low market volatility",
        "Strong cash position",
        "Positive news sentiment"
      ],
      "model_run_ids": [
        "mr_aapl_fund_001"
      ]
    },
    {
      "id": "sig_eurusd_001",
      "target_id": "fx_eurusd",
      "risk_score": 44,
      "confidence": 71,
      "action": "Watch macro event risk",
      "drivers": [
        "Upcoming CPI",
        "Negative carry score",
        "Deep liquidity"
      ],
      "model_run_ids": [
        "mr_fx_macro_001"
      ]
    },
    {
      "id": "sig_gold_001",
      "target_id": "future_gold_front",
      "risk_score": 55,
      "confidence": 67,
      "action": "Watch roll and delivery risk",
      "drivers": [
        "Negative roll yield",
        "Moderate delivery risk",
        "Moderate volatility"
      ],
      "model_run_ids": [
        "mr_gold_curve_001"
      ]
    },
    {
      "id": "sig_tsla_001",
      "target_id": "eq_tsla",
      "risk_score": 60,
      "confidence": 76,
      "action": "Monitor inventory and volatility",
      "drivers": [
        "Higher equity volatility",
        "Low debt",
        "Inventory intensity"
      ],
      "model_run_ids": [
        "mr_tesla_fund_001"
      ]
    },
    {
      "id": "sig_toyota_001",
      "target_id": "eq_toyota_t",
      "risk_score": 48,
      "confidence": 69,
      "action": "Monitor debt and currency exposure",
      "drivers": [
        "Adequate liquidity",
        "Meaningful debt load",
        "Mapping confidence medium"
      ],
      "model_run_ids": [
        "mr_toyota_fund_001"
      ]
    }
  ],
  "example_queries": [
    "Why is BTC risky today?",
    "Show the balance-sheet risk of EUR/USD",
    "Compare AAPL, BTC, EUR/USD, and gold futures",
    "Compare Toyota and Tesla balance sheets",
    "Is the Toyota ADR financially strong?"
  ]
};
