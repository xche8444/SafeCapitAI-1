import { useEffect, useMemo, useState } from 'react';
import { cn } from '../lib/utils';

// ─── Policy structure ─────────────────────────────────────────────────────────
const POLICY_SECTIONS = {
  terms:      ['acceptance','eligibility','accounts','acceptableUse','intellectualProperty','disclaimer','limitation','termination','governingLaw','contact'],
  privacy:    ['dataCollection','dataUse','dataSharing','userRights','retention','transfers','children','updates','contact'],
  disclaimer: ['noAdvice','marketRisk','thirdPartyData','noWarranty','limitation','contact'],
  cookies:    ['cookieWhat','cookieCategories','cookieConsent','cookieManage','cookieThirdParty','updates','contact'],
  risk:       ['marketVolatility','leverageRisk','liquidityRisk','lossLimits','suitability','contact'],
  security:   ['accountSafeguards','encryption','incidentResponse','vulnerability','compliance','contact'],
};
const POLICY_ORDER = ['terms','privacy','disclaimer','cookies','risk','security'];

const POLICY_META = {
  terms:      { title:'Terms of Service',      desc:'Service access terms, user obligations, and platform usage rules.',                            updated:'Updated 2 May 2026' },
  privacy:    { title:'Privacy Policy',         desc:'Data collection, processing principles, and privacy rights framework.',                        updated:'Updated 2 May 2026' },
  disclaimer: { title:'Risk & Disclaimer',      desc:'Financial risk statements, non-advisory position, and limitations.',                           updated:'Updated 2 May 2026' },
  cookies:    { title:'Cookie Policy',          desc:'Cookie categories, consent controls, and tracking transparency.',                              updated:'Updated 2 May 2026' },
  risk:       { title:'Trading Risk Notice',    desc:'Market volatility and leveraged product risk disclosures.',                                    updated:'Updated 2 May 2026' },
  security:   { title:'Security Statement',     desc:'Account safeguards, security practices, and incident response notes.',                         updated:'Updated 2 May 2026' },
};

const TOC_LABELS = {
  acceptance:'Acceptance of Terms', eligibility:'Eligibility', accounts:'Accounts & Security',
  acceptableUse:'Acceptable Use', intellectualProperty:'Intellectual Property', disclaimer:'Disclaimers',
  limitation:'Limitation of Liability', termination:'Suspension & Termination', governingLaw:'Governing Law',
  contact:'Contact', dataCollection:'Data We Collect', dataUse:'How We Use Data', dataSharing:'Data Sharing',
  userRights:'Your Rights', retention:'Data Retention', transfers:'International Transfers',
  children:"Children's Privacy", updates:'Policy Updates', noAdvice:'No Investment Advice',
  marketRisk:'Market Risk Notice', thirdPartyData:'Third-Party Data', noWarranty:'No Warranty',
  cookieWhat:'What Are Cookies', cookieCategories:'Cookie Categories', cookieConsent:'Consent',
  cookieManage:'Manage Preferences', cookieThirdParty:'Third-Party Cookies', marketVolatility:'Market Volatility',
  leverageRisk:'Leverage Risk', liquidityRisk:'Liquidity Risk', lossLimits:'Loss Limits',
  suitability:'Personal Suitability', accountSafeguards:'Account Safeguards', encryption:'Encryption',
  incidentResponse:'Incident Response', vulnerability:'Vulnerability Disclosure', compliance:'Compliance',
};

const POLICY_NOTICES = {
  terms:      'Use of SafeCapitAI is subject to these Terms of Service. The service is intended for research and educational purposes only and does not provide investment, financial, legal, or tax advice.',
  privacy:    'This Privacy Policy explains how limited technical data and interface preferences may be processed when you use SafeCapitAI. The Service is designed to minimise personal data collection.',
  disclaimer: 'All outputs from SafeCapitAI, including chart patterns, scores, labels, and AI commentary, are informational only and are not investment, financial, legal, or tax advice. You are solely responsible for all decisions.',
  cookies:    'This Cookie Policy describes the current browser-side storage practices of the SafeCapitAI research and educational application. SafeCapitAI does not use advertising cookies or cross-site tracking cookies.',
  risk:       'SafeCapitAI is a research and educational chart-pattern recognition tool. It does not provide investment, financial, legal, or tax advice, and does not execute trades, custody funds, or manage portfolios.',
  security:   'SafeCapitAI applies reasonable technical and organisational measures appropriate for a research and educational web application. The Service does not ask users for exchange API keys, wallet private keys, seed phrases, passwords, or financial-account credentials.',
};

