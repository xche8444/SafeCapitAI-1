# Safeguard Investment Platform - Paid Release Legal and Compliance Audit

Date: 2026-05-05  
Repository: `C:\Users\pxp\Desktop\k\protfolio2`  
Prepared for: pre-release review of a Docker-deployed paid investment intelligence platform  
Status: legal/compliance engineering audit, not legal advice

## 1. Executive Summary

The platform is not ready for paid public release in the United States, European Union, United Kingdom, Canada, Australia, Singapore, Hong Kong, Japan, or other regulated markets without remediation. The largest issues are not only disclaimer language. They come from the product's actual functionality: portfolio optimization, "recommended allocation changes", risk profiling, social/news intelligence, paid subscriptions, API/data redistribution, and multi-source scraping.

The current codebase combines:

- market data from commercial APIs and exchanges;
- news and article extraction from API, RSS, Google News RSS, homepage discovery, Finviz, and article body extraction tools;
- social data from Reddit, YouTube, Telegram, and channel/message scrapers;
- government or macro sentiment tables and Federal Reserve RSS;
- AI sentiment, event strength, forecasts, expected moves, and portfolio optimization;
- paid plans, checkout, influencer commissions, API access, and enterprise/on-premise positioning.

That combination creates regulated financial advice, copyright/data licensing, platform terms, privacy, consumer protection, payment, cybersecurity, and advertising risks.

### Release decision

Recommendation: **Do not launch as a paid public platform until the release blockers in Section 3 are remediated and external counsel confirms the intended jurisdictions and licensing model.**

### Highest severity findings

| ID | Severity | Finding | Release impact |
|---|---:|---|---|
| R0-1 | Blocker | Portfolio optimization, user risk profiling, "Recommended allocation changes", and "personalized recommendations" can be treated as personalized investment advice in many jurisdictions. | Requires product redesign, registration/licensing, jurisdiction blocking, or licensed advisory partner. |
| R0-2 | Blocker | Market/news/social data sources are not covered by a documented commercial redistribution license register. Some vendors expressly restrict display, resale, sublicensing, redistribution, or commercial use. | Cannot sell paid access until rights are confirmed source by source. |
| R0-3 | Blocker | Social ingestion stores authors, comments, post bodies, channel messages, and behavioral sentiment without a complete privacy notice, lawful basis, retention schedule, deletion workflow, or platform compliance controls. | GDPR/UK GDPR/CCPA and platform ToS exposure. |
| R0-4 | Blocker | Terms of Service and Privacy Policy are referenced during checkout but were not found as implemented pages. Auto-renewal, refunds, cancellation, taxes, trial terms, and data use disclosures are incomplete. | Paid subscription checkout should not go live. |
| R0-5 | Blocker | Hardcoded Reddit API credentials exist in backend code, `.env` is not ignored at root, and API keys can be logged by data clients. | Security and vendor account breach risk. |
| R0-6 | Blocker | News/article extraction may copy or store protected article text beyond RSS/API license scope. | Copyright, database right, and contract risk. |

## 2. Scope and Method

This audit inspected the local repository and Docker-oriented runtime configuration, including:

- `README.md`
- `docker-compose.yml`
- root `.gitignore` and frontend `.gitignore`
- backend API clients, routes, payment services, government client, data ingestion and database scripts
- data ingestion scripts under `data/`
- frontend legal gate, risk disclaimers, pricing, checkout, portfolio, preferences, and analysis pages
- visible references to APIs, scraping, subscriptions, disclaimers, profiling, optimization, recommendations, forecasts, and social/news processing

The audit also reviewed current public references from major regulators, privacy authorities, platform terms, and data vendors. References are listed in Section 14.

Limitations:

- This is an engineering and product compliance audit, not a legal opinion.
- Vendor contracts, production `.env` values, production database contents, deployed Terms/Privacy pages, customer geographies, and actual paid tier entitlements were not available.
- "Legal issue" in this report means a credible issue requiring counsel, contract review, or product remediation before paid release.

## 3. Release Blockers

### R0-1. Regulated investment advice risk

Evidence:

