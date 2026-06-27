# Balance Sheet Regulatory Copy Optimizations

Date: 2026-06-25

## Objective

Reduce regulatory and user-misinterpretation risk on the balance sheet page by tightening product copy, disclaimers, report labels, and public metadata.

## Files Updated

- `frontend/src/pages/Analysis/FragilityMonitorPage.tsx`
- `frontend/src/components/fragility-monitor/FragilityPulseScore.tsx`
- `frontend/src/components/fragility-monitor/FinancialScoringRadar.tsx`
- `backend/comp5703_app/m5/report_generation/templates/report.html.j2`
- `backend/comp5703_app/m5/report_generation/styles/report.css`
- `backend/comp5703_app/m5/report_generation/styles/print.css`
- `backend/comp5703_app/m5/report_generation/openai_search.py`
- `frontend/index.html`

## Optimizations

### 1. Reduced investment-advice implications

Changed stronger wording such as "AI Balance Sheet", "AI-backed explanation", "Discover anomalies", and "Global Risk Dashboard" to research-oriented language such as "Balance Sheet Risk Indicators", "model-generated explanation", "Explore indicators", and "Global Indicator Dashboard".

This makes the page read as an educational data interface rather than an investment advisory or securities research product.

### 2. Strengthened the main disclaimer

Expanded the balance sheet disclaimer to state that the page is:

- For research and education only.
- Not financial advice.
- Not investment research.
- Not a credit rating.
- Not real-time monitoring.
- Not a recommendation to buy, sell, or hold securities.
- Based on model outputs from available historical financial data, which may be incomplete or inaccurate.

### 3. Improved disclaimer visibility

Moved the disclaimer out of the header control row and into an independent sticky notice near the top of the page. This makes the limitation notice more visible before users interact with the dashboard.

### 4. Added report-specific limitation text

Renamed "Download latest report" to "Download research output" and added a dedicated note below the report action:

`Research output only. Not investment research, a credit rating, or a recommendation.`

This reduces the risk that generated downloads are interpreted as formal analyst reports or regulated investment research.

### 5. Removed real-time monitoring implication

Changed "Live monitoring" to "Latest snapshot" and changed "Current risk index" to "Modeled risk index" in the fragility pulse component.

This better matches historical or restored financial data and avoids implying a live surveillance product.

### 6. Reconciled restored data and fallback data language

Updated demo/mock wording to explain that restored financial datasets are used where available, while fallback demo data may appear when database data is unavailable.

This aligns the frontend copy with the RDS dump integration and avoids misleading users about the data source.

### 7. Softened financial score labels

Updated the radar component from "Financial Scoring Radar" language to "Financial Indicator Radar" language. The component now emphasizes indicators rather than formal scores.

### 8. Softened SEO, social, and structured metadata

Updated `frontend/index.html` title, keyword, Open Graph, Twitter, JSON-LD, and noscript copy to avoid phrases such as:

- "AI investing tools"
- "investment risk detection"
- "Detect hidden financial risks"
- "real-time risk detection"
- "for investors"

The replacement language presents SafeCapitAI as an educational financial risk indicator platform and repeats that it does not provide financial advice or investment recommendations.

### 9. Added limitation text inside generated reports

Added a prominent first-page limitation notice to generated report HTML/PDF output:

`Research output only. This document is not financial advice, investment research, a credit rating, real-time monitoring, or a recommendation to buy, sell, or hold securities.`

The report title and section labels were also softened from "Fragility Report", "Executive Summary", "Score Breakdown", and "Live news" toward "Research Output", "Indicator Summary", "Indicator Breakdown", and recent/web-search enrichment wording.

### 10. Aligned localized balance sheet copy

Updated Turkish, Chinese, Arabic, Russian, German, Spanish, and Portuguese balance sheet copy so non-English views use the same regulatory posture as English. The changes remove or soften phrases equivalent to:

- "AI Balance Sheet"
- "Analyst View"
- "Discover anomalies"
- "Global Risk Dashboard"
- "See fragile balance sheets before systemic events"
- "Current risk index"
- "AI insight"

The replacement wording emphasizes balance-sheet risk indicators, model-generated explanations, historical financial data, restored datasets, and data-confidence indicators.

### 11. Softened report enrichment prompt

Changed the domain-enrichment prompt from describing the output as a "formal financial risk report" to a "research-only balance-sheet indicator summary". This reduces the chance that generated language drifts into regulated investment-research framing.

## Verification Scope

No full frontend build or browser validation was performed. The work was limited to targeted code and copy changes requested for the balance sheet page, generated report output, and related public metadata. A targeted text scan was performed for the reviewed high-risk phrases in active source files; the only remaining match was an old report-generation notebook title.