// ─── Legal body content (from en.json legal.body) ─────────────────────────────
const LEGAL_BODY = {
  terms: {
    acceptance:[
      {type:'p',text:'By accessing, browsing, or using SafeCapitAI, you confirm that you have read, understood, and agreed to these Terms of Service, together with any related policies, including our Privacy & Data Protection Policy, Cookie Policy, Trading Risk Notice, Security Statement, and Risk & Disclaimer documents.'},
      {type:'p',text:'SafeCapitAI is provided as a research, educational, and informational tool for chart-pattern recognition and market-context analysis. The Service does not provide investment, financial, legal, tax, or professional advice. Any chart patterns, signals, scores, market labels, confidence values, AI-generated commentary, or technical explanations shown in the Service are provided for informational purposes only.'},
      {type:'p',text:'Your continued use of the Service after any updates to these Terms means that you accept the revised Terms. If you do not agree to the updated Terms, you should stop using the Service immediately.'},
    ],
    eligibility:[
      {type:'p',text:'The Service is intended for users who are at least 18 years old, or the minimum legal age required in their jurisdiction to access financial-market-related information and online analytical tools.'},
      {type:'p',text:'By using the Service, you represent and warrant that:'},
      {type:'list',items:['You are legally capable of entering into these Terms.','You are not prohibited from using the Service under any applicable law or regulation.','You will use the Service only for lawful, educational, research, or informational purposes.','You understand that cryptocurrency markets are volatile and that any market-related information displayed by the Service may be incomplete, delayed, inaccurate, or subject to change.']},
      {type:'p',text:'The Service is not directed to children or minors. If you are under the applicable legal age, you must not use the Service.'},
    ],
    accounts:[
      {type:'p',text:'SafeCapitAI currently does not require users to create an account. The Service does not ask for your exchange login credentials, wallet private keys, seed phrases, financial account details, government identifiers, or payment information.'},
      {type:'p',text:'You must not enter any sensitive personal, financial, or security information into the Service. In particular, you must not submit:'},
      {type:'list',items:['Exchange API keys.','Wallet private keys or seed phrases.','Passwords or authentication codes.','Bank account or card information.','Government identification documents.','Personal trading account details, balances, or portfolio holdings.']},
      {type:'p',text:'If future versions of the Service introduce account features, you will be responsible for maintaining the confidentiality of your login credentials and for all activities that occur under your account.'},
    ],
    acceptableUse:[
      {type:'p',text:'You agree to use the Service responsibly, lawfully, and only for its intended purpose. You must not misuse the Service or attempt to interfere with its normal operation.'},
      {type:'p',text:'You agree not to:'},
      {type:'list',items:['Use the Service for unlawful, fraudulent, harmful, abusive, or misleading purposes.','Represent SafeCapitAI\'s outputs as guaranteed trading signals, investment recommendations, or professional financial advice.','Attempt to reverse engineer, copy, scrape, overload, or disrupt the Service, its APIs, or its infrastructure.','Use bots, automated scripts, or high-volume requests in a way that could damage or impair the Service.','Upload, transmit, or inject malicious code, viruses, or harmful files.','Attempt to gain unauthorised access to any system, server, database, model endpoint, or user data.']},
      {type:'p',text:'We reserve the right to restrict, suspend, or terminate access to the Service if we reasonably believe that a user has violated these Terms or created risk for the platform, other users, or third-party providers.'},
    ],
    intellectualProperty:[
      {type:'p',text:'All rights, title, and interest in and to the Service, including the interface design, software code, documentation, text, graphics, charts, layouts, workflows, detection logic, scoring methods, aggregation logic, and branding, are owned by the SafeCapitAI project team or its licensors, unless otherwise stated.'},
      {type:'p',text:'You may use the Service for personal, educational, research, and demonstration purposes, subject to these Terms. You must not copy, modify, distribute, sell, sublicense, host, or commercially exploit any part of the Service without prior written permission.'},
      {type:'p',text:'AI-generated commentary, detection summaries, and pattern explanations are produced automatically based on structured inputs and model outputs. These outputs may be used for informational and educational purposes, but you are responsible for independently verifying any information before relying on it.'},
      {type:'p',text:'Nothing in these Terms transfers ownership of any intellectual property rights to you.'},
    ],
    disclaimer:[
      {type:'p',text:'The Service is provided on an "as is" and "as available" basis. To the maximum extent permitted by law, we make no warranties, representations, or guarantees of any kind, whether express, implied, statutory, or otherwise.'},
      {type:'p',text:'We do not guarantee that:'},
      {type:'list',items:['The Service will always be available, uninterrupted, secure, or error-free.','The chart-pattern detection results will be accurate, complete, timely, or reliable.','The AI-generated commentary will be free from errors, omissions, or misleading interpretations.','The market data displayed in the Service will always be current, accurate, or complete.','Any detected pattern, score, signal, label, or analysis will predict future market movement.']},
      {type:'p',text:'SafeCapitAI does not execute trades, place orders, manage portfolios, custody assets, or provide personalised investment advice. You are solely responsible for your own trading, investment, research, and risk-management decisions.'},
    ],
    limitation:[
      {type:'p',text:'To the maximum extent permitted by applicable law, the SafeCapitAI project team, contributors, developers, affiliates, and service providers will not be liable for any direct, indirect, incidental, special, consequential, or punitive damages arising from or related to your use of, or inability to use, the Service.'},
      {type:'p',text:'This includes, without limitation, any loss arising from:'},
      {type:'list',items:['Trading or investment decisions made based on the Service.','Inaccurate, incomplete, delayed, or unavailable market data.','Incorrect pattern detection, scoring, aggregation, or AI-generated commentary.','Service interruptions, technical failures, bugs, security incidents, or data loss.','Third-party services, APIs, model providers, hosting providers, or market-data providers.']},
      {type:'p',text:'You acknowledge that you use the Service at your own risk. If you are dissatisfied with the Service or these Terms, your sole remedy is to stop using the Service.'},
    ],
    termination:[
      {type:'p',text:'We may suspend, restrict, or terminate your access to the Service at any time if we reasonably believe that:'},
      {type:'list',items:['You have violated these Terms or any related policy.','Your use of the Service creates legal, security, operational, or reputational risk.','Your activity may harm the Service, its users, infrastructure, or third-party providers.','We are required to do so by law, regulation, court order, or request from a competent authority.','The Service is discontinued, modified, or no longer available.']},
      {type:'p',text:'You may stop using the Service at any time.'},
      {type:'p',text:'Upon termination or suspension, your right to access and use the Service will immediately cease. Sections relating to intellectual property, disclaimers, limitation of liability, governing law, and any provisions that by nature should survive termination will continue to apply.'},
    ],
    governingLaw:[
      {type:'p',text:'These Terms are governed by the laws of New South Wales, Australia, unless otherwise required by applicable local law.'},
      {type:'p',text:'You agree that any dispute arising out of or relating to these Terms or your use of the Service will first be addressed through good-faith informal discussion with the SafeCapitAI project team. If the dispute cannot be resolved informally, it may be brought before the courts or dispute-resolution bodies with appropriate jurisdiction.'},
      {type:'p',text:'If you access the Service from outside Australia, you are responsible for complying with the laws and regulations of your own jurisdiction.'},
    ],
    contact:[
      {type:'p',text:'If you have any questions about these Terms, the Service, or any related legal, privacy, or security matter, please contact the SafeCapitAI project team through the repository where the Service is published, or through the contact channel provided in the project README or official project documentation.'},
      {type:'p',text:'When contacting us, please include enough information for us to understand your request, such as the relevant page, feature, issue description, and any screenshots or error messages where appropriate.'},
      {type:'p',text:'We may update these Terms from time to time to reflect changes in the Service, legal requirements, project scope, third-party integrations, or industry practice.'},
    ],
  },
  privacy: {
    dataCollection:[
      {type:'p',text:'SafeCapitAI is designed to minimise the collection of personal data. We do not require users to create an account, and we do not intentionally collect names, email addresses, home addresses, telephone numbers, government identifiers, payment details, wallet credentials, exchange API keys, or portfolio holdings.'},
      {type:'h',text:'Interface inputs.'},
      {type:'p',text:'When you use the Service, you may select or provide certain non-personal inputs, such as the cryptocurrency trading pair, timeframe, aggregation mode, analysis window, chart tab, language option, or detection view. These inputs are used to generate the requested chart-pattern analysis and are not intended to identify you personally.'},
      {type:'h',text:'Local browser preferences.'},
      {type:'p',text:'The Service may store limited preferences in your browser, such as your selected interface language. This information is stored locally on your device and is not used to identify you.'},
      {type:'h',text:'Technical request data.'},
      {type:'p',text:'When your browser communicates with our application, API, hosting provider, or third-party services, standard technical metadata may be processed. This may include IP address, user-agent string, browser type, device information, request timestamp, API route, request parameters, and basic connection logs.'},
      {type:'p',text:'You should never submit sensitive personal information, financial credentials, wallet private keys, seed phrases, exchange passwords, or trading-account information into the Service.'},
    ],
    dataUse:[
      {type:'p',text:'We use the limited data described above only for purposes connected to operating, securing, improving, and maintaining the Service.'},
      {type:'p',text:'We may use data to:'},
      {type:'list',items:['Provide chart-pattern detection, scoring, aggregation, and visualisation features.','Generate AI-assisted commentary and market-context explanations.','Remember local interface preferences, such as selected language.','Monitor service availability, performance, and reliability.','Detect, prevent, and investigate abuse, security incidents, or unauthorised access.','Debug errors, resolve technical issues, and improve the stability of the Service.']},
      {type:'p',text:'We do not use personal data to provide personalised financial advice. We do not sell user information to advertisers or data brokers.'},
    ],
    dataSharing:[
      {type:'p',text:'We do not sell, rent, or trade personal information. We only share or transmit data where necessary to operate, secure, or improve the Service.'},
      {type:'h',text:'Market-data providers.'},
      {type:'p',text:'The Service may retrieve public cryptocurrency market data from third-party APIs, such as Binance public market-data endpoints.'},
      {type:'h',text:'AI model providers.'},
      {type:'p',text:'When AI-generated analysis is requested, structured chart-analysis data may be transmitted to an AI model provider, such as OpenAI. We design these requests so that they do not include names, account credentials, wallet details, or other unnecessary personal data.'},
      {type:'h',text:'Hosting and infrastructure providers.'},
      {type:'p',text:'Our frontend, backend, APIs, logs, and related technical infrastructure may be hosted by cloud or infrastructure providers. These providers may process connection metadata and operational logs as necessary to deliver the Service.'},
    ],
    userRights:[
      {type:'p',text:'Depending on your location and applicable privacy laws, you may have rights in relation to personal data we hold about you.'},
      {type:'p',text:'These rights may include:'},
      {type:'list',items:['The right to be informed about how your data is collected and used.','The right to request access to personal data we hold about you.','The right to request correction of inaccurate or incomplete personal data.','The right to request deletion of personal data, where applicable.','The right to object to or restrict certain processing activities.','The right to withdraw consent where processing is based on consent.','The right to lodge a complaint with a relevant privacy or data-protection authority.']},
      {type:'p',text:'To exercise your rights, please contact us using the details in the Contact section. We may need enough information to verify your request and locate any relevant data.'},
    ],
    retention:[
      {type:'p',text:'We retain information only for as long as reasonably necessary for the purposes described in this Privacy Policy.'},
      {type:'list',items:['Interface inputs, such as selected symbol, timeframe, chart window, and aggregation mode, are processed to generate the requested analysis and are not intended to be permanently stored as user profiles.','Local browser preferences remain on your own device until you clear your browser storage or change the setting.','Technical request logs and diagnostic logs are retained only for a limited period needed for security monitoring, debugging, abuse prevention, and operational reliability.']},
      {type:'p',text:'When information is no longer needed, we will take reasonable steps to delete, de-identify, or anonymise it, consistent with applicable legal and operational requirements.'},
    ],
    transfers:[
      {type:'p',text:'SafeCapitAI may use third-party services that operate in multiple countries. As a result, technical request data, structured analysis payloads, or service-related metadata may be processed outside your country of residence.'},
      {type:'p',text:'For example, market-data providers, AI model providers, hosting providers, and infrastructure providers may operate servers or support teams in different jurisdictions, including outside Australia, the United Kingdom, or the European Economic Area.'},
      {type:'p',text:'By using the Service, you understand that limited data necessary to deliver the Service may be processed in other countries where privacy laws may differ from those in your jurisdiction.'},
    ],
    children:[
      {type:'p',text:'The Service is not intended for children or minors. It is designed for users who are at least 18 years old, or the minimum legal age required in their jurisdiction to access financial-market-related tools and information.'},
      {type:'p',text:'We do not knowingly collect personal data from children. Users under the applicable legal age must not use the Service.'},
      {type:'p',text:'If we become aware that a child has provided personal data through the Service, we will take reasonable steps to delete that information.'},
    ],
    updates:[
      {type:'p',text:'We may update this Privacy Policy from time to time to reflect changes in the Service, legal requirements, third-party integrations, data practices, security measures, or industry standards.'},
      {type:'p',text:'When we update this Privacy Policy, we will revise the "Last Updated" date at the top of this page. Where changes are material, we may provide additional notice through the Service, project documentation, or repository.'},
      {type:'p',text:'Your continued use of the Service after an updated Privacy Policy becomes effective means that you acknowledge the updated policy.'},
    ],
    contact:[
      {type:'p',text:'If you have questions about this Privacy Policy, how SafeCapitAI handles information, or how to exercise your privacy rights, please contact the SafeCapitAI project team through the repository where the Service is published, or through the contact channel provided in the project README or official project documentation.'},
      {type:'p',text:'When contacting us, please include enough information for us to understand and respond to your request, such as the nature of your privacy question, the relevant feature or page, and any screenshots or technical details.'},
    ],
  },
  disclaimer: {
    noAdvice:[
      {type:'p',text:'SafeCapitAI is not a financial adviser, investment adviser, broker, exchange, trading platform, portfolio manager, or tax adviser. The Service does not provide investment, financial, legal, tax, accounting, or professional advice.'},
      {type:'p',text:'Any information displayed by the Service, including chart patterns, confidence scores, aggregation labels, bullish or bearish indicators, AI-generated commentary, market-context summaries, risk labels, or technical explanations, is provided for general informational, educational, and research purposes only.'},
      {type:'p',text:'Nothing in the Service should be interpreted as:'},
      {type:'list',items:['A recommendation to buy, sell, hold, or trade any cryptocurrency, token, security, derivative, or financial product.','A personalised investment strategy or portfolio recommendation.','A guarantee of future market performance.','A prediction that any market movement will occur.','A substitute for independent research, professional advice, or your own judgement.']},
      {type:'p',text:'Before making any financial decision, you should conduct your own research and, where appropriate, seek advice from a qualified and licensed professional.'},
    ],
    marketRisk:[
      {type:'p',text:'Cryptocurrency and digital-asset markets are highly volatile, speculative, and risky. Prices may move rapidly and unpredictably due to market sentiment, liquidity conditions, regulatory developments, technical failures, macroeconomic events, or other factors outside our control.'},
      {type:'p',text:'You acknowledge and accept that:'},
      {type:'list',items:['Cryptocurrency prices can rise or fall sharply within a short period.','Past price movements, chart patterns, or technical signals do not guarantee future results.','A pattern detected by the Service may fail, reverse, or become invalid after detection.','Market data may be delayed, incomplete, unavailable, or inaccurate.','You may lose some or all of your invested capital.','You are responsible for managing your own risk, position size, stop-loss strategy, leverage exposure, and trading decisions.']},
      {type:'p',text:'You should never trade money you cannot afford to lose.'},
    ],
    thirdPartyData:[
      {type:'p',text:'SafeCapitAI relies on third-party data sources and service providers to deliver parts of the Service. This may include public cryptocurrency market-data APIs, AI model providers, hosting infrastructure, browser technologies, and other technical services.'},
      {type:'p',text:'The Service may process or display third-party data such as:'},
      {type:'list',items:['Cryptocurrency symbol lists.','OHLCV candle data.','Price and volume information.','Exchange-derived data.','AI-generated language output based on structured analysis payloads.']},
      {type:'p',text:'We do not control all third-party data sources and cannot guarantee that third-party data will always be accurate, complete, timely, reliable, or continuously available.'},
      {type:'p',text:'You are responsible for verifying important information using independent and reliable sources before making any decision.'},
    ],
    noWarranty:[
      {type:'p',text:'The Service is provided on an "as is" and "as available" basis. To the maximum extent permitted by law, we make no warranties, representations, or guarantees of any kind, whether express, implied, statutory, or otherwise.'},
      {type:'p',text:'We do not warrant or guarantee that:'},
      {type:'list',items:['The Service will be uninterrupted, secure, timely, accurate, or error-free.','The chart-pattern recognition engine will correctly detect every relevant pattern.','The scoring, aggregation, or confidence logic will accurately reflect market conditions.','The AI-generated commentary will be complete, reliable, or free from errors.','The Service will meet your expectations or trading objectives.','Any defects, bugs, vulnerabilities, or errors will be corrected immediately.']},
      {type:'p',text:'Technical analysis is inherently uncertain. Chart patterns can be subjective, and different analysts or systems may interpret the same market structure differently.'},
    ],
    limitation:[
      {type:'p',text:'To the maximum extent permitted by applicable law, SafeCapitAI, its project team, contributors, developers, affiliates, service providers, and related parties will not be liable for any loss, damage, claim, cost, or expense arising out of or related to your use of, or inability to use, the Service.'},
      {type:'p',text:'This includes, without limitation:'},
      {type:'list',items:['Trading losses.','Investment losses.','Lost profits or missed opportunities.','Losses caused by reliance on chart patterns, scores, labels, or AI-generated commentary.','Losses caused by inaccurate, delayed, missing, or unavailable market data.','Losses caused by technical errors, bugs, outages, or system downtime.','Losses caused by third-party APIs, exchanges, AI model providers, or hosting providers.','Indirect, incidental, special, consequential, exemplary, or punitive damages.']},
      {type:'p',text:'If you are dissatisfied with the Service, your sole remedy is to stop using it.'},
    ],
    contact:[
      {type:'p',text:'If you have questions about this Risk & Disclaimer Notice, the limitations of the Service, or any risk-related information displayed in SafeCapitAI, please contact the SafeCapitAI project team through the repository where the Service is published, or through the contact channel provided in the project README or official documentation.'},
      {type:'p',text:'We may update this Risk & Disclaimer Notice from time to time to reflect changes in the Service, third-party integrations, risk disclosures, legal requirements, or project scope.'},
    ],
  },
  cookies: {
    cookieWhat:[
      {type:'p',text:'SafeCapitAI uses only limited browser-side storage required to provide a stable user experience. We do not use advertising cookies or cross-site tracking cookies.'},
      {type:'p',text:'Cookies and similar technologies are small data records that a website or browser may store on a user\'s device. They can be used for essential functionality, security, preferences, analytics, or advertising depending on how a service is designed.'},
      {type:'p',text:'SafeCapitAI is designed as a research and educational chart-pattern recognition tool. At the current stage, the Service does not require user accounts, payment flows, or personalised advertising, and therefore does not rely on advertising or cross-site tracking cookies.'},
      {type:'list',items:['No advertising cookies are set by SafeCapitAI.','No cross-site tracking cookies are used by SafeCapitAI.','Browser cache may temporarily store static frontend files to improve loading performance.']},
    ],
    cookieCategories:[
      {type:'p',text:'The current implementation is intentionally minimal and limited to functional preference storage.'},
      {type:'p',text:'The main client-side storage currently used by SafeCapitAI is localStorage for remembering interface preferences, especially the selected language. This helps the interface load in the user\'s chosen language during later visits without requiring an account or server-side user profile.'},
      {type:'list',items:['Functional preference storage: language preference stored under i18n_lang.','Static asset cache: browser-managed cache for frontend resources.','No behavioural advertising category is currently used.','No payment, identity, or financial-account storage is used.']},
      {type:'p',text:'localStorage is controlled by the browser and can be cleared by the user at any time.'},
    ],
    cookieConsent:[
      {type:'p',text:'Because SafeCapitAI does not currently use non-essential advertising or tracking cookies, a separate cookie consent banner is not required for the current implementation.'},
      {type:'p',text:'If analytics, marketing cookies, or other non-essential tracking technologies are added later, SafeCapitAI should provide appropriate notice and obtain consent where required by applicable law.'},
      {type:'p',text:'Any future consent mechanism should clearly identify the purpose of each category, allow users to make a real choice, and avoid enabling non-essential tracking by default where consent is required.'},
      {type:'list',items:['Essential or functional storage should be explained clearly.','Non-essential analytics or marketing technologies should require a separate review.','Users should be able to understand what is stored and why.']},
    ],
    cookieManage:[
      {type:'p',text:'Users can manage or remove browser storage through their browser settings.'},
      {type:'p',text:'Clearing browser storage may remove the saved language preference and cause the interface to return to its default language on the next visit.'},
      {type:'p',text:'Users may also use private browsing modes or browser-level privacy controls to limit local storage and cache behaviour.'},
      {type:'list',items:['Clear site data in the browser settings.','Disable or restrict local storage where supported by the browser.','Use private browsing for temporary sessions.']},
    ],
    cookieThirdParty:[
      {type:'p',text:'SafeCapitAI may interact with third-party services to deliver market data, AI commentary, hosting, and infrastructure, but these are not used by SafeCapitAI for advertising tracking.'},
      {type:'p',text:'The Service may route requests to third-party providers such as Binance for public market data, OpenAI for AI-assisted commentary, and hosting providers for delivery of the frontend and API.'},
      {type:'list',items:['Binance may receive market-data request metadata.','OpenAI may process structured analysis payloads when AI commentary is requested.','Hosting providers may process connection metadata required to deliver the Service.']},
      {type:'p',text:'Users should review the privacy notices of relevant third-party providers for details on their independent processing.'},
    ],
    updates:[
      {type:'p',text:'This Cookie Policy may be updated when the Service changes.'},
      {type:'p',text:'SafeCapitAI may update this policy to reflect technical changes, new browser storage, new analytics tools, or legal requirements.'},
      {type:'list',items:['Review this page when new tracking or analytics features are added.','Keep the wording aligned with the actual implementation.']},
    ],
    contact:[
      {type:'p',text:'Questions about this Cookie Policy should be directed to the SafeCapitAI project team through the repository or contact channel provided in the project README.'},
      {type:'list',items:['Cookie or storage questions.','Requests about browser-side preference data.','Reports of unexpected tracking or storage behaviour.']},
      {type:'p',text:'Do not include private keys, passwords, seed phrases, exchange credentials, or financial-account details in any support request.'},
    ],
  },
  risk: {
    marketVolatility:[
      {type:'p',text:'Cryptocurrency markets are highly volatile, and prices can move sharply within short periods.'},
      {type:'p',text:'SafeCapitAI analyses publicly available market data and displays chart-pattern signals, scores, and AI-assisted commentary. These outputs are informational only and do not remove the inherent uncertainty of market behaviour.'},
      {type:'list',items:['Past price patterns do not guarantee future results.','Signals may change quickly as new candles appear.','Users may lose some or all invested capital.']},
      {type:'p',text:'Nothing in SafeCapitAI should be interpreted as a promise of profit or a guarantee of future performance.'},
    ],
    leverageRisk:[
      {type:'p',text:'Leveraged trading can magnify both gains and losses and may lead to rapid liquidation.'},
      {type:'p',text:'SafeCapitAI does not recommend leverage and does not assess whether leveraged products are suitable for any user. Pattern recognition outputs may be too delayed, incomplete, or uncertain to support high-risk leveraged decisions.'},
      {type:'list',items:['Small price movements can cause large losses when leverage is used.','Liquidation can occur rapidly during volatile conditions.','Fees, funding rates, and slippage may further affect outcomes.']},
      {type:'p',text:'Users should not rely on SafeCapitAI as a risk-control system for leveraged trading.'},
    ],
    liquidityRisk:[
      {type:'p',text:'Liquidity conditions can affect whether a market can be entered or exited at an expected price.'},
      {type:'p',text:'Detected patterns may appear valid on a chart but still be difficult to trade if order-book depth is low or spreads widen. Exchange outages, API delays, fast market conditions, or fragmented liquidity may cause execution prices to differ from displayed market prices.'},
      {type:'list',items:['Thin liquidity may increase slippage.','Stop-loss or take-profit orders may not execute at expected levels.','Public market data may not reflect each user\'s actual execution conditions.']},
      {type:'p',text:'SafeCapitAI does not execute trades and cannot verify the liquidity conditions of a user\'s specific venue or account.'},
    ],
    lossLimits:[
      {type:'p',text:'Users are responsible for setting their own loss limits, risk controls, and decision rules.'},
      {type:'p',text:'The Service does not monitor user accounts, positions, balances, or order history. It cannot enforce stop-losses, portfolio limits, or personal risk limits. Users should independently consider their financial situation, risk tolerance, and ability to absorb losses before making any decision.'},
      {type:'list',items:['Define maximum loss before entering any trade.','Avoid risking funds needed for essential expenses.','Use independent risk management rather than relying on automated commentary.']},
    ],
    suitability:[
      {type:'p',text:'SafeCapitAI is not suitable for users seeking personal financial advice or guaranteed trading signals.'},
      {type:'p',text:'The Service is designed for research, educational, and demonstration purposes. It does not consider a user\'s objectives, financial situation, experience, jurisdiction, tax position, or legal obligations. Users should seek advice from qualified professionals where appropriate.'},
      {type:'list',items:['No personal financial advice is provided.','No legal or tax advice is provided.','No guarantee of accuracy, completeness, profit, or suitability is made.']},
    ],
    contact:[
      {type:'p',text:'Risk-related questions may be submitted to the SafeCapitAI project team. The team may clarify how the Service presents information, but it cannot provide personal investment recommendations or trading instructions.'},
      {type:'list',items:['Ask about how scores or signals are displayed.','Report unclear risk wording.','Do not request personalised buy, sell, or hold advice.']},
    ],
  },
  security: {
    accountSafeguards:[
      {type:'p',text:'SafeCapitAI is designed to minimise sensitive data exposure.'},
      {type:'p',text:'The Service does not require user accounts for the current chart-pattern recognition workflow and does not ask users to submit exchange API keys, wallet private keys, seed phrases, passwords, bank details, payment-card data, government identifiers, or KYC documents.'},
      {type:'list',items:['Do not provide private keys or seed phrases.','Do not provide exchange credentials or API secrets.','Do not provide bank, card, KYC, or identity documents.']},
      {type:'p',text:'Any request for such information should be treated as suspicious and reported to the project team.'},
    ],
    encryption:[
      {type:'p',text:'SafeCapitAI applies reasonable technical safeguards appropriate for a research and educational web application.'},
      {type:'p',text:'Security measures may include transport-layer encryption, hardened API endpoints, least-privilege access controls for operational logs, and routine dependency updates. These measures are designed to reduce risk, but no internet-based service or electronic storage method can be guaranteed to be completely secure.'},
      {type:'list',items:['Use HTTPS in deployed environments.','Restrict access to backend logs and infrastructure.','Keep frontend and backend dependencies updated.','Avoid collecting unnecessary personal or financial data.']},
    ],
    incidentResponse:[
      {type:'p',text:'Security incidents should be assessed, contained, and mitigated using a reasonable response process.'},
      {type:'p',text:'If the project team becomes aware of an incident that may affect user data, service integrity, or system availability, the team should investigate the scope and take reasonable steps to reduce harm. Where applicable law requires notification, affected users or relevant authorities should be informed within the required timeframe.'},
      {type:'list',items:['Identify and contain the issue.','Assess affected data, systems, and users.','Apply remediation and monitor for recurrence.','Communicate material issues where appropriate.']},
    ],
    vulnerability:[
      {type:'p',text:'Responsible vulnerability reporting helps improve the safety of the Service.'},
      {type:'p',text:'Users, testers, and contributors who discover a potential vulnerability should report it through the project repository or official contact channel instead of publicly exploiting or disclosing it. Reports should include clear reproduction steps, affected components, expected impact, and any relevant screenshots or logs.'},
      {type:'list',items:['Do not access data that does not belong to you.','Do not disrupt service availability.','Do not publish exploit details before the team has had a reasonable opportunity to respond.']},
    ],
    compliance:[
      {type:'p',text:'Security and compliance controls should remain aligned with the actual technical implementation.'},
      {type:'p',text:'SafeCapitAI should maintain clear documentation of what data is collected, which third-party services are used, and which operational safeguards are in place. Because the Service may use third-party services such as Binance, OpenAI, and hosting providers, their independent terms and security practices may also apply.'},
      {type:'list',items:['Keep legal wording consistent with the codebase.','Review data flows when adding new APIs, analytics, or model providers.','Maintain least-privilege access to logs and infrastructure.']},
    ],
    contact:[
      {type:'p',text:'Security questions should be directed to the SafeCapitAI project team through the official project channel.'},
      {type:'list',items:['Report suspected vulnerabilities.','Report unexpected data exposure.','Report suspicious requests for credentials.']},
      {type:'p',text:'Do not send passwords, API secrets, private keys, seed phrases, or financial-account information in security reports.'},
    ],
  },
};