- `frontend/src/pages/Preferences.js` uses an "Investment Profile Assessment", behavioral questions, risk profile labels, and asset preferences.
- `frontend/src/pages/PortfolioNeoPage.jsx` includes "Recommended allocation changes".
- `frontend/src/pages/PortfolioPage.jsx` includes portfolio optimization and expected impact language.
- `backend/application/services/portfolio/optimizer.py` computes optimized portfolio weights.
- `backend/database/scripts/data_ingestion.py` ingests forecasts with `risk_message` and `recommendation`.
- `frontend/src/pages/Pricing.js` sells "Advanced analysis modules", "Price alerts", "Unlimited News Analysis", and "Unlimited Social media analyses".

Risk:

Many jurisdictions distinguish general market information from personalized recommendations. Once the platform considers a user's profile, holdings, watchlist, preferences, risk tolerance, behavior, or portfolio and suggests allocation changes, it may cross from information/publishing into regulated advice or portfolio management. A disclaimer is helpful, but it does not override the product's actual behavior.

Jurisdiction examples:

- United States: Investment adviser status can arise where a business is paid for advice about securities. Broker-dealer and FINRA communication rules may also apply if securities recommendations are made.
- EU: MiFID II treats investment advice as personal recommendations to clients regarding financial instruments.
- UK: FCA rules and the regulated activity perimeter treat advice and financial promotions as controlled areas.
- Canada: online advice and portfolio management can require registration.
- Australia: personal financial product advice generally requires an Australian financial services license or an authorized representative model.
- Singapore, Hong Kong, and Japan: advising on securities, futures, or investment products generally falls within licensing regimes.

Required remediation before paid release:

1. Choose one path:
   - pure information tool with no personalized recommendation, no allocation advice, and no individualized trading signal;
   - licensed investment adviser/portfolio manager model;
   - broker/adviser partner model;
   - jurisdiction-limited release with blocking where permissions are absent.
2. Replace "recommended allocation changes", "personalized recommendations", and similar wording with neutral analytics if operating as an information-only product.
3. Ensure any optimization output is clearly user-directed, educational, generic, and not a recommendation to transact, unless licensed.
4. Add product controls that prevent individualized "buy/sell/hold", "increase/decrease", "rebalance now", or "optimal portfolio for you" output.
5. Obtain counsel signoff for each target jurisdiction.

### R0-2. Data licensing and redistribution risk

Evidence:

- Commercial market APIs: FMP, Massive/Polygon, Twelve Data, MarketAux, NewsData, NewsAPI, CryptoCompare, CryptoPanic, Etherscan, BlockCypher.
- Exchange/public APIs: Binance, CoinGecko.
- Scraped or RSS/news sources: Reuters RSS, MarketWatch RSS, Yahoo Finance RSS, CNBC RSS, Nasdaq RSS, Federal Reserve RSS, Google News RSS, Finviz, Kitco, article extraction through `trafilatura`.
- Social platforms: Reddit API/PRAW, YouTube Data API, Telegram/Telethon public channels.
- Pricing advertises paid user access, social/news analysis, real-time price updates, enterprise API access, and on-premise deployment.

Risk:

Paid SaaS display, API access, enterprise resale, derived analytics, caching, redistribution, and on-premise delivery often require commercial data licenses. Free or personal-use API keys usually do not allow paid multi-user display or redistribution. Vendor terms can also restrict derived data, storage duration, attribution, sublicensing, caching, rate limits, branding, and audit rights.

Required remediation before paid release:

1. Create a data license register for every source and endpoint.
2. Record plan type, permitted use, display rights, redistribution rights, caching/storage rules, attribution, territory, user count, audit obligations, and termination requirements.
3. Disable all sources without documented paid commercial rights.
4. Remove "API access" and "on-premise deployment" from paid tiers unless upstream licenses allow redistribution and downstream use.
5. Add source attribution and delayed-data labels wherever required.

### R0-3. Social platform personal data and platform ToS risk

Evidence:

- `data/RedditScrapper.py` collects post IDs, titles, content, authors, URLs, comments, reply authors, scores, and timestamps.
- `backend/application/clients/reddit.py` fetches Reddit posts, comments, searches, and subreddits.
- `data/youTubeScrapper.py` fetches YouTube video metadata and top-level comments.
- `data/telegramScrapper.py` fetches public Telegram channel messages from many crypto/trading/signal channels.
- Database ingestion stores raw and cleaned social posts, comments, authors, URLs, payloads, and platform IDs.
- Sentiment services classify social text into bullish/bearish/neutral categories.

Risk:

Usernames, posts, comments, channel messages, URLs, and behavioral sentiment labels are personal data in GDPR/UK GDPR and can be personal information under CCPA/CPRA. The platform also creates derived inferences about market sentiment and potentially user behavior. Scraping, storing, enriching, and reselling social content may violate platform developer terms or require specific disclosures, deletion handling, and user privacy controls.

Required remediation before paid release:

1. Publish a privacy policy describing every category of collected social data and inference.
2. Define lawful basis by region and perform a DPIA for EU/UK processing.
3. Implement retention limits, deletion workflows, source takedown propagation, and data subject request handling.
4. Stop collecting or displaying author names unless needed and legally justified.
5. Avoid storing full comment bodies where aggregate sentiment is enough.
6. Confirm Reddit, YouTube, and Telegram terms allow the exact ingestion, storage, display, and paid analysis model.

### R0-4. Missing paid subscription legal surface

Evidence:

- `frontend/src/pages/Checkout.jsx` says completion means agreement to Terms of Service and Privacy Policy.
- No implemented Terms of Service or Privacy Policy pages were found in inspected route/component search.
- `frontend/src/pages/Pricing.js` advertises a 7-day free trial, no credit card required to start, "Unlimited" features, crypto payment support, and influencer commissions.
- Checkout text includes auto-renewal.

Risk:

Paid subscriptions require clear price, billing frequency, auto-renewal terms, cancellation method, refund policy, trial terms, taxes, consumer withdrawal rights where applicable, and enforceable clickwrap. US FTC negative option requirements, EU/UK consumer laws, card network rules, Stripe/PayPal rules, and local tax requirements can apply.

Required remediation before paid release:

1. Add versioned Terms of Service, Privacy Policy, Cookie Notice, Data Processing Addendum for enterprise, refund policy, and cancellation policy.
2. Make Terms/Privacy links real and visible before checkout.
3. Add explicit auto-renewal consent and cancellation instructions at checkout.
4. Resolve the mismatch between "No credit card required to start" and the paid checkout flow.
5. Qualify "Unlimited" features with fair use, rate limits, vendor limits, and abuse controls.
6. Add tax/VAT/GST handling and invoicing controls.
7. Add influencer/affiliate disclosures and monitoring.

### R0-5. Secrets and credential handling

Evidence:

- `backend/application/clients/reddit.py` contains hardcoded fallback Reddit `client_id`, `client_secret`, and `user_agent`.
- Root `.gitignore` does not ignore `.env` or `data/.env`.
- `backend/application/clients/twelvedata_client.py` logs request parameters that include `apikey`.
- `backend/application/clients/polygon_client.py` logs a partial API key.
- `frontend/src/services/paymentService.js` logs token substrings.

Risk:

Credential leakage can breach vendor terms, expose paid data accounts, compromise users, and create incident notification obligations. Partial secrets and token fragments should not appear in production logs.

Required remediation before paid release:

1. Remove hardcoded credentials and rotate the Reddit credentials.
2. Add `.env`, `.env.*`, `data/.env`, and secrets files to `.gitignore`.
3. Add secret scanning to CI.
4. Redact API keys, tokens, cookies, and payment identifiers from logs.
5. Use a secret manager or Docker secrets in production.

### R0-6. Copyright, database right, and article extraction risk

Evidence:

- Message Intelligence sources include RSS feeds from major publishers, Google News RSS, Finviz scraping, homepage crawling, RSS discovery, and article body extraction.
- News ingestion uses API sources plus RSS and then runs a webscrape extraction step.
- Paid plans sell "Unlimited News Analysis".

Risk:

RSS feeds and search snippets do not generally grant rights to copy, store, summarize, display, or resell full article text. In the EU/UK, database rights and press publisher rights may also be relevant. Automated extraction of article bodies for paid analysis can breach copyright, database rights, robots restrictions, and publisher terms.

Required remediation before paid release:

1. Use licensed news APIs or direct publisher licenses for paid news intelligence.
2. Store only what the license allows.
3. Prefer headline, URL, source, timestamp, and licensed snippets if full text rights are absent.
4. Add source attribution, canonical links, and takedown workflow.
5. Disable Google News RSS, Finviz scraping, homepage crawling, and full article extraction in paid production unless counsel and contracts approve.

## 4. Data Source Inventory and Compliance Notes

