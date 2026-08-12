# Point-in-Time Nasdaq-100 + S&P 100 Universe Data Audit v1

## 1. Purpose

This document freezes the proposed weekly reliability-test universe and records the data-source audit performed on 2026-08-11.

The final participant list must not be generated until the source data can reproduce historical membership without survivorship bias.

## 2. Frozen operational definition

The phrase "S&P top 100" is operationally defined as the official **S&P 100 Index (OEX)** rather than a newly reconstructed top-100 market-cap ranking inside the S&P 500.

This definition is preferred because OEX is a documented, investable large-cap index. Re-ranking the S&P 500 by historical float-adjusted market capitalization would additionally require point-in-time shares outstanding, free-float adjustments, corporate-action history, and historical security identifiers.

For weekly decision date `t`:

```text
Universe(t) = Nasdaq-100 constituents at t
            union S&P 100 constituents at t
```

- Membership must be effective no later than the Friday signal close.
- Duplicate securities in both indices must appear once.
- A security that was later removed, renamed, merged, acquired, or delisted must remain in earlier historical universes.
- Securities added after a decision date must not enter that earlier universe.
- The intended audit range is 2018-08-17 through 2026-07-24, matching the current weekly reliability study.
- Universe selection must happen before pattern detection and feature generation.
- Friday-close membership and data may form the signal; execution remains next-session open.

## 3. Minimum acceptance requirements

| Requirement | Why it is required |
|---|---|
| Exact historical constituent effective dates | Prevents using today's constituents in past decisions |
| Added and removed constituents | Prevents survivorship bias |
| Delisted and inactive security coverage | Preserves genuine historical losers and failed firms |
| Stable security identifiers | Prevents ticker reuse and symbol-change errors |
| Split and dividend-adjusted price history | Supports consistent features and returns |
| Unadjusted open prices or equivalent execution data | Supports next-open execution without price-basis mismatch |
| Exchange and listing-status history | Supports the proposed tradability gate |
| Reproducible source/version metadata | Makes the experiment auditable |

## 4. Source audit result

| Source | Historical NDX membership | Historical OEX membership | Delisted/symbol history | Local result | Decision |
|---|---:|---:|---:|---|---|
| Norgate Data US Stocks Platinum/Diamond | Yes | Yes | Yes | Not installed or licensed locally | Technically passes, but the standard licence prohibits commercial/team use and redistribution; **not approved for this project** |
| Nasdaq Global Index Watch (GIW) | Yes, official daily files | Not an OEX source | Limited to index data | Historical request returned a GIW login page | Authoritative NDX source, but credentials are required |
| SEC EDGAR QQQ and OEF filings | Quarterly/periodic holdings anchors | Quarterly/periodic holdings anchors | Holdings documents, not a security master | Public records found from 2018 onward | Strong official validation source, but insufficient alone for exact weekly effective dates |
| iShares OEF holdings download | Current OEX-tracking holdings | Current only in tested endpoint | No | Historical `asOfDate` request returned the current file | Current-state cross-check only |
| Financial Modeling Prep | Endpoint is advertised | Endpoint coverage not proven | Plan-dependent | Project API key returned HTTP 401 | Unavailable until credentials/plan are renewed and re-audited |
| Polygon/Massive | Price and index reference data | No verified PIT membership endpoint | Security reference varies by plan | Existing key does not solve membership history | Price/reference supplement only |
| Yahoo Finance | No | No | Weak for delisted securities | Existing price source | Cannot define the PIT universe |
| Wikipedia constituent-change tables | Secondary reconstruction input | Incomplete/secondary | No security master | Publicly available | Cross-check only, not the sole production source |
| Community GitHub constituent datasets | Varies | Generally absent | Varies | Publicly available | Research cross-check only |

## 5. Verified authoritative evidence

### Norgate Data

Norgate documents historical index constituent time series, delisted securities, symbol history, and Python integration. Its data-content table explicitly includes Nasdaq-100 history and S&P 100 constituent history from September 1989.

However, the standard Norgate licence only permits personal investment/trading use, prohibits commercial use and redistribution, and requires Data and Derived Data to be deleted when the subscription lapses. Norgate's FAQ states that commercial or redistribution licences are not offered. Since this repository is part of an internship/client project and the resulting universe would be synchronized to another team database, the standard product must not be used unless Norgate supplies contrary written permission specific to this use case.