// ─── SectionBody renderer ─────────────────────────────────────────────────────
function SectionBody({ policy, section }) {
  const raw = LEGAL_BODY[policy]?.[section];

  if (Array.isArray(raw) && raw.length > 0) {
    const multiBlock = raw.length > 1;
    const elements = [];
    let paraBuffer = [];
    let firstDone = false;

    const flushParas = () => {
      if (paraBuffer.length === 0) return;
      elements.push(
        <div key={`pg-${elements.length}`} className="flex flex-col gap-3.5">
          {paraBuffer.map((text, i) => (
            <p key={i} className="text-sm text-muted-foreground leading-relaxed">{text}</p>
          ))}
        </div>
      );
      paraBuffer = [];
    };

    for (let idx = 0; idx < raw.length; idx++) {
      const block = raw[idx];
      if (block?.type === 'p') {
        if (!firstDone && multiBlock) {
          elements.push(
            <div key={`sm-${idx}`} className="px-4 py-3.5 rounded-2xl border border-primary/20 bg-primary/5 text-foreground text-sm font-medium leading-relaxed">
              {block.text ?? ''}
            </div>
          );
        } else {
          paraBuffer.push(block.text ?? '');
        }
        firstDone = true;
      } else if (block?.type === 'list' && Array.isArray(block.items)) {
        flushParas();
        elements.push(
          <ul key={idx} className="flex flex-col gap-2 py-4 px-5 pl-9 rounded-2xl border border-border bg-muted/40 m-0">
            {block.items.map((item, i) => (
              <li key={i} className="text-sm text-muted-foreground leading-relaxed">{item}</li>
            ))}
          </ul>
        );
        firstDone = true;
      } else if (block?.type === 'h') {
        flushParas();
        elements.push(
          <h4 key={idx} className="text-sm font-semibold text-foreground mt-1">{block.text}</h4>
        );
        firstDone = true;
      } else {
        flushParas();
        elements.push(<p key={idx} className="text-sm text-muted-foreground leading-relaxed">{block?.text ?? ''}</p>);
        firstDone = true;
      }
    }
    flushParas();
    return <div className="flex flex-col gap-4">{elements}</div>;
  }

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-muted-foreground leading-relaxed">
        Content placeholder. The legal text body will be inserted by the compliance/content team.
      </p>
      <p className="text-sm text-muted-foreground leading-relaxed">
        Layout placeholder for section clauses, bullet points, and jurisdiction-specific notes.
      </p>
    </div>
  );
}

