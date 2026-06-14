# Dashboard User Guide

## Scope

This guide provides end-user instructions for operating the Safeguard dashboard.

It focuses on:

- market view
- company detail
- risk constellation
- PDF report export

It does not cover backend implementation, database structure, or API internals.

## Accessing the Dashboard

When opened in a browser, the dashboard loads as a single analytical workspace containing:

- a top search area
- a global market view
- KPI summary cards
- a company list stream
- company-level detail panels

The language selector in the top bar can be used to switch between the supported interface languages.

## Market View

The upper section of the dashboard is used for market-level exploration.

### Globe and Market Selection

The interactive globe and market buttons are used to move between markets.

- `All Markets` returns the dashboard to the global view
- clicking a market button such as `Brazil` or `Germany` filters the visible company scope
- the selected market also updates the `Country Scope` panel on the right side

### KPI Summary

The KPI cards provide a quick summary of the current visible scope:

- `Companies monitored`
- `High fragility in <year>`
- `Average systemic confidence`

These values update together with the active year, market, and filter selections.

### Top Search and Filter Bar

The dashboard supports both direct search and filter-based narrowing.

Use:

- the main search box to search by company or market keyword
- the year selector to change the active analysis year
- asset size, risk level, fragility, and confidence filters to narrow the company list
- the reset button to clear active filters

If no company matches the current criteria, the dashboard displays an empty-state message rather than leaving the interface in an invalid state.

## Company Stream

The `Master company stream` is the main list used to move from market-level monitoring to company-level analysis.

Each row shows:

- company name
- market / country
- core assets
- fragility score
- confidence
- 5-year trend sparkline

Selecting a row updates the company detail area below.

The company list is intended to support drilldown from market-level monitoring to company-level interpretation. A typical workflow is:

1. choose a market
2. apply year or filter settings
3. inspect the highest-fragility companies
4. open a company for detailed interpretation

## Company Detail View

The lower detail area updates when a company is selected from the company stream or from search results.

### Main Detail Panel

The company detail section shows:

- selected company name
- country / market
- active viewing year
- fragility score
- confidence level
- leverage
- current ratio

This section is the main interpretation entry point for a single company. The selected company should remain consistent across the detail, insight, history, and balance-sheet sections.

### AI Insight

The `AI Insight` card provides a short explanation of why the company is currently being assessed at its present risk level.

It also displays top risk-driver tags where they are available.

This is designed to support interpretation rather than replace the underlying metrics.

### Historical Trend View

The `10-year fragility trajectory vs leverage pressure` section shows:

- fragility score trend over time
- total debt trend over time

This view can be used to determine whether the current risk state is isolated or part of a longer-term pattern.

### Balance Sheet Breakdown

The `Balance Sheet Breakdown` section summarises how the company structure is split across:

- assets
- liabilities
- equity
- ledger-style breakdown items

This section is intended to help users connect the displayed risk score to the underlying financial structure.

## Risk Constellation and Scoring Radar

The dashboard includes a radar-style scoring section within the company detail view.

It is used to show how the selected company scores across major financial themes such as:

- liquidity
- debt
- refinancing

Where peer-comparison data is available, the same area can also display the `Peer-Risk Constellation`.

This visual is used to compare the selected company against similar companies using the best available score pair returned by the backend.

Use it to:

- see whether the selected company sits near or far from peers
- identify whether peer companies cluster in lower- or higher-risk regions
- understand whether the selected company is isolated or moving with a broader peer pattern

If peer data is not available for a company, this section may be reduced or omitted without affecting the rest of the dashboard workflow.

## Downloading the Latest PDF Report

The `Download latest report` button appears in the company detail header.

To use it:

1. select a company
2. wait until the detail panel has loaded
3. click `Download latest report`

Expected behaviour:

- the button changes to a generating state
- the dashboard shows a short status message
- the latest fiscal-year PDF report downloads automatically when ready

The current implementation may take around two minutes to prepare the report, depending on the availability of the latest generated output and related enrichment data. If generation fails, the user should wait briefly and retry from the same company detail view.

## Notes and Current Limitations

The dashboard is operational, but some displayed values still depend on upstream data quality.

Users should expect that:

- some sector values may appear as `Unclassified`
- some company names may still appear in ticker-style form
- some peer-comparison or historical elements may be limited when source data is incomplete

These cases should not prevent normal dashboard use, but they may reduce the amount of interpretation available for a specific company.

## Recommended Usage Flow

For normal use, the following order is recommended:

1. start in `All Markets`
2. select a market or search for a company
3. inspect the company stream and KPI changes
4. open a company row
5. review AI insight, scoring radar, history, and balance-sheet breakdown
6. download the latest PDF report if a formal export is needed

This workflow matches the intended dashboard design: move from broad market monitoring to focused company-level interpretation within a single page.