| Source | Code evidence | Data type | Main legal/compliance issue | Required action |
|---|---|---|---|---|
| Financial Modeling Prep | `backend/application/clients/fmp_client.py` | quotes, historical, forex, commodities, indexes, profiles | commercial use, display, redistribution, derived data, sublicensing | obtain commercial license covering paid SaaS and any API/on-premise use |
| Massive/Polygon | `backend/application/clients/polygon_client.py`, whale tracking | market prices, trades, aggregates | market data redistribution, exchange pass-through terms, branding, real-time display | confirm commercial display/redistribution rights and exchange fees |
| Twelve Data | `backend/application/clients/twelvedata_client.py` | time series, futures/commodities | commercial display, caching, attribution, API key logging | license review and logging fix |
| MarketAux | `backend/application/services/news/marketaux.py` | news metadata/articles/entities | news redistribution, caching, attribution, plan limits | confirm paid plan and storage/display rights |
| NewsData | `data/news_ingestion.py` | news articles | commercial usage, article text rights, attribution | license review |
| NewsAPI | `data/news_ingestion.py` | news articles | paid/commercial restrictions and article rights | use paid commercial plan if available and within terms |
| GNews package / Google News | `data/news_ingestion.py`, `sources.py` | search/RSS news results | scraping/RSS terms, copyright, publisher rights | disable for paid production unless approved |
| Mediastack | `data/news_ingestion.py` | news articles | license scope and attribution | license review |
| Reuters/MarketWatch/Yahoo/CNBC/Nasdaq RSS | `sources.py` | RSS headlines/summaries | RSS terms and copyright | display only permitted fields, attribute, avoid full text |
| Federal Reserve RSS | `sources.py` | government news | public sector reuse/attribution | document reuse terms and source labels |
| Finviz | `sources.py` | quote page data | website scraping and terms | replace with licensed API |
| Kitco | `sources.py` | metals news/page data | website terms and copyright | license review or disable |
| CryptoCompare | `data/CryptoPanic_CoinCompare.py` | crypto news/data | API license, attribution, redistribution | license review |
| CryptoPanic | `data/CryptoPanic_CoinCompare.py` | crypto news/social signals | API license, content rights | license review |
| CoinGecko | `data/coinGecko_ingestion.py` | crypto prices/market data | API terms, attribution, caching, commercial tier | confirm commercial plan |
| Binance WebSocket/API | `data/binance_ingestion.py`, `data/binance_historic_ingestion.py` | crypto klines/prices | exchange terms, market data usage, regional restrictions | terms review and jurisdiction restrictions |
| Etherscan | `backend/application/clients/whale_tracking.py` | Ethereum transactions | API terms, attribution, rate limits | license review |
| BlockCypher | `backend/application/clients/whale_tracking.py` | Bitcoin transactions | API terms, redistribution | license review |
| yfinance/Yahoo | `backend/application/clients/whale_tracking.py` | stock data | unofficial scraping/data source risk | replace with licensed market data vendor |
| Reddit API/PRAW | `data/RedditScrapper.py`, `backend/application/clients/reddit.py` | posts, comments, authors | developer terms, personal data, deletion propagation, paid analytics | contract/terms review, privacy controls, rotate exposed credentials |
| YouTube Data API | `data/youTubeScrapper.py` | videos, comments | API services terms, privacy policy, data storage/refresh/deletion, branding | comply with YouTube API policies or disable |
| Telegram/Telethon | `data/telegramScrapper.py` | public channel messages | platform terms, privacy, channel rights, paid signal content | disable or legal review per channel/source |
| Government macro DB tables | `backend/application/clients/government_client.py` | global/country/metric sentiment, macro metrics | source provenance unknown, attribution, accuracy | document original source for every table |

## 5. Component Language and Product Functionality Audit

