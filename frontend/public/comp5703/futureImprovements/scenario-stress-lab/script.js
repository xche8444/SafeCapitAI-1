const COMPANIES = {
  AAPL: {
    name: "Apple Inc.",
    ticker: "AAPL",
    baseScore: 68,
    confidence: 86,
    realized: [52, 54, 57, 55, 59, 61, 64, 66, 68],
    sensitivity: {
      rates: 0.018,
      revenue: 0.36,
      refinancing: 0.64,
      fx: 0.16,
      country: 0.12,
      supplier: 0.24,
      demand: 0.28
    }
  },
  TSLA: {
    name: "Tesla Inc.",
    ticker: "TSLA",
    baseScore: 73,
    confidence: 79,
    realized: [56, 58, 63, 61, 66, 70, 71, 74, 73],
    sensitivity: {
      rates: 0.026,
      revenue: 0.44,
      refinancing: 0.78,
      fx: 0.13,
      country: 0.13,
      supplier: 0.31,
      demand: 0.38
    }
  },
  NVDA: {
    name: "NVIDIA Corp.",
    ticker: "NVDA",
    baseScore: 62,
    confidence: 84,
    realized: [45, 48, 51, 49, 53, 56, 58, 60, 62],
    sensitivity: {
      rates: 0.012,
      revenue: 0.30,
      refinancing: 0.35,
      fx: 0.12,
      country: 0.18,
      supplier: 0.37,
      demand: 0.26
    }
  },
  BA: {
    name: "Boeing Co.",
    ticker: "BA",
    baseScore: 76,
    confidence: 75,
    realized: [62, 65, 68, 70, 69, 72, 74, 78, 76],
    sensitivity: {
      rates: 0.024,
      revenue: 0.34,
      refinancing: 0.84,
      fx: 0.10,
      country: 0.11,
      supplier: 0.42,
      demand: 0.22
    }
  }
};

const SHOCKS = [
  {
    id: "rates",
    label: "Interest-rate increase",
    unit: "bps",
    min: 0,
    max: 500,
    step: 25,
    description: "Higher funding costs weaken coverage and refinancing economics.",
    format: (value) => `+${value} bps`,
    normalize: (value) => value / 500,
    breakpoints: [
      { value: 125, label: "Watch" },
      { value: 250, label: "Break" },
      { value: 400, label: "Severe" }
    ]
  },
  {
    id: "revenue",
    label: "Revenue decline",
    unit: "%",
    min: 0,
    max: 35,
    step: 1,
    description: "Top-line contraction reduces cash generation and rule headroom.",
    format: (value) => `-${value}%`,
    normalize: (value) => value / 35,
    breakpoints: [
      { value: 8, label: "Watch" },
      { value: 18, label: "Break" },
      { value: 28, label: "Severe" }
    ]
  },
  {
    id: "refinancing",
    label: "Refinancing unavailable",
    unit: "mo",
    min: 0,
    max: 18,
    step: 1,
    description: "Months with limited access to new debt or rollover capacity.",
    format: (value) => `${value} mo`,
    normalize: (value) => value / 18,
    breakpoints: [
      { value: 4, label: "Watch" },
      { value: 9, label: "Break" },
      { value: 14, label: "Severe" }
    ]
  },
  {
    id: "fx",
    label: "FX pressure",
    unit: "%",
    min: 0,
    max: 25,
    step: 1,
    description: "Currency translation pressure on revenue, costs, and liquidity.",
    format: (value) => `${value}%`,
    normalize: (value) => value / 25,
    breakpoints: [
      { value: 6, label: "Watch" },
      { value: 14, label: "Break" },
      { value: 21, label: "Severe" }
    ]
  },
  {
    id: "country",
    label: "Country risk uplift",
    unit: "pts",
    min: 0,
    max: 50,
    step: 2,
    description: "Country or sector contagion added to market dependency rules.",
    format: (value) => `+${value} pts`,
    normalize: (value) => value / 50,
    breakpoints: [
      { value: 15, label: "Watch" },
      { value: 30, label: "Break" },
      { value: 42, label: "Severe" }
    ]
  },
  {
    id: "supplier",
    label: "Supplier disruption",
    unit: "days",
    min: 0,
    max: 90,
    step: 5,
    description: "Disruption duration for a critical upstream supplier group.",
    format: (value) => `${value} days`,
    normalize: (value) => value / 90,
    breakpoints: [
      { value: 20, label: "Watch" },
      { value: 45, label: "Break" },
      { value: 70, label: "Severe" }
    ]
  },
  {
    id: "demand",
    label: "Demand weakness",
    unit: "%",
    min: 0,
    max: 35,
    step: 1,
    description: "Buyer-channel demand reduction under the selected scenario.",
    format: (value) => `-${value}%`,
    normalize: (value) => value / 35,
    breakpoints: [
      { value: 8, label: "Watch" },
      { value: 18, label: "Break" },
      { value: 28, label: "Severe" }
    ]
  }
];

