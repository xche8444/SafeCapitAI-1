/*
  Financial Ontology Layer Demo
  ------------------------------------------------------------
  A small, dependency-free demo showing the core idea:
  user language -> typed ontology objects -> validation -> evidence pack -> answer.
*/

const objectById = new Map(DEMO_DATA.objects.map((obj) => [obj.id, obj]));
const statementsByCompany = new Map(DEMO_DATA.financial_statements.map((stmt) => [stmt.company_id, stmt]));
const observationsByTarget = groupBy(DEMO_DATA.observations, "target_id");
const featuresByTarget = groupBy(DEMO_DATA.feature_snapshots, "target_id");
const modelRunsByTarget = groupBy(DEMO_DATA.model_runs, "target_id");
const signalsByTarget = groupBy(DEMO_DATA.signals, "target_id");

const PRIMARY_TYPES = new Set(["Equity", "Company", "CryptoAsset", "CryptoTradingPair", "FXPair", "FuturesContract"]);
const UTILITY_TYPES = new Set(["Currency", "Commodity", "CentralBank", "ExchangeVenue"]);
const BALANCE_ATTRS = new Set(["balance_sheet_strength", "balance_sheet_risk", "cash", "debt", "current_ratio", "leverage", "statement_freshness"]);

function groupBy(arr, key) {
  return arr.reduce((acc, item) => {
    const value = item[key];
    if (!acc.has(value)) acc.set(value, []);
    acc.get(value).push(item);
    return acc;
  }, new Map());
}