- Product capabilities: https://norgatedata.com/accessibility.php
- Index and market coverage: https://norgatedata.com/data-content-tables.php
- Python interface: https://pypi.org/project/norgatedata/
- Licence agreement: https://norgatedata.com/subscribe/eula.php
- Licensing FAQ: https://norgatedata.com/faq.php

### Nasdaq Global Index Watch

Nasdaq documents historical end-of-day index weighting files containing constituent symbols, names, index shares, market values, weights, prices, and related fields. Access to the tested historical file requires GIW authentication.

- GIW product page: https://www.nasdaq.com/solutions/global-indexes/data/giw
- GIW Web Service specification: https://www.nasdaq.com/docs/GIW_WebService_Spec.pdf

### SEC EDGAR

Official filings provide historical portfolio schedules for QQQ and iShares S&P 100 ETF (OEF). These are suitable as periodic constituent anchors and independent validation, but filings do not by themselves provide every between-filing index-change effective date.

- SEC full-text search: https://efts.sec.gov/LATEST/search-index
- QQQ 2018 annual holdings example: https://www.sec.gov/Archives/edgar/data/1067839/000119312518355790/d638310dn30b2.htm
- OEF fund page and current holdings: https://www.ishares.com/us/products/239723/ishares-sp-100-etf

## 6. Audit conclusion

The proposed dynamic universe is methodologically preferable to the current retrospective composite universe, but the locally available inputs do **not yet pass** the minimum acceptance requirements.

The decisive unresolved item is exact point-in-time S&P 100 membership, together with delisted-security and ticker-history mapping. Creating a final participant list from current constituents, quarterly holdings snapshots, or manually assembled web tables would give the list a false appearance of precision and could reintroduce survivorship or timing bias.

Therefore:

- No formal "all backtest participants" list is released in this audit version.
- No candidate detector cache should be rebuilt against an unvalidated reconstructed universe.
- Norgate Data is rejected for this client project under its standard personal-use licence despite meeting the technical requirements.
- The recommended production route is a client-owned commercial/institutional licence that explicitly permits internal research, team access, and retention of derived backtest artifacts.
- The first source to re-audit is Financial Modeling Prep Commercial/Enterprise because the project already has an FMP integration; written confirmation is still required for exact Nasdaq-100 and S&P 100/OEX point-in-time coverage.
- Nasdaq GIW, SEC filings, and official index-change announcements can be retained as independent validation sources.

## 7. Licensing gate before procurement

Before any purchase, the client or project owner must obtain written answers to all of the following:

- Does the licensed dataset contain exact effective-date additions and removals for the Nasdaq-100, not all Nasdaq-listed stocks?
- Does it contain exact effective-date membership for the S&P 100/OEX?
- Does coverage include 2018-08-17 through the present?
- Are delisted securities, acquisitions, mergers, ticker changes, and stable identifiers included?
- Are adjusted feature prices and unadjusted execution opens available for the same securities?
- Does the licence permit internal commercial research by the project team?
- May the team retain the generated weekly universe panel, participant inventory, model features, and aggregate backtest results?
- May a participant list or derived universe identifiers be stored in the separate internal backtest database?
- Which outputs, if any, may be committed to a private or public GitHub repository?

## 8. Required deliverables after a source passes

The point-in-time universe build should produce a machine-readable decision panel with at least:

| Field | Meaning |
|---|---|
| `decision_date` | Weekly signal date |
| `security_id` | Stable identifier independent of ticker changes |
| `ticker_at_date` | Tradable ticker on that date |
| `company_name_at_date` | Historical issuer/security name |
| `in_nasdaq_100` | NDX membership flag |
| `in_sp_100` | OEX membership flag |
| `eligible` | Final deduplicated eligibility flag |
| `membership_start` | Effective inclusion date |
| `membership_end` | Effective exclusion date, if any |
| `listing_status` | Active, delisted, acquired, merged, or other status |
| `exchange_at_date` | Historical listing exchange |
| `price_data_start` | Earliest usable market-data date |
| `price_data_end` | Latest usable market-data date |
| `source` | Membership/security-master source |
| `source_version` | Reproducibility metadata |

The requested Markdown participant inventory should then contain every unique historical security in the decision panel, its index membership, first and last eligible dates, ticker changes, terminal status, and market-data coverage. That inventory can safely be synchronized to the separate backtest database only after the decision panel passes duplicate, count, membership-date, identifier, and price-coverage checks.
