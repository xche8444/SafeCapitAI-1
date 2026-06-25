"""Portfolio management layer.

Sits between the ensemble (which produces per-ticker scores) and the
backtest engine (which simulates the resulting trades). All decisions
here are deterministic rules — no LLM — so backtests are reproducible.
"""