function escapeRegex(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function aliasMatch(query, alias) {
  const normalizedQuery = query.toLowerCase();
  const normalizedAlias = alias.toLowerCase();
  const regex = new RegExp(`(^|[^a-z0-9])${escapeRegex(normalizedAlias)}($|[^a-z0-9])`, "i");
  const match = normalizedQuery.match(regex);
  if (!match) return null;
  const start = match.index + match[1].length;
  return { alias, start, end: start + normalizedAlias.length, length: normalizedAlias.length };
}

function linksContainId(obj, id) {
  const links = obj.links || {};
  return JSON.stringify(links).includes(id);
}

function resolveEntities(query) {
  const candidates = [];
  for (const obj of DEMO_DATA.objects) {
    const aliases = [obj.name, obj.ticker, obj.symbol, obj.code, ...(obj.aliases || [])].filter(Boolean);
    let best = null;
    for (const alias of aliases) {
      const match = aliasMatch(query, alias);
      if (match && (!best || match.length > best.length)) best = match;
    }
    if (best) candidates.push({ ...obj, match: best });
  }

  // Prefer actual financial objects over utility nodes unless the query only names a utility object.
  let selected = candidates.filter((obj) => PRIMARY_TYPES.has(obj.type));
  if (!selected.length) selected = candidates;

  // If an equity is named, do not also select the linked issuer merely because its name appears.
  selected = selected.filter((obj) => {
    if (obj.type !== "Company") return true;
    return !selected.some((other) => other.type === "Equity" && other.links?.issued_by === obj.id && other.match.length >= obj.match.length);
  });

  // If a pair/future references utility nodes, do not show duplicate Currency/Commodity nodes as resolved objects.
  selected = selected.filter((obj) => {
    if (!UTILITY_TYPES.has(obj.type)) return true;
    return !selected.some((other) => other.id !== obj.id && linksContainId(other, obj.id));
  });

  // If BTC/USD is explicitly named, keep the pair rather than the base BTC object unless BTC is separately mentioned.
  selected = selected.filter((obj) => {
    if (obj.type !== "CryptoAsset") return true;
    return !selected.some((other) => other.type === "CryptoTradingPair" && other.links?.base === obj.id && other.match.length > obj.match.length);
  });

  // Sort by first occurrence, then longest alias.
  selected.sort((a, b) => a.match.start - b.match.start || b.match.length - a.match.length);
  return selected;
}

function parseQuery(query) {
  const q = query.toLowerCase();
  const entities = resolveEntities(query);
  let intent = "answer_question";
  if (q.includes("compare")) intent = "compare_assets";
  else if (q.includes("why") || q.includes("risky") || q.includes("risk")) intent = "explain_risk";
  else if (q.includes("strong") || q.includes("strength")) intent = "assess_strength";

  let requestedAttributes = [];
  if (q.includes("balance") || q.includes("financially") || q.includes("financial strength")) {
    if (q.includes("risk")) requestedAttributes.push("balance_sheet_risk");
    else requestedAttributes.push("balance_sheet_strength");
  }
  if (q.includes("cash")) requestedAttributes.push("cash");
  if (q.includes("debt")) requestedAttributes.push("debt");
  if (q.includes("model") || q.includes("signal")) requestedAttributes.push("model_signal");

  if (!requestedAttributes.length && intent === "compare_assets") {
    requestedAttributes = ["volatility", "liquidity_risk", "model_signal"];
  }
  if (!requestedAttributes.length && intent === "explain_risk") {
    requestedAttributes = ["volatility", "liquidity_risk", "news_sentiment", "model_signal"];
  }
  if (!requestedAttributes.length && intent === "assess_strength") {
    requestedAttributes = ["balance_sheet_strength"];
  }
  if (!requestedAttributes.length) requestedAttributes = ["model_signal"];

  requestedAttributes = [...new Set(requestedAttributes)];
  const objectRequests = entities.map((entity) => ({
    object: entity,
    attributes: expandAttributesForObject(entity, requestedAttributes, intent),
  }));

  return { intent, entities, requestedAttributes, objectRequests };
}

function expandAttributesForObject(obj, requestedAttributes, intent) {
  const attrs = new Set(requestedAttributes);
  const balanceFocused = requestedAttributes.some((attr) => BALANCE_ATTRS.has(attr));

  // A query like "compare Toyota and Tesla balance sheets" should stay on the
  // Company/FinancialStatement path instead of asking Company for market volatility.
  if (balanceFocused && (obj.type === "Company" || obj.type === "Equity")) {
    attrs.add("balance_sheet_strength");
    attrs.add("cash");
    attrs.add("debt");
    attrs.add("current_ratio");
    attrs.add("leverage");
    return [...attrs];
  }

  if (intent === "compare_assets" || intent === "explain_risk") {
    if (obj.type === "Equity" || obj.type === "Company") {
      attrs.add("balance_sheet_strength");
      attrs.add("news_sentiment");
      attrs.add("volatility");
      attrs.add("liquidity_risk");
    }
    if (obj.type === "CryptoAsset" || obj.type === "CryptoTradingPair") {
      attrs.add("funding_stress");
      attrs.add("whale_flow");
      attrs.add("news_sentiment");
      attrs.add("volatility");
      attrs.add("liquidity_risk");
    }
    if (obj.type === "FXPair") {
      attrs.add("central_bank_event_risk");
      attrs.add("carry");
      attrs.add("volatility");
      attrs.add("liquidity_risk");
    }
    if (obj.type === "FuturesContract") {
      attrs.add("roll_yield");
      attrs.add("delivery_risk");
      attrs.add("volatility");
      attrs.add("liquidity_risk");
    }
  }

  return [...attrs];
}

function validateRequests(parsed) {
  const problems = [];
  const checks = [];
  for (const request of parsed.objectRequests) {
    for (const attr of request.attributes) {
      const check = validateAttribute(request.object, attr);
      checks.push(check);
      if (!check.valid) problems.push(check);
    }
  }
  if (!parsed.entities.length) {
    problems.push({ valid: false, object: null, attribute: "entity", reason: "No known ontology object was resolved from the query." });
  }
  return { valid: problems.length === 0, checks, problems };
}

function validateAttribute(obj, attr) {
  const validAttrs = DEMO_DATA.valid_attributes_by_type[obj.type] || [];
  if (validAttrs.includes(attr)) {
    let route = obj.id;
    let linkTraversal = [];
    if (obj.type === "Equity" && BALANCE_ATTRS.has(attr)) {
      route = obj.links?.issued_by;
      linkTraversal = [`${obj.id} --issued_by--> ${route}`];
    }
    return { valid: true, object_id: obj.id, object_name: displayName(obj), object_type: obj.type, attribute: attr, route_to: route, linkTraversal };
  }
  return {
    valid: false,
    object_id: obj.id,
    object_name: displayName(obj),
    object_type: obj.type,
    attribute: attr,
    reason: `${attr} is not a valid attribute for ${obj.type}.`,
    alternatives: DEMO_DATA.valid_attributes_by_type[obj.type] || [],
  };
}

function buildQueryPlan(parsed, validation) {
  const routes = new Set();
  const evidenceNeeds = new Set();

  for (const request of parsed.objectRequests) {
    const obj = request.object;
    if (request.attributes.some((attr) => ["volatility", "liquidity_risk", "price", "spread"].includes(attr))) {
      routes.add("MarketObservation store");
      evidenceNeeds.add("recent price, volatility, liquidity facts");
    }
    if (request.attributes.some((attr) => ["news_sentiment"].includes(attr))) {
      routes.add("News/Social sentiment store");
      evidenceNeeds.add("sentiment observations and top event labels");
    }
    if (request.attributes.some((attr) => ["funding_stress", "whale_flow"].includes(attr))) {
      routes.add("Crypto derivatives + on-chain stores");
      evidenceNeeds.add("funding, liquidations, whale-flow observations");
    }
    if (request.attributes.some((attr) => ["central_bank_event_risk", "carry", "rate_differential"].includes(attr))) {
      routes.add("Macro calendar + FX observations");
      evidenceNeeds.add("central-bank event risk and rate differential");
    }
    if (request.attributes.some((attr) => ["roll_yield", "delivery_risk", "margin_risk"].includes(attr))) {
      routes.add("Futures curve + contract observations");
      evidenceNeeds.add("roll yield, expiry, delivery, liquidity facts");
    }
    if (request.attributes.some((attr) => BALANCE_ATTRS.has(attr)) || obj.type === "Company") {
      routes.add("Company filings / FinancialStatement store");
      evidenceNeeds.add("company-linked balance-sheet facts and data-quality flags");
    }
    if (request.attributes.some((attr) => ["model_signal", "balance_sheet_strength", "balance_sheet_risk"].includes(attr))) {
      routes.add("FeatureSnapshot + ModelRun + Signal stores");
      evidenceNeeds.add("model run, confidence, drivers, lineage");
    }
  }

  if (!validation.valid) routes.add("Validation/correction response");
  return {
    intent: parsed.intent,
    routes: [...routes],
    evidence_needs: [...evidenceNeeds],
    validation_required: true,
  };
}

function associatedIdsForObject(obj) {
  const ids = new Set([obj.id]);
  if (obj.type === "CryptoAsset") {
    for (const candidate of DEMO_DATA.objects) {
      if (candidate.type === "CryptoTradingPair" && candidate.links?.base === obj.id) ids.add(candidate.id);
    }
  }
  if (obj.type === "Equity") {
    if (obj.links?.issued_by) ids.add(obj.links.issued_by);
    if (obj.links?.depositary_receipt_of) ids.add(obj.links.depositary_receipt_of);
  }
  if (obj.type === "Company") {
    for (const candidate of DEMO_DATA.objects) {
      if (candidate.type === "Equity" && candidate.links?.issued_by === obj.id) ids.add(candidate.id);
    }
  }
  if (obj.type === "FXPair") {
    if (obj.links?.base) ids.add(obj.links.base);
    if (obj.links?.quote) ids.add(obj.links.quote);
    for (const cb of obj.links?.central_banks || []) ids.add(cb);
  }
  if (obj.type === "FuturesContract" && obj.links?.underlying) ids.add(obj.links.underlying);
  return ids;
}

function getCompanyForObject(obj) {
  if (!obj) return null;
  if (obj.type === "Company") return obj;
  if (obj.type === "Equity" && obj.links?.issued_by) return objectById.get(obj.links.issued_by);
  return null;
}

function getStatementForObject(obj) {
  const company = getCompanyForObject(obj);
  if (!company) return null;
  return statementsByCompany.get(company.id) || null;
}

function ratiosFromStatement(statement) {
  if (!statement) return null;
  const l = statement.line_items;
  const currentRatio = l.current_liabilities ? l.current_assets / l.current_liabilities : null;
  const debtToEquity = l.shareholders_equity ? l.total_debt / l.shareholders_equity : null;
  const cashToDebt = l.total_debt ? l.cash_and_short_term_investments / l.total_debt : null;
  return {
    current_ratio: round(currentRatio, 2),
    debt_to_equity: round(debtToEquity, 2),
    cash_to_debt: round(cashToDebt, 2),
  };
}

function findObservationsForObject(obj) {
  const ids = associatedIdsForObject(obj);
  const observations = [];
  for (const id of ids) {
    observations.push(...(observationsByTarget.get(id) || []));
  }
  return observations;
}

function findFeatureSnapshotsForObject(obj) {
  const ids = associatedIdsForObject(obj);
  const features = [];
  for (const id of ids) {
    features.push(...(featuresByTarget.get(id) || []));
  }
  return features;
}

function findModelRunsForObject(obj) {
  const ids = associatedIdsForObject(obj);
  const company = getCompanyForObject(obj);
  if (company) ids.add(company.id);
  const runs = [];
  for (const id of ids) {
    runs.push(...(modelRunsByTarget.get(id) || []));
  }
  return uniqueBy(runs, "id");
}

function findSignalForObject(obj) {
  const ids = associatedIdsForObject(obj);
  const company = getCompanyForObject(obj);
  if (company) ids.add(company.id);
  for (const id of ids) {
    const signal = signalsByTarget.get(id)?.[0];
    if (signal) return signal;
  }
  // Companies usually have strength model runs rather than a trade signal. Convert strength into illustrative risk.
  const strengthRun = findModelRunsForObject(obj).find((run) => run.target_attribute === "balance_sheet_strength");
  if (strengthRun) {
    return {
      id: `derived_${strengthRun.id}`,
      target_id: strengthRun.target_id,
      risk_score: Math.round((1 - strengthRun.prediction) * 100),
      confidence: Math.round(strengthRun.confidence * 100),
      action: strengthRun.prediction >= 0.7 ? "Strong balance sheet" : strengthRun.prediction >= 0.6 ? "Moderate balance sheet" : "Review financial strength",
      drivers: [strengthRun.explanation],
      model_run_ids: [strengthRun.id],
      derived: true,
    };
  }
  return null;
}

function uniqueBy(arr, key) {
  const seen = new Set();
  return arr.filter((item) => {
    if (seen.has(item[key])) return false;
    seen.add(item[key]);
    return true;
  });
}

function buildEvidencePack(query, parsed, validation, plan) {
  const evidence = parsed.entities.map((entity) => {
    const observations = findObservationsForObject(entity);
    const features = findFeatureSnapshotsForObject(entity);
    const modelRuns = findModelRunsForObject(entity);
    const signal = findSignalForObject(entity);
    const statement = getStatementForObject(entity);
    const company = getCompanyForObject(entity);
    const linkPaths = describeLinks(entity);
    const facts = summarizeFacts(entity, observations, statement, modelRuns, signal);
    return {
      entity: {
        id: entity.id,
        type: entity.type,
        name: displayName(entity),
        matched_text: entity.match?.alias,
      },
      company: company ? { id: company.id, name: company.name } : null,
      link_paths: linkPaths,
      facts,
      observations: observations.map(minObservation),
      financial_statement: statement ? minStatement(statement) : null,
      feature_snapshots: features.map((fs) => ({ id: fs.id, as_of: fs.as_of, lineage: fs.lineage })),
      model_runs: modelRuns.map((run) => ({ id: run.id, model: run.model, target_attribute: run.target_attribute, prediction: run.prediction, confidence: run.confidence, explanation: run.explanation })),
      signal: signal ? { id: signal.id, risk_score: signal.risk_score, confidence: signal.confidence, action: signal.action, drivers: signal.drivers } : null,
    };
  });

  return {
    query,
    parsed: {
      intent: parsed.intent,
      requested_attributes: parsed.requestedAttributes,
      resolved_entities: parsed.entities.map((entity) => ({ id: entity.id, type: entity.type, name: displayName(entity), matched: entity.match?.alias })),
    },
    validation: {
      valid: validation.valid,
      problems: validation.problems.map((problem) => ({ object: problem.object_name || null, type: problem.object_type || null, attribute: problem.attribute, reason: problem.reason, alternatives: problem.alternatives?.slice(0, 6) })),
    },
    query_plan: plan,
    evidence,
  };
}

function describeLinks(obj) {
  const paths = [];
  if (obj.type === "Equity") {
    const company = objectById.get(obj.links?.issued_by);
    if (company) paths.push(`${displayName(obj)} --issued_by--> ${company.name}`);
    if (obj.links?.depositary_receipt_of) {
      const underlying = objectById.get(obj.links.depositary_receipt_of);
      if (underlying) paths.push(`${displayName(obj)} --depositary_receipt_of--> ${displayName(underlying)}`);
    }
  }
  if (obj.type === "CryptoAsset") {
    const pairs = DEMO_DATA.objects.filter((candidate) => candidate.type === "CryptoTradingPair" && candidate.links?.base === obj.id);
    for (const pair of pairs) paths.push(`${displayName(obj)} --trades_as--> ${displayName(pair)}`);
  }
  if (obj.type === "FXPair") {
    const base = objectById.get(obj.links?.base);
    const quote = objectById.get(obj.links?.quote);
    if (base && quote) paths.push(`${displayName(obj)} --base/quote--> ${base.code}/${quote.code}`);
    for (const cbId of obj.links?.central_banks || []) {
      const cb = objectById.get(cbId);
      if (cb) paths.push(`${displayName(obj)} --affected_by--> ${cb.name}`);
    }
  }
  if (obj.type === "FuturesContract") {
    const underlying = objectById.get(obj.links?.underlying);
    if (underlying) paths.push(`${displayName(obj)} --underlying--> ${underlying.name}`);
  }
  if (obj.type === "Company") paths.push(`${obj.name} --owns_reporting_facts--> FinancialStatement`);
  return paths;
}

function minObservation(obs) {
  return { id: obs.id, type: obs.type, source: obs.source, timestamp: obs.timestamp, fields: obs.fields };
}

function minStatement(statement) {
  return {
    id: statement.id,
    period: statement.period,
    filing_date: statement.filing_date,
    currency: statement.currency,
    unit: statement.unit,
    accounting_standard: statement.accounting_standard,
    quality: statement.quality,
    ratios: ratiosFromStatement(statement),
    line_items: statement.line_items,
  };
}

function summarizeFacts(obj, observations, statement, modelRuns, signal) {
  const facts = [];
  for (const obs of observations) {
    const f = obs.fields;
    if (f.volatility_24h_pct !== undefined) facts.push(`24h volatility: ${f.volatility_24h_pct}%`);
    if (f.liquidity_score !== undefined) facts.push(`liquidity score: ${f.liquidity_score}`);
    if (f.news_sentiment !== undefined) facts.push(`news/social sentiment: ${f.news_sentiment}`);
    if (f.funding_stress_score !== undefined) facts.push(`funding stress: ${f.funding_stress_score}`);
    if (f.exchange_inflow_btc !== undefined) facts.push(`exchange inflow: ${f.exchange_inflow_btc.toLocaleString()} BTC`);
    if (f.central_bank_event_risk !== undefined) facts.push(`central-bank event risk: ${f.central_bank_event_risk}`);
    if (f.roll_yield_pct !== undefined) facts.push(`roll yield: ${f.roll_yield_pct}%`);
    if (f.delivery_risk_score !== undefined) facts.push(`delivery risk: ${f.delivery_risk_score}`);
  }
  if (statement) {
    const ratios = ratiosFromStatement(statement);
    facts.push(`balance sheet period: ${statement.period}`);
    facts.push(`current ratio: ${ratios.current_ratio}`);
    facts.push(`debt/equity: ${ratios.debt_to_equity}`);
    facts.push(`statement mapping confidence: ${statement.quality.mapping_confidence}`);
  }
  for (const run of modelRuns) facts.push(`${run.model}: ${run.target_attribute}=${formatPrediction(run)}`);
  if (signal) facts.push(`signal risk score: ${signal.risk_score}/100; action: ${signal.action}`);
  return [...new Set(facts)].slice(0, 12);
}

function formatPrediction(run) {
  if (run.unit === "0_to_1") return `${Math.round(run.prediction * 100)}% confidence=${Math.round(run.confidence * 100)}%`;
  if (run.unit === "decimal_return") return `${round(run.prediction * 100, 2)}% confidence=${Math.round(run.confidence * 100)}%`;
  return `${run.prediction} confidence=${Math.round(run.confidence * 100)}%`;
}

function generateAnswer(pack) {
  const { parsed, validation, evidence } = pack;
  if (!validation.valid) {
    const problem = validation.problems[0];
    const alternatives = problem.alternatives?.slice(0, 5).map((attr) => attr.replaceAll("_", " ")).join(", ");
    const name = problem.object || "that object";
    if (problem.type === "FXPair" && problem.attribute.includes("balance_sheet")) {
      return `${name} is an FX pair, so it does not have a balance sheet. The ontology layer rejects the request before the app invents a fake filing. Useful FX alternatives are central-bank event risk, rate differential, carry, volatility, liquidity, and model signal.`;
    }
    return `${name} cannot answer '${problem.attribute}' because ${problem.reason || "the request did not validate"}. Try one of these valid attributes instead: ${alternatives || "a supported attribute for that object type"}.`;
  }

  if (parsed.intent === "compare_assets") {
    const rows = evidence.map((item) => {
      const signal = item.signal;
      const risk = signal ? `${signal.risk_score}/100` : "n/a";
      const drivers = signal?.drivers?.slice(0, 2).join("; ") || item.facts.slice(0, 2).join("; ");
      return `${item.entity.name}: risk ${risk}; ${drivers}`;
    });
    return `The ontology resolves each phrase to a typed object first, then fetches only valid facts for that type. ${rows.join(" | ")}`;
  }

  if (parsed.intent === "assess_strength" || parsed.requested_attributes.some((attr) => attr.includes("balance_sheet"))) {
    const item = evidence[0];
    const statement = item.financial_statement;
    const ratios = statement?.ratios;
    const signal = item.signal;
    if (item.entity.type === "Equity" && item.link_paths.some((p) => p.includes("depositary_receipt_of"))) {
      return `${item.entity.name} is a listing/ADR, not the reporting company. The ontology follows the links to ${item.company.name}, then reads the company balance sheet. Current ratio is ${ratios.current_ratio}, debt/equity is ${ratios.debt_to_equity}, mapping confidence is ${statement.quality.mapping_confidence}, and the derived risk score is ${signal.risk_score}/100. Recommendation: ${signal.action}.`;
    }
    return `${item.company?.name || item.entity.name} has a current ratio of ${ratios.current_ratio}, debt/equity of ${ratios.debt_to_equity}, and cash/debt of ${ratios.cash_to_debt} in ${statement.period}. The model signal says: ${signal.action} with confidence ${signal.confidence}%.`;
  }

  if (evidence.length === 1 && evidence[0].entity.id === "crypto_btc") {
    const item = evidence[0];
    const signal = item.signal;
    return `BTC is flagged as high risk today: ${signal.risk_score}/100 risk with ${signal.confidence}% confidence. Main drivers are ${signal.drivers.join(", ")}. The key ontology path is BTC -> BTC/USD market observations, BTC -> derivatives/on-chain observations, and BTC -> model runs -> signal, so the answer is grounded in linked facts rather than a raw symbol string.`;
  }

  const item = evidence[0];
  const signal = item.signal;
  return `${item.entity.name} resolves to ${item.entity.type}. ${signal ? `Current signal: ${signal.action}, risk ${signal.risk_score}/100.` : "No signal is available in the mock data."} Evidence facts: ${item.facts.slice(0, 5).join("; ")}.`;
}

function displayName(obj) {
  return obj.ticker ? `${obj.ticker} (${obj.name})` : obj.symbol ? `${obj.symbol} (${obj.name})` : obj.code ? `${obj.code} (${obj.name})` : obj.name;
}

function round(value, places = 2) {
  if (value === null || value === undefined || Number.isNaN(value)) return null;
  return Math.round(value * Math.pow(10, places)) / Math.pow(10, places);
}

function runDemo(query) {
  const parsed = parseQuery(query);
  const validation = validateRequests(parsed);
  const plan = buildQueryPlan(parsed, validation);
  const pack = buildEvidencePack(query, parsed, validation, plan);
  const answer = generateAnswer(pack);
  renderEverything(pack, answer);
}

function renderEverything(pack, answer) {
  renderExtraction(pack);
  renderValidation(pack.validation, pack.query_plan);
  renderEvidence(pack.evidence);
  renderAnswer(answer);
  renderOntologyGraph(pack.parsed.resolved_entities.map((entity) => entity.id));
  renderRiskChart(pack.evidence);
  renderBalanceChart(pack.evidence);
  renderModelTable(pack.evidence);
  renderEvidenceJson(pack);
}

function renderExamples() {
  const container = document.getElementById("examples");
  container.innerHTML = "";
  for (const example of DEMO_DATA.example_queries) {
    const button = document.createElement("button");
    button.className = "example";
    button.textContent = example;
    button.addEventListener("click", () => {
      document.getElementById("query").value = example;
      runDemo(example);
    });
    container.appendChild(button);
  }
}

function renderExtraction(pack) {
  const el = document.getElementById("extraction");
  const entities = pack.parsed.resolved_entities;
  el.innerHTML = `
    <div class="kpi-row">
      <div class="kpi"><span class="small">Intent</span><span class="value">${label(pack.parsed.intent)}</span></div>
      <div class="kpi"><span class="small">Objects</span><span class="value">${entities.length}</span></div>
      <div class="kpi"><span class="small">Attributes</span><span class="value">${pack.parsed.requested_attributes.length}</span></div>
    </div>
    <div class="hr"></div>
    <div class="entity-list">
      ${entities.length ? entities.map((entity) => `
        <div class="entity-row">
          <strong>${entity.name}</strong>
          <span class="badge">${entity.type}</span>
          <span class="small"> matched <code>${entity.matched}</code> → <code>${entity.id}</code></span>
        </div>`).join("") : `<div class="empty">No ontology object resolved. Try BTC, AAPL, EUR/USD, gold futures, Toyota, or Tesla.</div>`}
    </div>`;
}

function renderValidation(validation, plan) {
  const el = document.getElementById("validation");
  const status = validation.valid
    ? `<span class="badge good">Valid ontology request</span>`
    : `<span class="badge bad">Rejected by ontology validation</span>`;
  const problems = validation.problems.length ? `
    <div class="hr"></div>
    <div class="answer-list">
      ${validation.problems.map((p) => `
        <div class="answer-row">
          <strong>${p.object || "Request"}</strong>
          <div class="small"><code>${p.attribute}</code> — ${p.reason || "not valid"}</div>
          ${p.alternatives ? `<div class="small">Valid alternatives: ${p.alternatives.slice(0, 6).map((a) => `<code>${a}</code>`).join(" ")}</div>` : ""}
        </div>`).join("")}
    </div>` : "";

  el.innerHTML = `
    ${status}
    <div class="hr"></div>
    <h3>Query plan</h3>
    <div class="entity-list">
      ${plan.routes.map((route) => `<div class="entity-row"><strong>${route}</strong></div>`).join("")}
    </div>
    ${problems}`;
}

function renderEvidence(evidence) {
  const el = document.getElementById("evidence");
  if (!evidence.length) {
    el.innerHTML = `<div class="empty">No evidence pack yet.</div>`;
    return;
  }
  el.innerHTML = `<div class="evidence-list">
    ${evidence.map((item) => `
      <div class="evidence-row">
        <div class="chart-title">
          <strong>${item.entity.name}</strong>
          <span class="badge">${item.entity.type}</span>
        </div>
        ${item.link_paths.length ? `<div class="small">${item.link_paths.map((p) => `<code>${p}</code>`).join("<br>")}</div>` : ""}
        <ul class="small">
          ${item.facts.slice(0, 8).map((fact) => `<li>${fact}</li>`).join("")}
        </ul>
      </div>`).join("")}
  </div>`;
}

function renderAnswer(answer) {
  document.getElementById("answer").innerHTML = `<p>${answer}</p>`;
}

function label(value) {
  return value.replaceAll("_", " ").replace(/\b\w/g, (m) => m.toUpperCase());
}

function renderOntologyGraph(highlightIds) {
  const highlight = new Set(highlightIds);
  const selected = highlightIds.map((id) => objectById.get(id)).filter(Boolean);
  for (const obj of selected) {
    for (const id of associatedIdsForObject(obj)) highlight.add(id);
    const company = getCompanyForObject(obj);
    if (company) highlight.add(company.id);
  }

  const nodes = [
    { id: "crypto_btc", label: "BTC", type: "CryptoAsset", x: 90, y: 70 },
    { id: "pair_btcusd", label: "BTC/USD", type: "Pair", x: 250, y: 70 },
    { id: "comp_apple", label: "Apple Inc.", type: "Company", x: 90, y: 205 },
    { id: "eq_aapl", label: "AAPL", type: "Equity", x: 250, y: 205 },
    { id: "comp_toyota", label: "Toyota", type: "Company", x: 90, y: 340 },
    { id: "eq_tm_adr", label: "TM ADR", type: "ADR", x: 250, y: 340 },
    { id: "comp_tesla", label: "Tesla", type: "Company", x: 90, y: 475 },
    { id: "eq_tsla", label: "TSLA", type: "Equity", x: 250, y: 475 },
    { id: "fx_eurusd", label: "EUR/USD", type: "FXPair", x: 520, y: 105 },
    { id: "cb_ecb", label: "ECB", type: "CentralBank", x: 700, y: 55 },
    { id: "cb_fed", label: "Fed", type: "CentralBank", x: 700, y: 155 },
    { id: "future_gold_front", label: "Gold future", type: "Future", x: 520, y: 305 },
    { id: "commodity_gold", label: "Gold", type: "Commodity", x: 700, y: 305 },
    { id: "obs", label: "Observations", type: "Data", x: 930, y: 150 },
    { id: "bs", label: "Balance Sheet", type: "Statement", x: 930, y: 340 },
    { id: "signal", label: "Model Runs / Signal", type: "Signal", x: 930, y: 475 },
  ];
  const edges = [
    ["crypto_btc", "pair_btcusd", "trades_as"], ["pair_btcusd", "obs", "has market obs"], ["crypto_btc", "signal", "has model runs"],
    ["eq_aapl", "comp_apple", "issued_by"], ["comp_apple", "bs", "owns"], ["eq_aapl", "obs", "has market obs"], ["comp_apple", "signal", "strength model"],
    ["eq_tm_adr", "comp_toyota", "issued_by"], ["comp_toyota", "bs", "owns"], ["comp_toyota", "signal", "strength model"],
    ["eq_tsla", "comp_tesla", "issued_by"], ["comp_tesla", "bs", "owns"], ["comp_tesla", "signal", "strength model"],
    ["fx_eurusd", "cb_ecb", "affected_by"], ["fx_eurusd", "cb_fed", "affected_by"], ["fx_eurusd", "obs", "macro + market"], ["fx_eurusd", "signal", "macro model"],
    ["future_gold_front", "commodity_gold", "underlying"], ["future_gold_front", "obs", "curve obs"], ["future_gold_front", "signal", "curve model"],
  ];
  const nodeMap = new Map(nodes.map((n) => [n.id, n]));
  const edgeMarkup = edges.map(([source, target, text]) => {
    const s = nodeMap.get(source);
    const t = nodeMap.get(target);
    const isHot = highlight.has(source) || highlight.has(target);
    const midX = (s.x + t.x) / 2;
    const midY = (s.y + t.y) / 2;
    return `
      <line x1="${s.x}" y1="${s.y}" x2="${t.x}" y2="${t.y}" stroke="${isHot ? "#215cff" : "#ccd6e2"}" stroke-width="${isHot ? 3 : 1.5}" />
      <text x="${midX}" y="${midY - 5}" text-anchor="middle" font-size="11" fill="#657184">${text}</text>`;
  }).join("");
  const nodeMarkup = nodes.map((node) => {
    const hot = highlight.has(node.id);
    return `
      <g>
        <rect x="${node.x - 63}" y="${node.y - 24}" width="126" height="48" rx="12" fill="${hot ? "#e9efff" : "#ffffff"}" stroke="${hot ? "#215cff" : "#d9e2ec"}" stroke-width="${hot ? 3 : 1.4}" />
        <text x="${node.x}" y="${node.y - 2}" text-anchor="middle" font-weight="800" font-size="13" fill="#172033">${node.label}</text>
        <text x="${node.x}" y="${node.y + 15}" text-anchor="middle" font-size="10" fill="#657184">${node.type}</text>
      </g>`;
  }).join("");
  document.getElementById("ontologyGraph").innerHTML = `<svg viewBox="0 0 1030 535" role="img" aria-label="Ontology graph">${edgeMarkup}${nodeMarkup}</svg>`;
}

function renderRiskChart(evidence) {
  const rows = evidence.map((item) => ({
    label: item.entity.name.length > 32 ? item.entity.name.slice(0, 29) + "..." : item.entity.name,
    score: item.signal?.risk_score,
    action: item.signal?.action || "No signal",
  })).filter((row) => row.score !== undefined);

  const el = document.getElementById("riskChart");
  if (!rows.length) {
    el.innerHTML = `<div class="empty">No risk signal available for this query.</div>`;
    return;
  }
  const h = 52 + rows.length * 46;
  const bars = rows.map((row, i) => {
    const y = 42 + i * 46;
    const width = Math.max(4, row.score * 4.8);
    const cls = row.score >= 70 ? "#b42318" : row.score >= 50 ? "#ad6a00" : "#0a7d46";
    return `
      <text x="8" y="${y + 16}" font-size="13" fill="#172033" font-weight="700">${row.label}</text>
      <rect x="250" y="${y}" width="480" height="22" rx="11" fill="#eef3f8" />
      <rect x="250" y="${y}" width="${width}" height="22" rx="11" fill="${cls}" opacity="0.86" />
      <text x="745" y="${y + 16}" font-size="13" fill="#172033" font-weight="800">${row.score}/100</text>
      <text x="815" y="${y + 16}" font-size="12" fill="#657184">${row.action}</text>`;
  }).join("");
  el.innerHTML = `<svg viewBox="0 0 1040 ${h}" role="img" aria-label="Risk score chart">
    <text x="8" y="20" font-size="13" fill="#657184">Ontology-derived signals</text>
    ${bars}
  </svg>`;
}

function renderBalanceChart(evidence) {
  const rows = evidence.map((item) => {
    const stmt = item.financial_statement;
    if (!stmt) return null;
    const ratios = stmt.ratios;
    return {
      label: item.company?.name || item.entity.name,
      current: ratios.current_ratio,
      debtEquity: ratios.debt_to_equity,
      cashDebt: ratios.cash_to_debt,
      period: stmt.period,
      unit: stmt.unit,
      currency: stmt.currency,
    };
  }).filter(Boolean);

  const el = document.getElementById("balanceChart");
  if (!rows.length) {
    el.innerHTML = `<div class="empty">No company-linked balance sheet selected. Try AAPL, Toyota, Tesla, or the Toyota ADR.</div>`;
    return;
  }

  const maxVal = Math.max(2, ...rows.flatMap((r) => [r.current, r.debtEquity, r.cashDebt]).filter((v) => v !== null));
  const h = 62 + rows.length * 90;
  const bars = rows.map((row, i) => {
    const y = 48 + i * 90;
    const values = [
      ["Current ratio", row.current],
      ["Debt/equity", row.debtEquity],
      ["Cash/debt", row.cashDebt],
    ];
    return `
      <text x="8" y="${y}" font-size="13" font-weight="800" fill="#172033">${row.label}</text>
      <text x="8" y="${y + 17}" font-size="11" fill="#657184">${row.period}; original unit: ${row.unit}</text>
      ${values.map(([name, value], idx) => {
        const barY = y + 30 + idx * 20;
        const width = Math.max(4, (value / maxVal) * 350);
        return `<text x="260" y="${barY + 12}" font-size="11" fill="#657184">${name}</text>
          <rect x="350" y="${barY}" width="350" height="14" rx="7" fill="#eef3f8" />
          <rect x="350" y="${barY}" width="${width}" height="14" rx="7" fill="#215cff" opacity="0.72" />
          <text x="715" y="${barY + 12}" font-size="12" font-weight="800" fill="#172033">${value}</text>`;
      }).join("")}`;
  }).join("");

  el.innerHTML = `<svg viewBox="0 0 860 ${h}" role="img" aria-label="Balance sheet ratio chart">
    <text x="8" y="20" font-size="13" fill="#657184">Ratios are used for cross-country comparison; raw currencies stay in the evidence pack.</text>
    ${bars}
  </svg>`;
}

function renderModelTable(evidence) {
  const runs = uniqueBy(evidence.flatMap((item) => item.model_runs.map((run) => ({ ...run, entity: item.entity.name }))), "id");
  const el = document.getElementById("modelTable");
  if (!runs.length) {
    el.innerHTML = `<div class="empty">No model runs available for this query.</div>`;
    return;
  }
  el.innerHTML = `<div class="table-wrap"><table>
    <thead><tr><th>Entity</th><th>Model</th><th>Target</th><th>Prediction</th><th>Confidence</th><th>Explanation</th></tr></thead>
    <tbody>
      ${runs.map((run) => `<tr>
        <td>${run.entity}</td>
        <td><code>${run.model}</code></td>
        <td>${run.target_attribute}</td>
        <td>${run.prediction}</td>
        <td>${Math.round(run.confidence * 100)}%</td>
        <td>${run.explanation}</td>
      </tr>`).join("")}
    </tbody>
  </table></div>`;
}

function renderEvidenceJson(pack) {
  document.getElementById("jsonOutput").textContent = JSON.stringify(pack, null, 2);
}

function init() {
  renderExamples();
  const defaultQuery = DEMO_DATA.example_queries[0];
  document.getElementById("query").value = defaultQuery;
  document.getElementById("run").addEventListener("click", () => runDemo(document.getElementById("query").value));
  document.getElementById("query").addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") runDemo(document.getElementById("query").value);
  });
  document.getElementById("asOf").textContent = `${DEMO_DATA.meta.note} Mock data as of ${DEMO_DATA.meta.as_of}.`;
  runDemo(defaultQuery);
}

document.addEventListener("DOMContentLoaded", init);