| Area | Current language/function | Issue | Recommended change |
|---|---|---|---|
| Legal gate | broad "not advice" disclaimer | helpful but insufficient if product gives individualized recommendations | keep, but align product behavior with disclaimer |
| Legal gate | geolocation through `ipapi.co/json/` | third-party transfer before clear privacy consent may require notice and lawful basis | disclose geolocation provider and purpose before call or use server-side country from billing/IP with privacy notice |
| Legal gate | US/EU/AU/Turkey notices | incomplete for UK, Canada, Singapore, Hong Kong, Japan | add jurisdiction notices or region blocking |
| Preferences | "Investment Profile Assessment" | risk profiling can support personal recommendation finding and triggers privacy profiling obligations | rename to "Risk awareness questionnaire" and avoid recommendation linkage |
| Preferences | "personalized recommendations" | direct advice signal | replace with "personalized educational views" only if no allocation/trade guidance |
| Portfolio | "Recommended allocation changes" | likely personal recommendation | replace with "Hypothetical allocation scenario" and require user-selected assumptions |
| Portfolio | "Optimize Portfolio" | can imply individualized advisory service | rename to "Run hypothetical efficient frontier" or remove for unlicensed release |
| Forecasts | `recommendation` field | stored recommendation is high-risk | change data model to neutral `observation` or `scenario_note` |
| Risk badge | "review behaviors before trades" | implies behavioral coaching around trading decisions | reword as general educational note |
| Pricing | "Unlimited News Analysis" and "Unlimited Social media analyses" | may exceed vendor license and fair-use constraints | add plan limits and source-dependent availability |
| Pricing | "API access" | could be data redistribution/sublicensing | remove until upstream licenses permit |
| Pricing | "On-premise deployment option" | could redistribute data/content to enterprise environment | require enterprise contracts and vendor permission |
| Pricing | "30% commission" influencer program | requires endorsement/affiliate disclosures | add affiliate terms and disclosure tooling |
| Checkout | Terms/Privacy links referenced | missing enforceable legal pages | implement versioned Terms, Privacy, refund, cancellation, cookie notices |
| Risk disclaimer | "Data may be delayed/inaccurate" | good baseline but too small for paid regulated product | add source-specific delay, accuracy, and no-reliance disclosures |

## 6. Jurisdictional Analysis

### United States

Primary issues:

- Investment adviser regulation if paid product provides advice about securities or portfolio allocation.
- Broker-dealer/FINRA communication concerns if securities recommendations or promotional investment claims are made.
- SEC/FTC marketing and anti-fraud exposure for performance, forecasts, AI claims, and testimonials.
- FTC endorsement rules for influencer commissions.
- FTC negative option and state auto-renewal rules for subscriptions.
- CCPA/CPRA if California thresholds are met, plus state privacy laws.
- Copyright and publisher rights for news content.

Release posture:

- Do not offer personalized allocation, "recommended changes", buy/sell/hold, or asset-specific recommendations to US retail users unless registered or operating under counsel-approved exemption/partner model.
- Add clear "not real-time unless stated", source delay, and no-guarantee disclosures.
- Add affiliate disclosures next to influencer links and in creator terms.

### European Union

Primary issues:

- MiFID II investment advice/personal recommendation rules.
- Market Abuse Regulation concerns if signals or content could be misleading or manipulative.
- GDPR lawful basis, transparency, profiling, automated decision-making, data minimization, retention, cross-border transfer, DSR handling, and DPIA.
- EU AI Act may apply depending on AI use, user claims, transparency obligations, and risk classification.
- Copyright, database rights, and press publisher rights for news extraction.
- Consumer Rights Directive and local auto-renewal/e-commerce rules.

Release posture:

- EU release should be blocked until the product is either non-personalized information-only or licensed/partnered.
- Perform DPIA for social ingestion, behavior/risk profiling, AI sentiment/forecasting, and any automated ranking that affects users.
- Add EU privacy notices, cookie consent where required, DPA/SCCs for processors, and source takedown process.

### United Kingdom

Primary issues:

- FCA financial promotion and regulated advice perimeter.
- UK GDPR and Data Protection Act obligations, including automated decision-making/profiling guidance.
- Copyright/database rights.
- Consumer subscription and advertising rules.

Release posture:

- Avoid UK financial promotions that invite or induce investment activity unless approved by an authorized person or exempt.
- Add UK-specific disclaimer, risk warnings, and geoblocking if no authorization path exists.

### Canada

Primary issues:

- Securities registration may apply to online advice, portfolio management, or recommendations.
- Privacy laws, including PIPEDA and provincial privacy laws.
- CASL if marketing emails or notifications are used.
- Consumer subscription rules by province.

Release posture:

- Treat portfolio optimization and allocation changes as likely requiring securities counsel review.
- Do not market as advice, wealth management, or robo-advice without registration analysis.

### Australia

Primary issues:

- Personal financial product advice generally requires an Australian Financial Services License or authorized representative status.
- ASIC distinguishes factual information, general advice, and personal advice.
- Design and distribution obligations may apply to financial products.
- Australian Consumer Law for subscription claims, pricing, and refunds.