const TEMPLATES = {
  refinancing: {
    label: "Refinancing lockout",
    values: { rates: 175, revenue: 8, refinancing: 12, fx: 4, country: 18, supplier: 10, demand: 7 }
  },
  revenue: {
    label: "Revenue shock",
    values: { rates: 75, revenue: 22, refinancing: 4, fx: 5, country: 12, supplier: 5, demand: 20 }
  },
  supplier: {
    label: "Supplier disruption",
    values: { rates: 50, revenue: 10, refinancing: 3, fx: 6, country: 18, supplier: 60, demand: 9 }
  },
  country: {
    label: "FX and country risk",
    values: { rates: 125, revenue: 9, refinancing: 6, fx: 18, country: 38, supplier: 20, demand: 10 }
  }
};

const RULE_LABELS = {
  rates: "Interest coverage pressure",
  revenue: "Revenue deterioration",
  refinancing: "Refinancing constraint",
  fx: "FX translation pressure",
  country: "Country contagion",
  supplier: "Supplier disruption",
  demand: "Demand weakness"
};

const state = {
  company: "AAPL",
  template: "refinancing",
  shocks: { ...TEMPLATES.refinancing.values },
  savedTemplate: null
};

const els = {};
let updateFrame = null;

const SEVERITY = [
  { key: "stable", label: "Stable", min: 0 },
  { key: "watch", label: "Watch", min: 0.3 },
  { key: "break", label: "Breaking", min: 0.55 },
  { key: "severe", label: "Severe", min: 0.78 }
];

function clamp(value, min, max) {
  return Math.min(Math.max(value, min), max);
}

function round(value) {
  return Math.round(value);
}

function percentFor(shock, value) {
  return clamp(((value - shock.min) / (shock.max - shock.min)) * 100, 0, 100);
}

function severityFor(shock, value) {
  const normalized = shock.normalize(value);
  return SEVERITY.reduce((match, item) => (normalized >= item.min ? item : match), SEVERITY[0]);
}

function riskClass(score) {
  if (score >= 78) return "high";
  if (score >= 62) return "medium";
  return "low";
}

function getCompany(ticker = state.company) {
  return COMPANIES[ticker];
}

function contributionFor(company, shockId, value) {
  return value * company.sensitivity[shockId];
}

function contributions(company = getCompany()) {
  return SHOCKS.map((shock) => ({
    id: shock.id,
    label: RULE_LABELS[shock.id],
    value: contributionFor(company, shock.id, state.shocks[shock.id])
  })).sort((a, b) => b.value - a.value);
}

function totalDelta(company = getCompany()) {
  return contributions(company).reduce((sum, item) => sum + item.value, 0);
}

function stressedScore(company = getCompany()) {
  return clamp(company.baseScore + totalDelta(company), 0, 100);
}

function confidenceImpact() {
  const normalized = SHOCKS.reduce((sum, shock) => sum + shock.normalize(state.shocks[shock.id]), 0);
  return Math.min(18, Math.round(normalized * 3.1));
}

function pathValues(company = getCompany()) {
  const delta = stressedScore(company) - company.baseScore;
  return Array.from({ length: 13 }, (_, index) => {
    const progress = index / 12;
    const curve = Math.pow(progress, 1.2);
    const wave = Math.sin(progress * Math.PI) * Math.min(delta * 0.08, 2.4);
    return clamp(company.baseScore + delta * curve + wave, 0, 100);
  });
}

function comparisonValues(company = getCompany()) {
  const stress = pathValues(company).filter((_, index) => index % 2 === 0).slice(0, 7);
  const realized = company.realized.slice(-7);
  return { stress, realized };
}

function activeTemplateLabel() {
  return state.template && TEMPLATES[state.template] ? TEMPLATES[state.template].label : "Custom scenario";
}

function dominantRule(company = getCompany()) {
  return contributions(company)[0] || { label: "No dominant rule", value: 0 };
}

function fastestCompany() {
  return Object.values(COMPANIES)
    .map((company) => ({ company, delta: stressedScore(company) - company.baseScore, score: stressedScore(company), rule: dominantRule(company) }))
    .sort((a, b) => b.delta - a.delta)[0];
}

function affectedCompanies() {
  return Object.values(COMPANIES)
    .map((company) => ({ company, score: stressedScore(company), delta: stressedScore(company) - company.baseScore, rule: dominantRule(company) }))
    .sort((a, b) => b.score - a.score);
}