// ─── Page ─────────────────────────────────────────────────────────────────────
export default function LegalCenterPage() {
  const [view, setView]               = useState('index');
  const [activePolicy, setActivePolicy] = useState('terms');
  const sections = POLICY_SECTIONS[activePolicy] ?? [];
  const [activeSection, setActiveSection] = useState(sections[0] ?? '');

  const policies = useMemo(() =>
    POLICY_ORDER.map(id => ({ id, ...POLICY_META[id] })),
    []
  );

  useEffect(() => {
    if (view !== 'detail') return;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, [view, activePolicy]);

  const handleOpenPolicy = (id) => {
    setActivePolicy(id);
    setActiveSection(POLICY_SECTIONS[id]?.[0] ?? '');
    setView('detail');
  };

  const handleSelectPolicyTab = (id) => {
    setActivePolicy(id);
    setActiveSection(POLICY_SECTIONS[id]?.[0] ?? '');
  };

  const handleBack = () => setView('index');

  // ── Index view ───────────────────────────────────────────────────────────────
  if (view === 'index') {
    return (
      <div className="flex flex-col gap-5 min-h-screen">
        {/* Hero */}
        <section className="flex justify-between items-start gap-5 p-7 rounded-3xl border border-border bg-card/90 shadow-lg backdrop-blur-sm">
          <div>
            <p className="text-[11px] font-semibold tracking-widest uppercase text-primary mb-2.5">Trust & Compliance</p>
            <h1 className="text-4xl font-bold tracking-tight text-foreground mb-2.5" style={{letterSpacing:'-0.03em'}}>Terms & Legal Center</h1>
            <p className="text-sm text-muted-foreground leading-relaxed max-w-2xl">
              Professional legal information architecture for policies, terms, and compliance disclosures.
            </p>
          </div>
          <div className="flex flex-col gap-2.5 flex-shrink-0">
            <span className="border border-border/60 rounded-full text-xs font-medium text-muted-foreground bg-card/80 px-2.5 py-1.5 whitespace-nowrap">
              Effective Date: 30 April 2026
            </span>
            <span className="border border-border/60 rounded-full text-xs font-medium text-muted-foreground bg-card/80 px-2.5 py-1.5 whitespace-nowrap">
              Last Updated: 2 May 2026
            </span>
          </div>
        </section>

        {/* Policy card grid */}
        <section className="grid grid-cols-2 gap-4 flex-1">
          {policies.map(p => (
            <button
              key={p.id}
              type="button"
              onClick={() => handleOpenPolicy(p.id)}
              className="border border-border bg-card/80 rounded-2xl p-7 text-center cursor-pointer flex flex-col items-center justify-center gap-3 min-h-[140px] transition-all duration-150 hover:border-primary/40 hover:-translate-y-0.5 hover:shadow-md active:scale-[0.99] shadow-sm"
            >
              <span className="text-[11px] font-semibold tracking-widest uppercase text-muted-foreground">{p.updated}</span>
              <h3 className="text-2xl font-bold tracking-tight text-foreground" style={{letterSpacing:'-0.02em'}}>{p.title}</h3>
              <p className="text-sm text-muted-foreground leading-relaxed max-w-[80%]">{p.desc}</p>
            </button>
          ))}
        </section>
      </div>
    );
  }

  // ── Detail view ──────────────────────────────────────────────────────────────
  const policy = policies.find(x => x.id === activePolicy);

  return (
    <div className="flex flex-col gap-5 min-h-screen">
      {/* Back button */}
      <div className="flex">
        <button
          type="button"
          onClick={handleBack}
          className="border border-border/80 bg-card/80 text-muted-foreground text-xs font-semibold px-3.5 py-2 rounded-full cursor-pointer transition-all hover:bg-card hover:text-foreground hover:border-border hover:-translate-x-0.5"
        >
          Back to Legal Center
        </button>
      </div>

      {/* Detail hero */}
      <section className="rounded-3xl border border-border bg-card/90 shadow-lg backdrop-blur-sm px-7 py-6">
        <p className="text-[11px] font-semibold tracking-widest uppercase text-primary mb-2">Trust & Compliance</p>
        <h1 className="text-4xl font-bold tracking-tight text-foreground mb-2.5" style={{letterSpacing:'-0.03em'}}>{policy?.title}</h1>
        <p className="text-sm text-muted-foreground leading-relaxed mb-3.5">{policy?.desc}</p>
        <div className="flex gap-2 flex-wrap">
          <span className="border border-border/60 rounded-full text-xs font-medium text-muted-foreground bg-card/80 px-2.5 py-1.5">Effective Date: 30 April 2026</span>
          <span className="border border-border/60 rounded-full text-xs font-medium text-muted-foreground bg-card/80 px-2.5 py-1.5">{policy?.updated}</span>
        </div>
      </section>

      {/* Policy tabs */}
      <nav
        className="grid gap-1 p-2 rounded-2xl border border-border bg-muted/60 backdrop-blur-sm"
        style={{gridTemplateColumns:`repeat(${POLICY_ORDER.length}, minmax(0, 1fr))`}}
        aria-label="Switch policy"
      >
        {policies.map(p => (
          <button
            key={p.id}
            type="button"
            onClick={() => handleSelectPolicyTab(p.id)}
            className={cn(
              'border text-xs font-bold px-2 py-2.5 rounded-xl cursor-pointer whitespace-nowrap text-ellipsis overflow-hidden transition-all duration-200',
              activePolicy === p.id
                ? 'bg-card border-border text-foreground shadow-md scale-[1.04]'
                : 'border-transparent bg-transparent text-muted-foreground hover:bg-card/50 hover:text-foreground hover:scale-[1.02]'
            )}
          >
            {p.title}
          </button>
        ))}
      </nav>

      {/* Sidebar + Content shell */}
      <section className="grid gap-4 items-start" style={{gridTemplateColumns:'240px 1fr'}}>
        {/* Sidebar */}
        <aside
          className="flex flex-col gap-1 border border-border rounded-2xl bg-card/90 shadow-sm backdrop-blur-sm p-2.5 sticky top-4"
          aria-label="Section navigation"
        >
          {sections.map(k => (
            <button
              key={`${activePolicy}-${k}`}
              type="button"
              onClick={() => setActiveSection(k)}
              className={cn(
                'border text-left text-sm font-semibold px-3 py-2.5 rounded-xl cursor-pointer transition-all duration-200',
                activeSection === k
                  ? 'bg-card border-border text-foreground shadow-sm'
                  : 'border-transparent bg-transparent text-muted-foreground hover:bg-muted/40 hover:text-foreground hover:translate-x-0.5'
              )}
            >
              {TOC_LABELS[k] ?? k}
            </button>
          ))}
        </aside>

        {/* Content */}
        <article className="border border-border rounded-2xl bg-card/90 shadow-md backdrop-blur-sm p-5 min-h-[60vh]">
          {/* Content head */}
          <div className="flex justify-between gap-3 border-b border-border/40 pb-3.5 mb-3.5">
            <h2 className="text-xl font-semibold tracking-tight text-foreground m-0" style={{letterSpacing:'-0.02em'}}>
              {TOC_LABELS[activeSection] ?? activeSection}
            </h2>
            <div className="flex gap-2 flex-wrap">
              <button
                type="button"
                onClick={() => window.print()}
                className="border border-border/60 rounded-full bg-card/70 text-muted-foreground text-xs font-medium px-3 py-1.5 transition-all hover:border-primary/40 hover:bg-primary/5 hover:text-primary"
              >
                Print
              </button>
              <button
                type="button"
                onClick={() => sections.includes('contact') && setActiveSection('contact')}
                className="border border-border/60 rounded-full bg-card/70 text-muted-foreground text-xs font-medium px-3 py-1.5 transition-all hover:border-primary/40 hover:bg-primary/5 hover:text-primary"
              >
                Contact Project Team
              </button>
            </div>
          </div>

          {/* Policy notice */}
          {POLICY_NOTICES[activePolicy] && (
            <div className="mb-4 px-4 py-3.5 rounded-2xl border border-primary/20 bg-primary/5 text-foreground/80 text-sm font-medium leading-relaxed">
              {POLICY_NOTICES[activePolicy]}
            </div>
          )}

          {/* Section body */}
          <div className="flex flex-col gap-4">
            <SectionBody policy={activePolicy} section={activeSection} />
          </div>

          {/* Footer note */}
          <p className="mt-6 pt-4 border-t border-border/30 text-muted-foreground/60 text-xs leading-relaxed italic">
            This page is provided for transparency and project documentation purposes only. It should not be interpreted as legal advice.
          </p>
        </article>
      </section>
    </div>
  );
}