Release posture:

- If serving Australians, either keep product to factual/general information or implement AFSL/authorized representative path.
- Add Australian general advice warnings only if product actually remains general advice.

### Singapore

Primary issues:

- Financial Advisers Act and Securities and Futures Act licensing/perimeter issues.
- MAS rules for dealing/advising on capital markets products.
- PDPA personal data obligations.

Release posture:

- Block personalized advice and portfolio recommendations unless MAS licensing or exemption is confirmed.

### Hong Kong

Primary issues:

- SFC regulated activity Type 4, advising on securities, and potentially Type 9 asset management if portfolio management is offered.
- Advertising and invitation restrictions.
- Personal Data (Privacy) Ordinance obligations.

Release posture:

- Do not offer personalized recommendations or advisory marketing in Hong Kong without SFC review.

### Japan

Primary issues:

- Financial Instruments and Exchange Act regulation of investment advisory and agency business.
- APPI privacy obligations.
- Consumer contract and subscription disclosure requirements.

Release posture:

- Block or localize until investment advisory perimeter and registration obligations are reviewed.

### Turkey

Primary issues:

- Existing legal gate includes Turkey, but the product should still avoid capital markets advice without local authorization.
- KVKK privacy obligations may apply.

Release posture:

- Keep Turkey gated until counsel verifies local capital markets and data protection requirements.

## 7. Privacy and Data Protection Audit

### Personal data categories processed

- account registration data and authentication identifiers;
- payment/subscription identifiers;
- IP address, country, legal acceptance record, disclaimer version/hash;
- user preferences, assets, portfolio, risk questionnaire answers, watchlists;
- social media usernames, posts, comments, replies, channel messages, URLs, scores, and timestamps;
- derived sentiment labels, risk awareness labels, forecasts, and behavioral inferences;
- possible LLM/chat prompts and responses.

### Key gaps

1. No complete Privacy Policy page found.
2. No clear retention schedule for raw social/news data.
3. No deletion propagation process for Reddit/YouTube/Telegram content that is deleted at source.
4. No data subject access, deletion, correction, export, objection, or opt-out workflow found.
5. No documented lawful basis by jurisdiction.
6. No DPIA for social scraping, sentiment inference, behavioral profiling, and AI forecasting.
7. No child/minor exclusion flow found.
8. Third-party geolocation (`ipapi.co`) appears before a complete privacy disclosure.
9. LocalStorage token storage increases XSS account takeover impact.

### Required controls

- Publish privacy notice before data collection.
- Maintain a data map and record of processing activities.
- Minimize social data storage and pseudonymize where possible.
- Add retention and purge jobs.
- Add DSR/takedown workflow and support mailbox.
- Add cookie/analytics consent if non-essential tracking is used.
- Add processor list and DPA/SCCs for Stripe, PayPal, hosting, LLM providers, email, analytics, and data vendors.
- Add human review or user contest rights if any automated decision has meaningful effects.

## 8. Payment, Subscription, Consumer, and Tax Audit

### Observed paid features

- monthly/annual plans;
- Stripe and PayPal checkout;
- auto-renewing subscription text;
- free trial messaging;
- enterprise plan;
- API access;
- on-premise option;
- influencer commission program;
- possible crypto payment marketing.

### Legal issues

- Missing Terms/Privacy implementation makes checkout consent weak.
- Auto-renewal terms must be prominent and separately clear in many jurisdictions.
- Cancellation must be easy and online.
- Trial terms must state when billing begins, whether card is required, and how to cancel.
- "Unlimited" must be truthful and qualified.
- Refund and withdrawal rights must be jurisdiction-specific.
- VAT/GST/sales tax and invoices must be handled.
- Affiliate/influencer compensation must be disclosed.
- Crypto payments may add AML, tax, accounting, sanctions, refund, volatility, and consumer disclosure issues.

### Required controls

1. Implement versioned legal documents and checkout acceptance storage.
2. Add subscription renewal emails and cancellation UI.
3. Add receipts, invoices, tax calculation, and refund workflow.
4. Add fraud, sanctions, and export screening for enterprise/crypto payments.
5. Add affiliate terms, required disclosure language, and monitoring.

## 9. AI, Forecasting, and Model Governance

The platform uses sentiment, FinBERT-style classification, event strength, forecasts, expected moves, portfolio optimization, and possibly OpenAI/DeepSeek/Ollama chat endpoints.