function makeSvg(tag, attrs = {}) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attrs).forEach(([key, value]) => element.setAttribute(key, String(value)));
  return element;
}

function pointsFor(values, width, height, pad) {
  return values.map((value, index) => {
    const x = pad.left + (index / Math.max(values.length - 1, 1)) * (width - pad.left - pad.right);
    const y = pad.top + (1 - value / 100) * (height - pad.top - pad.bottom);
    return [x, y];
  });
}

function pathFromPoints(points) {
  return points.map(([x, y], index) => `${index === 0 ? "M" : "L"} ${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
}

function drawGrid(svg, width, height, pad) {
  [25, 50, 75, 100].forEach((tick) => {
    const y = pad.top + (1 - tick / 100) * (height - pad.top - pad.bottom);
    svg.appendChild(makeSvg("line", {
      x1: pad.left,
      x2: width - pad.right,
      y1: y,
      y2: y,
      stroke: "rgba(114, 162, 255, 0.13)",
      "stroke-dasharray": "4 6"
    }));
    const text = makeSvg("text", { class: "axis-text", x: 18, y: y + 4 });
    text.textContent = tick;
    svg.appendChild(text);
  });
}

function drawMigrationChart() {
  const svg = els.migrationChart;
  const company = getCompany();
  const width = 900;
  const height = 320;
  const pad = { top: 32, right: 36, bottom: 42, left: 58 };
  const values = pathValues(company);
  const points = pointsFor(values, width, height, pad);
  svg.innerHTML = "";
  drawGrid(svg, width, height, pad);

  const area = makeSvg("path", {
    d: `${pathFromPoints(points)} L ${width - pad.right} ${height - pad.bottom} L ${pad.left} ${height - pad.bottom} Z`,
    class: "chart-area",
    fill: "rgba(69, 182, 255, 0.12)"
  });
  svg.appendChild(area);

  svg.appendChild(makeSvg("path", {
    d: pathFromPoints(points),
    class: "chart-line stress-line",
    fill: "none",
    stroke: "#79efff",
    "stroke-width": 4,
    "stroke-linecap": "round",
    "stroke-linejoin": "round"
  }));

  const baseY = pad.top + (1 - company.baseScore / 100) * (height - pad.top - pad.bottom);
  svg.appendChild(makeSvg("line", {
    x1: pad.left,
    x2: width - pad.right,
    y1: baseY,
    y2: baseY,
    stroke: "rgba(255, 255, 255, 0.28)",
    "stroke-dasharray": "8 8"
  }));

  points.forEach(([x, y], index) => {
    if (index % 3 !== 0 && index !== points.length - 1) return;
    svg.appendChild(makeSvg("circle", { class: "chart-point", cx: x, cy: y, r: 5, fill: "#f5f8ff", stroke: "#030914", "stroke-width": 2 }));
  });

  const end = points[points.length - 1];
  const label = makeSvg("text", { class: "chart-label", x: end[0] - 116, y: end[1] - 14 });
  label.textContent = `12M stress ${round(values[values.length - 1])}`;
  svg.appendChild(label);

  const months = ["Now", "3M", "6M", "9M", "12M"];
  months.forEach((labelText, index) => {
    const x = pad.left + (index / (months.length - 1)) * (width - pad.left - pad.right);
    const text = makeSvg("text", { class: "axis-text", x: x - 12, y: height - 16 });
    text.textContent = labelText;
    svg.appendChild(text);
  });
}

function drawComparisonChart() {
  const svg = els.comparisonChart;
  const company = getCompany();
  const width = 620;
  const height = 240;
  const pad = { top: 26, right: 26, bottom: 36, left: 48 };
  const { stress, realized } = comparisonValues(company);
  const stressPoints = pointsFor(stress, width, height, pad);
  const realizedPoints = pointsFor(realized, width, height, pad);
  svg.innerHTML = "";
  drawGrid(svg, width, height, pad);

  svg.appendChild(makeSvg("path", {
    d: pathFromPoints(realizedPoints),
    class: "chart-line realized-line",
    fill: "none",
    stroke: "rgba(122, 99, 255, 0.95)",
    "stroke-width": 3,
    "stroke-linecap": "round",
    "stroke-linejoin": "round"
  }));
  svg.appendChild(makeSvg("path", {
    d: pathFromPoints(stressPoints),
    class: "chart-line stress-line",
    fill: "none",
    stroke: "#79efff",
    "stroke-width": 4,
    "stroke-linecap": "round",
    "stroke-linejoin": "round"
  }));

  [
    ["Realized path", "rgba(122, 99, 255, 0.95)", 390],
    ["Stress path", "#79efff", 496]
  ].forEach(([label, color, x]) => {
    svg.appendChild(makeSvg("circle", { cx: x, cy: 28, r: 5, fill: color }));
    const text = makeSvg("text", { class: "axis-text", x: Number(x) + 10, y: 32 });
    text.textContent = label;
    svg.appendChild(text);
  });
}

function updateCompanyOptions() {
  els.companySelect.innerHTML = "";
  Object.values(COMPANIES).forEach((company) => {
    const option = document.createElement("option");
    option.value = company.ticker;
    option.textContent = `${company.ticker} - ${company.name}`;
    els.companySelect.appendChild(option);
  });
  els.companySelect.value = state.company;
}

function buildSliders() {
  els.sliderStack.innerHTML = "";
  SHOCKS.forEach((shock) => {
    const wrap = document.createElement("div");
    const severity = severityFor(shock, state.shocks[shock.id]);
    const breakpoints = shock.breakpoints.map((point, index) => `
      <span class="breakpoint mark-${index + 1}" style="left:${percentFor(shock, point.value)}%">
        <i></i>
        <b>${point.label}</b>
      </span>
    `).join("");

    wrap.className = "shock-control";
    wrap.dataset.severity = severity.key;
    wrap.style.setProperty("--slider-pct", `${percentFor(shock, state.shocks[shock.id])}%`);
    wrap.innerHTML = `
      <header>
        <span class="slider-label">${shock.label}</span>
        <span class="slider-zone" id="${shock.id}Zone">${severity.label}</span>
        <strong class="slider-value" id="${shock.id}Value">${shock.format(state.shocks[shock.id])}</strong>
      </header>
      <div class="range-shell">
        <span class="range-fill" aria-hidden="true"></span>
        <input id="${shock.id}Slider" type="range" min="${shock.min}" max="${shock.max}" step="${shock.step}" value="${state.shocks[shock.id]}" aria-label="${shock.label}: ${shock.description}" />
      </div>
      <div class="breakpoint-rail" aria-hidden="true">${breakpoints}</div>
    `;
    els.sliderStack.appendChild(wrap);
    const slider = wrap.querySelector("input");
    slider.addEventListener("input", () => {
      state.shocks[shock.id] = Number(slider.value);
      state.template = null;
      scheduleUpdate();
    });
  });
}

function updateSliderVisual(shock) {
  const slider = document.getElementById(`${shock.id}Slider`);
  const value = document.getElementById(`${shock.id}Value`);
  const zone = document.getElementById(`${shock.id}Zone`);
  const control = slider ? slider.closest(".shock-control") : null;
  const current = state.shocks[shock.id];
  const severity = severityFor(shock, current);

  if (slider) slider.value = current;
  if (value) value.textContent = shock.format(current);
  if (zone) zone.textContent = severity.label;
  if (control) {
    control.dataset.severity = severity.key;
    control.style.setProperty("--slider-pct", `${percentFor(shock, current)}%`);
  }
}

function updateSliders() {
  SHOCKS.forEach((shock) => {
    updateSliderVisual(shock);
  });
}

function updateSummary() {
  const company = getCompany();
  const score = stressedScore(company);
  const delta = score - company.baseScore;
  const impact = confidenceImpact();
  const risk = riskClass(score);
  const fastest = fastestCompany();

  els.baseScore.textContent = round(company.baseScore);
  els.stressScore.textContent = round(score);
  els.scoreDelta.textContent = `${delta >= 0 ? "+" : ""}${round(delta)}`;
  els.migrationTitle.textContent = `${company.ticker} stress path`;
  els.migrationSubtitle.textContent = `Projected monthly fragility under ${activeTemplateLabel().toLowerCase()}.`;
  els.scenarioLabel.textContent = activeTemplateLabel();
  els.confidenceImpact.textContent = `Confidence -${impact} pts`;
  els.riskState.textContent = risk === "high" ? "High risk" : risk === "medium" ? "Elevated risk" : "Stable range";
  els.riskState.className = `risk-chip ${risk}`;
  els.fastestCompany.textContent = fastest.company.name;
  els.fastestNote.textContent = `${fastest.company.ticker} rises ${round(fastest.delta)} points, led by ${fastest.rule.label.toLowerCase()}.`;

  const policyScore = Math.max(72, Math.min(88, Math.round(score - 4)));
  els.policyDecision.textContent = `Escalate if score rises above ${policyScore}`;
  els.policyNote.textContent = score >= 78
    ? "This shock mix should become a repeatable committee template for the next reporting cycle."
    : "Keep this as a watch template and rerun after new filings, macro updates, or supplier events.";
}

function updateRuleBars() {
  const items = contributions().slice(0, 6);
  const max = Math.max(...items.map((item) => item.value), 1);
  els.ruleBars.innerHTML = "";

  items.forEach((item) => {
    const row = document.createElement("div");
    row.className = "rule-row";
    row.innerHTML = `
      <div class="rule-meta">
        <span>${item.label}</span>
        <strong>+${item.value.toFixed(1)}</strong>
      </div>
      <div class="rule-track">
        <div class="rule-fill" style="width:${(item.value / max) * 100}%"></div>
      </div>
    `;
    els.ruleBars.appendChild(row);
  });
}

function updateAffectedRows() {
  els.affectedRows.innerHTML = "";
  affectedCompanies().forEach(({ company, score, rule }) => {
    const row = document.createElement("div");
    row.className = "affected-row";
    row.innerHTML = `
      <span>${company.ticker}</span>
      <strong>${round(score)}</strong>
      <span>${rule.label.replace(" pressure", "")}</span>
    `;
    els.affectedRows.appendChild(row);
  });
}

function updateTemplates() {
  document.querySelectorAll(".template").forEach((button) => {
    button.classList.toggle("active", button.dataset.template === state.template);
  });
}

function updateAll() {
  updateSliders();
  updateTemplates();
  updateSummary();
  updateRuleBars();
  updateAffectedRows();
  drawMigrationChart();
  drawComparisonChart();
}

function scheduleUpdate() {
  if (updateFrame) cancelAnimationFrame(updateFrame);
  updateFrame = requestAnimationFrame(() => {
    updateFrame = null;
    updateAll();
  });
}

function applyTemplate(key) {
  state.template = key;
  state.shocks = { ...TEMPLATES[key].values };
  updateAll();
}

function bindEvents() {
  els.companySelect.addEventListener("change", () => {
    state.company = els.companySelect.value;
    updateAll();
  });

  document.querySelectorAll(".template").forEach((button) => {
    button.addEventListener("click", () => applyTemplate(button.dataset.template));
  });

  els.resetScenario.addEventListener("click", () => {
    state.template = null;
    state.shocks = SHOCKS.reduce((acc, shock) => {
      acc[shock.id] = 0;
      return acc;
    }, {});
    updateAll();
  });

  els.saveTemplate.addEventListener("click", () => {
    state.savedTemplate = { company: state.company, shocks: { ...state.shocks } };
    els.toast.classList.add("show");
    window.setTimeout(() => els.toast.classList.remove("show"), 2200);
  });
}

function initDust() {
  const canvas = document.getElementById("dustCanvas");
  const ctx = canvas.getContext("2d");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const particles = Array.from({ length: 74 }, (_, index) => ({
    x: (index * 151) % window.innerWidth,
    y: (index * 97) % window.innerHeight,
    vx: 0.08 + (index % 5) * 0.018,
    vy: 0.05 + (index % 7) * 0.014,
    r: 0.7 + (index % 4) * 0.35
  }));

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.floor(window.innerWidth * dpr);
    canvas.height = Math.floor(window.innerHeight * dpr);
    canvas.style.width = `${window.innerWidth}px`;
    canvas.style.height = `${window.innerHeight}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function draw() {
    ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    ctx.fillStyle = "rgba(121, 239, 255, 0.28)";
    particles.forEach((particle) => {
      ctx.beginPath();
      ctx.arc(particle.x, particle.y, particle.r, 0, Math.PI * 2);
      ctx.fill();
      particle.x += particle.vx;
      particle.y += particle.vy;
      if (particle.x > window.innerWidth + 8) particle.x = -8;
      if (particle.y > window.innerHeight + 8) particle.y = -8;
    });
    if (!reducedMotion) requestAnimationFrame(draw);
  }

  resize();
  window.addEventListener("resize", resize);
  draw();
}

function cacheElements() {
  [
    "companySelect",
    "saveTemplate",
    "baseScore",
    "stressScore",
    "scoreDelta",
    "resetScenario",
    "scenarioLabel",
    "sliderStack",
    "migrationTitle",
    "migrationSubtitle",
    "riskState",
    "migrationChart",
    "ruleBars",
    "comparisonChart",
    "confidenceImpact",
    "fastestCompany",
    "fastestNote",
    "policyDecision",
    "policyNote",
    "affectedRows",
    "toast"
  ].forEach((id) => {
    els[id] = document.getElementById(id);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  cacheElements();
  updateCompanyOptions();
  buildSliders();
  bindEvents();
  updateAll();
  initDust();
});