Risks:

- AI outputs can be misleading if presented as predictive certainty.
- Model-generated advice can trigger investment adviser concerns.
- User prompts and portfolio data may be sent to third-party model providers.
- Training or reuse of user data must be disclosed and controlled.
- Historical backtests/performance metrics can be regulated marketing.

Required controls:

- Add model cards or methodology notes for each analytics module.
- Label outputs as probabilistic and not guaranteed.
- Avoid target prices, "should buy/sell", or personalized recommendations unless licensed.
- Add human escalation/reporting for harmful or erroneous outputs.
- Disclose third-party AI providers and data sharing.
- Maintain prompt/output logs with redaction and retention controls.
- Validate claims before using them in marketing.

## 10. Security Audit

Key issues:

- Hardcoded Reddit credentials.
- `.env` files not ignored at repository root.
- API key/token logging.
- LocalStorage token storage.
- Password minimum of six characters in signup UI.
- Many high-value vendor keys in Docker env.
- No visible production incident response plan, secrets rotation plan, or vendor key separation by environment.

Required controls:

- Remove hardcoded credentials and rotate exposed keys.
- Add `.env*` to `.gitignore`, except safe examples like `.env.example`.
- Add secret scanning in CI and pre-commit.
- Redact all logs.
- Use HttpOnly secure cookies for auth tokens where feasible.
- Enforce stronger passwords or passwordless/OIDC/SSO.
- Add rate limiting, bot protection, audit logs, and admin access controls.
- Document incident response and breach notification workflow.

## 11. Government Data and Macro Sentiment

The government client reads from database schema tables rather than fetching all government data directly. Federal Reserve RSS is included in message sources. The source of macro tables and government sentiment tables was not fully evident.

Risks:

- Public government data is often reusable, but not always without attribution or conditions.
- Government data from non-US jurisdictions may have different copyright/database rights.
- Derived "government sentiment" may imply official endorsement if not clearly labeled.
- Macro/economic data can be revised, delayed, or sourced from commercial redistributors.

Required controls:

- Add provenance fields for every macro/government data row.
- Label source, publication time, revision time, and retrieval time.
- Add "not affiliated with or endorsed by any government agency."
- Confirm reuse terms per agency/source.

## 12. Paid Release Readiness Checklist

### Must complete before any paid public launch

- [ ] Remove individualized recommendations or obtain licensing/partner coverage.
- [ ] Replace "Recommended allocation changes" and "personalized recommendations" wording.
- [ ] Complete vendor license register for every market, news, government, and social source.
- [ ] Disable unlicensed scraping and full article extraction in production.
- [ ] Implement Terms of Service, Privacy Policy, Cookie Notice, refund policy, cancellation policy, and affiliate terms.
- [ ] Implement versioned clickwrap and legal document acceptance records.
- [ ] Add region gating for jurisdictions where advice/data rights are unresolved.
- [ ] Rotate hardcoded credentials and remove all secrets from code/logs.
- [ ] Add `.env*` ignore rules and secret scanning.
- [ ] Implement privacy data map, retention, DSR, deletion, and takedown workflows.
- [ ] Perform DPIA for EU/UK social scraping/profiling/AI features.
- [ ] Add subscription auto-renewal, cancellation, refund, tax, and invoice compliance.
- [ ] Add source attribution and delayed-data labels.
- [ ] Add production security controls and incident response plan.

### Should complete before enterprise sales

- [ ] Data Processing Addendum.
- [ ] Enterprise security schedule.
- [ ] Vendor sublicensing/downstream use review.
- [ ] On-premise data license review.
- [ ] SLA terms and support boundaries.
- [ ] Audit log export and admin role controls.
- [ ] Sanctions/export screening.

## 13. Recommended Product Redesign for Lower-Risk Launch

If the business wants to launch quickly without becoming a regulated investment adviser, the lower-risk product should be:

- a market/news/social monitoring dashboard;
- generic asset-level analytics, not user-specific advice;
- no portfolio optimization tied to user holdings;
- no "recommended allocation changes";
- no buy/sell/hold language;
- no target prices unless sourced and licensed as research;
- no user-specific trading alerts;
- no "personalized recommendations";
- source-limited to licensed commercial APIs;
- clear delays, attribution, and methodology notes;
- paid plans based on workspace seats, watchlist count, refresh frequency, and licensed source entitlements.

Suggested wording replacements:

| Replace | With |
|---|---|
| Recommended allocation changes | Hypothetical allocation scenario |
| Optimize Portfolio | Compare hypothetical allocations |
| Personalized recommendations | Personalized educational dashboard |
| Buy/Sell/Hold | User-defined watch status |
| Expected move | Historical/estimated volatility scenario |
| Best asset | Asset ranked by selected metric |
| Risk profile | Risk awareness profile |
| Advanced analysis modules | Advanced market monitoring modules |

## 14. References

### Financial regulation and advertising

1. SEC, Investment Adviser Registration: https://www.sec.gov/investment/investment-adviser-registration
2. FINRA Rule 2210, Communications with the Public: https://www.finra.org/rules-guidance/rulebooks/finra-rules/2210
3. EU MiFID II, Directive 2014/65/EU: https://eur-lex.europa.eu/eli/dir/2014/65/oj
4. EU Market Abuse Regulation, Regulation (EU) No 596/2014: https://eur-lex.europa.eu/eli/reg/2014/596/oj
5. UK FCA Handbook PERG 8, Financial promotion and related perimeter guidance: https://www.handbook.fca.org.uk/handbook/PERG/8/
6. ASIC RG 244, Giving information, general advice and scaled advice: https://asic.gov.au/regulatory-resources/find-a-document/regulatory-guides/rg-244-giving-information-general-advice-and-scaled-advice/
7. CSA Staff Notice 31-342, online advice: https://www.osc.ca/en/securities-law/instruments-rules-policies/3/31-342/csa-staff-notice-31-342-guidance-portfolio-managers-regarding-online-advice
8. Singapore Financial Advisers Act 2001: https://sso.agc.gov.sg/Act/FAA2001
9. Hong Kong SFC, Types of regulated activity: https://www.sfc.hk/en/Regulatory-functions/Intermediaries/Licensing/Types-of-regulated-activity
10. Japan FSA, Legislation and Guidelines: https://www.fsa.go.jp/en/refer/legislation/
11. FTC Endorsement Guides: https://www.ftc.gov/business-guidance/resources/ftcs-endorsement-guides-what-people-are-asking
12. FTC Amended Negative Option Rule: https://www.ftc.gov/business-guidance/resources/amended-negative-option-rule

### Privacy, data protection, and AI

13. GDPR, Regulation (EU) 2016/679: https://eur-lex.europa.eu/eli/reg/2016/679/oj
14. UK ICO, Automated decision-making and profiling guidance: https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/automated-decision-making-and-profiling/
15. California CPPA, CCPA/CPRA regulations: https://cppa.ca.gov/regulations/consumer_privacy_act.html
16. EU AI Act, Regulation (EU) 2024/1689: https://eur-lex.europa.eu/eli/reg/2024/1689/oj

### Platform and data vendor terms

17. Reddit Developer Terms: https://www.redditinc.com/policies/developer-terms
18. YouTube API Services Terms of Service: https://developers.google.com/youtube/terms/api-services-terms-of-service
19. Telegram Terms of Service: https://telegram.org/tos
20. Telegram API Terms of Service: https://core.telegram.org/api/terms
21. Financial Modeling Prep Terms of Service: https://site.financialmodelingprep.com/terms-of-service
22. Massive Terms of Service: https://massive.com/terms
23. Twelve Data Terms: https://twelvedata.com/terms
24. NewsAPI Terms: https://newsapi.org/terms
25. CoinGecko API Terms: https://www.coingecko.com/en/api_terms
26. Binance Terms: https://www.binance.com/en/terms
27. Etherscan Terms: https://etherscan.io/terms
28. BlockCypher Terms: https://www.blockcypher.com/terms.html

## 15. Final Release Recommendation

The platform should be treated as a regulated-risk fintech product, not a simple analytics website. The current implementation has valuable risk-awareness positioning, but the combination of user profiling, portfolio optimization, recommendations, paid access, social/news scraping, and commercial data feeds makes the legal posture high-risk.

The safest next step is a two-track remediation:

1. Product track: convert all personalized investment outputs into neutral, user-directed educational scenarios, remove recommendation language, and gate jurisdictions.
2. Legal/data track: build the license register, legal documents, privacy program, and vendor approvals needed for paid commercial use.

Only after those tracks are complete should the platform run a paid beta, and that beta should initially be limited to jurisdictions and data sources that have been explicitly cleared.
