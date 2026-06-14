const FLOW_DATA = {
  AAPL: {
    name: "Apple Inc.",
    ticker: "AAPL",
    score: 68,
    confidence: 86,
    explained: 74,
    narrative: "Supplier concentration and China revenue dependency explain most of the elevated score.",
    links: [
      {
        id: "aapl-fabs",
        source: "Semiconductor fabs",
        target: "AAPL",
        side: "in",
        type: "operational",
        exposure: 64,
        dependency: 82,
        concentration: 76,
        risk: 72,
        contribution: 19,
        note: "Advanced chip supply is concentrated across a small number of fabrication and packaging partners."
      },
      {
        id: "aapl-display",
        source: "Display modules",
        target: "AAPL",
        side: "in",
        type: "operational",
        exposure: 38,
        dependency: 63,
        concentration: 61,
        risk: 58,
        contribution: 11,
        note: "Display availability is less systemic than chips, but shortages can still delay product launch timing."
      },
      {
        id: "aapl-assembly",
        source: "Assembly partners",
        target: "AAPL",
        side: "in",
        type: "operational",
        exposure: 72,
        dependency: 88,
        concentration: 81,
        risk: 78,
        contribution: 22,
        note: "Assembly dependency is the largest operational bottleneck because disruption directly affects product delivery."
      },
      {
        id: "aapl-logistics",
        source: "Logistics lanes",
        target: "AAPL",
        side: "in",
        type: "operational",
        exposure: 26,
        dependency: 49,
        concentration: 42,
        risk: 44,
        contribution: 6,
        note: "Logistics pressure creates timing risk, but supplier substitution keeps the contribution moderate."
      },
      {
        id: "aapl-paper",
        source: "Commercial paper market",
        target: "AAPL",
        side: "in",
        type: "financial",
        exposure: 44,
        dependency: 54,
        concentration: 47,
        risk: 63,
        contribution: 10,
        note: "Short-duration funding stress can propagate quickly if market liquidity becomes scarce."
      },
      {
        id: "aapl-consumers",
        source: "AAPL",
        target: "Direct consumers",
        side: "out",
        type: "operational",
        exposure: 58,
        dependency: 66,
        concentration: 55,
        risk: 52,
        contribution: 9,
        note: "Consumer demand is broad, but discretionary weakness can still pressure near-term revenue."
      },
      {
        id: "aapl-services",
        source: "AAPL",
        target: "App Store ecosystem",
        side: "out",
        type: "financial",
        exposure: 46,
        dependency: 59,
        concentration: 43,
        risk: 49,
        contribution: 7,
        note: "Services revenue is recurring and resilient, but platform regulation can alter margin quality."
      },
      {
        id: "aapl-enterprise",
        source: "AAPL",
        target: "Enterprise buyers",
        side: "out",
        type: "operational",
        exposure: 22,
        dependency: 38,
        concentration: 34,
        risk: 33,
        contribution: 4,
        note: "Enterprise demand is not the primary fragility driver for this scenario."
      },
      {
        id: "aapl-china",
        source: "AAPL",
        target: "China revenue",
        side: "out",
        type: "contagion",
        exposure: 54,
        dependency: 77,
        concentration: 72,
        risk: 81,
        contribution: 20,
        note: "Country exposure creates a combined demand, currency, and policy channel for contagion."
      },
      {
        id: "aapl-capital",
        source: "AAPL",
        target: "Capital markets",
        side: "out",
        type: "financial",
        exposure: 34,
        dependency: 46,
        concentration: 40,
        risk: 57,
        contribution: 8,
        note: "Market valuation and buyback flexibility can tighten under financing shocks."
      }
    ]
  },
  TSLA: {
    name: "Tesla Inc.",
    ticker: "TSLA",
    score: 73,
    confidence: 80,
    explained: 78,
    narrative: "Battery materials, demand sensitivity, and financing conditions create a higher network fragility profile.",
    links: [
      {
        id: "tsla-battery",
        source: "Battery cell partners",
        target: "TSLA",
        side: "in",
        type: "operational",
        exposure: 66,
        dependency: 86,
        concentration: 79,
        risk: 76,
        contribution: 21,
        note: "Cell supply limits can quickly convert demand into delayed deliveries and margin pressure."
      },
      {
        id: "tsla-lithium",
        source: "Lithium refiners",
        target: "TSLA",
        side: "in",
        type: "contagion",
        exposure: 44,
        dependency: 71,
        concentration: 68,
        risk: 74,
        contribution: 15,
        note: "Commodity and country exposure can propagate through raw material pricing and availability."
      },
      {
        id: "tsla-chip",
        source: "Vehicle chips",
        target: "TSLA",
        side: "in",
        type: "operational",
        exposure: 36,
        dependency: 64,
        concentration: 58,
        risk: 62,
        contribution: 9,
        note: "Semiconductor constraints are material but less dominant than battery and demand risk."
      },
      {
        id: "tsla-credit",
        source: "Auto credit market",
        target: "TSLA",
        side: "in",
        type: "financial",
        exposure: 42,
        dependency: 67,
        concentration: 52,
        risk: 69,
        contribution: 13,
        note: "Higher financing costs reduce buyer affordability and compress channel demand."
      },
      {
        id: "tsla-retail",
        source: "TSLA",
        target: "Retail EV buyers",
        side: "out",
        type: "operational",
        exposure: 61,
        dependency: 75,
        concentration: 66,
        risk: 72,
        contribution: 18,
        note: "Discretionary demand and financing availability are tightly linked for vehicle purchases."
      },
      {
        id: "tsla-fleet",
        source: "TSLA",
        target: "Fleet customers",
        side: "out",
        type: "operational",
        exposure: 28,
        dependency: 43,
        concentration: 37,
        risk: 42,
        contribution: 5,
        note: "Fleet exposure is smaller and can absorb pricing pressure better than retail demand."
      },
      {
        id: "tsla-china",
        source: "TSLA",
        target: "China market",
        side: "out",
        type: "contagion",
        exposure: 52,
        dependency: 78,
        concentration: 70,
        risk: 79,
        contribution: 18,
        note: "Regional demand and local competition create a high-sensitivity revenue channel."
      },
      {
        id: "tsla-capital",
        source: "TSLA",
        target: "Equity capital market",
        side: "out",
        type: "financial",
        exposure: 31,
        dependency: 51,
        concentration: 46,
        risk: 61,
        contribution: 8,
        note: "Valuation pressure can reduce strategic financing flexibility."
      }
    ]
  },
  NVDA: {
    name: "NVIDIA Corp.",
    ticker: "NVDA",
    score: 62,
    confidence: 84,
    explained: 71,
    narrative: "Foundry concentration is high, but demand breadth and liquidity strength keep the modeled score below high risk.",
    links: [
      {
        id: "nvda-foundry",
        source: "Advanced foundries",
        target: "NVDA",
        side: "in",
        type: "operational",
        exposure: 82,
        dependency: 91,
        concentration: 86,
        risk: 77,
        contribution: 24,
        note: "Leading-edge production capacity is the largest single dependency in the network."
      },
      {
        id: "nvda-memory",
        source: "HBM memory suppliers",
        target: "NVDA",
        side: "in",
        type: "operational",
        exposure: 48,
        dependency: 73,
        concentration: 65,
        risk: 67,
        contribution: 13,
        note: "High-bandwidth memory availability can constrain system-level AI accelerator supply."
      },
      {
        id: "nvda-packaging",
        source: "Advanced packaging",
        target: "NVDA",
        side: "in",
        type: "contagion",
        exposure: 46,
        dependency: 76,
        concentration: 70,
        risk: 73,
        contribution: 14,
        note: "Packaging capacity links supplier disruption to product shipment timing."
      },
      {
        id: "nvda-cloud",
        source: "NVDA",
        target: "Cloud hyperscalers",
        side: "out",
        type: "operational",
        exposure: 78,
        dependency: 82,
        concentration: 77,
        risk: 69,
        contribution: 18,
        note: "Large buyer concentration makes AI capex cycles a key demand channel."
      },
      {
        id: "nvda-enterprise",
        source: "NVDA",
        target: "Enterprise AI buyers",
        side: "out",
        type: "operational",
        exposure: 38,
        dependency: 54,
        concentration: 45,
        risk: 46,
        contribution: 6,
        note: "Enterprise demand is broadening, which lowers concentration risk over time."
      },
      {
        id: "nvda-export",
        source: "NVDA",
        target: "Export controls",
        side: "out",
        type: "contagion",
        exposure: 40,
        dependency: 62,
        concentration: 58,
        risk: 75,
        contribution: 13,
        note: "Policy restrictions can redirect demand and reduce addressable revenue in specific markets."
      },
      {
        id: "nvda-market",
        source: "NVDA",
        target: "Equity valuation channel",
        side: "out",
        type: "financial",
        exposure: 32,
        dependency: 44,
        concentration: 42,
        risk: 54,
        contribution: 5,
        note: "Market repricing affects sentiment more than near-term liquidity in this demo scenario."
      }
    ]
  }
};

const TYPE_COLORS = {
  operational: "#45b6ff",
  financial: "#7a63ff",
  contagion: "#ffba59"
};

const SECOND_DEGREE_LINKS = {
  "Semiconductor fabs": [
    ["Silicon wafer vendors", "Wafer substrate and specialty gas concentration", 30, 68],
    ["EUV tool capacity", "Tool bottleneck that limits fab recovery speed", 22, 74]
  ],
  "Display modules": [
    ["OLED materials", "Specialty emitter and glass feedstock dependency", 18, 56],
    ["Panel driver ICs", "Narrow electronics component channel", 16, 61]
  ],
  "Assembly partners": [
    ["Regional labor pools", "Labor availability and site shutdown sensitivity", 34, 76],
    ["Precision casing vendors", "Machining and enclosure partner dependency", 24, 64]
  ],
  "Logistics lanes": [
    ["Air cargo capacity", "Peak launch transport capacity", 16, 45],
    ["Port operators", "Customs and port congestion exposure", 13, 42]
  ],
  "Commercial paper market": [
    ["Money market funds", "Short duration buyer concentration", 26, 66],
    ["Dealer banks", "Market-making and rollover liquidity", 21, 62]
  ],
  "Direct consumers": [
    ["Carrier installment plans", "Consumer financing and subsidy channel", 25, 54],
    ["Premium retail traffic", "Discretionary demand indicator", 18, 50]
  ],
  "App Store ecosystem": [
    ["Developer payout network", "Platform partner cash-flow dependency", 24, 46],
    ["Digital advertising partners", "Services margin and traffic monetization", 19, 51]
  ],
  "Enterprise buyers": [
    ["Device management vendors", "Enterprise deployment partner layer", 11, 35],
    ["Corporate refresh cycles", "IT budget timing channel", 15, 39]
  ],
  "China revenue": [
    ["Local ecommerce platforms", "Regional digital channel concentration", 31, 80],
    ["Premium smartphone retailers", "High-end retail demand channel", 28, 76]
  ],
  "Capital markets": [
    ["Index funds", "Passive ownership and valuation channel", 20, 55],
    ["Credit spread benchmarks", "Debt-market pricing channel", 17, 58]
  ],
  "Battery cell partners": [
    ["Cathode processors", "Battery chemistry input concentration", 30, 75],
    ["Cell equipment vendors", "Factory ramp and quality bottleneck", 23, 70]
  ],
  "Lithium refiners": [
    ["Brine operators", "Extraction and refining lead-time risk", 25, 77],
    ["Shipping agents", "Commodity logistics dependency", 16, 66]
  ],
  "Vehicle chips": [
    ["Analog chip suppliers", "Automotive controller availability", 20, 62],
    ["Testing houses", "Qualification and final-test queue", 14, 58]
  ],
  "Auto credit market": [
    ["Captive finance partners", "Buyer financing approval channel", 27, 68],
    ["ABS investors", "Vehicle loan securitization liquidity", 19, 63]
  ],
  "Retail EV buyers": [
    ["Charging networks", "Adoption infrastructure dependency", 24, 64],
    ["Insurance partners", "Total ownership cost channel", 16, 53]
  ],
  "Fleet customers": [
    ["Leasing companies", "Fleet procurement financing partner", 17, 42],
    ["Delivery operators", "Commercial demand channel", 13, 40]
  ],
  "China market": [
    ["Local EV platforms", "Competitive pricing and demand pressure", 29, 78],
    ["Provincial incentives", "Policy sensitivity in regional demand", 20, 72]
  ],
  "Equity capital market": [
    ["Growth funds", "Valuation-sensitive investor base", 18, 59],
    ["Options market makers", "Volatility transmission channel", 14, 57]
  ],
  "Advanced foundries": [
    ["EUV lithography suppliers", "Advanced-node production bottleneck", 35, 78],
    ["Specialty chemical suppliers", "Process input continuity risk", 24, 65]
  ],
  "HBM memory suppliers": [
    ["DRAM wafer starts", "Memory capacity allocation channel", 28, 68],
    ["Interposer vendors", "Stacking and packaging dependency", 21, 70]
  ],
  "Advanced packaging": [
    ["Substrate makers", "CoWoS substrate and assembly capacity", 29, 74],
    ["Thermal component vendors", "System integration bottleneck", 18, 62]
  ],
  "Cloud hyperscalers": [
    ["AI platform teams", "Capex release and deployment timing", 32, 69],
    ["Data center operators", "Power and site availability channel", 25, 66]
  ],
  "Enterprise AI buyers": [
    ["System integrators", "Enterprise deployment partner layer", 19, 45],
    ["Model hosting vendors", "Inference demand channel", 16, 44]
  ],
  "Export controls": [
    ["Regulatory agencies", "Policy approval and license channel", 20, 78],
    ["Regional distributors", "Market access and routing dependency", 18, 70]
  ],
  "Equity valuation channel": [
    ["Momentum funds", "High beta ownership channel", 18, 55],
    ["Semiconductor ETFs", "Sector-level contagion basket", 15, 52]
  ]
};

const state = {
  company: "AAPL",
  mode: "all",
  exposureFloor: 0,
  selectedLinkId: null,
  network: {
    hoveredNodeKey: null,
    hoveredLinkId: null,
    selectedNodeKey: "AAPL",
    screenNodes: [],
    screenLinks: []
  }
};

const els = {};

function money(value) {
  return `$${Math.round(value)}B`;
}

function percent(value) {
  return `${Math.round(value)}%`;
}

function clamp(value, min, max) {
  return Math.min(Math.max(value, min), max);
}

function riskClass(value) {
  if (value >= 70) return "high";
  if (value >= 50) return "medium";
  return "low";
}

function riskColor(value) {
  if (value >= 70) return "#ff5a7f";
  if (value >= 50) return "#ffba59";
  return "#32e397";
}

function contagionColor(value) {
  if (value >= 72) return "#ff6f92";
  if (value >= 58) return "#ffd067";
  if (value >= 45) return "#79efff";
  return "#32e397";
}

function contagionLabel(value) {
  if (value >= 72) return "High contagion";
  if (value >= 58) return "Elevated contagion";
  if (value >= 45) return "Low contagion";
  return "Contained";
}

function typeLabel(type) {
  if (type === "operational") return "Operational flow";
  if (type === "financial") return "Financial flow";
  return "Contagion risk";
}

function visibleLinks(company) {
  return company.links.filter((link) => {
    const passesExposure = link.exposure >= state.exposureFloor;
    const passesMode = state.mode === "all" || state.mode === "contagion" || link.type === state.mode;
    return passesExposure && passesMode;
  });
}

function linkColor(link) {
  if (state.mode === "contagion") return riskColor(link.risk);
  return TYPE_COLORS[link.type] || "#79efff";
}

function truncate(value, length) {
  return value.length > length ? `${value.slice(0, length - 1)}.` : value;
}

function hexToRgba(hex, alpha) {
  const normalized = hex.replace("#", "");
  const value = Number.parseInt(normalized, 16);
  const r = (value >> 16) & 255;
  const g = (value >> 8) & 255;
  const b = value & 255;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function roundedRectPath(ctx, x, y, width, height, radius) {
  const r = Math.min(radius, width / 2, height / 2);
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + width - r, y);
  ctx.quadraticCurveTo(x + width, y, x + width, y + r);
  ctx.lineTo(x + width, y + height - r);
  ctx.quadraticCurveTo(x + width, y + height, x + width - r, y + height);
  ctx.lineTo(x + r, y + height);
  ctx.quadraticCurveTo(x, y + height, x, y + height - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

function makeSvg(tag, attrs = {}) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attrs).forEach(([key, value]) => element.setAttribute(key, String(value)));
  return element;
}

function bezierPath(x1, y1, x2, y2) {
  const tension = Math.max(150, Math.abs(x2 - x1) * 0.44);
  return `M ${x1} ${y1} C ${x1 + tension} ${y1}, ${x2 - tension} ${y2}, ${x2} ${y2}`;
}

function getNodeLayout(company) {
  const leftNames = company.links.filter((link) => link.side === "in").map((link) => link.source);
  const rightNames = company.links.filter((link) => link.side === "out").map((link) => link.target);
  const leftGap = 390 / Math.max(leftNames.length - 1, 1);
  const rightGap = 390 / Math.max(rightNames.length - 1, 1);
  const nodes = {};

  leftNames.forEach((name, index) => {
    nodes[name] = { x: 70, y: 108 + index * leftGap, width: 208, height: 54, side: "left" };
  });

  rightNames.forEach((name, index) => {
    nodes[name] = { x: 802, y: 108 + index * rightGap, width: 210, height: 54, side: "right" };
  });

  nodes[company.ticker] = { x: 433, y: 245, width: 214, height: 88, side: "center" };
  return nodes;
}

function getLinkEndpoints(link, nodes, incomingIndex, outgoingIndex, incomingTotal, outgoingTotal) {
  const center = nodes[FLOW_DATA[state.company].ticker];
  if (link.side === "in") {
    const source = nodes[link.source];
    const y2 = center.y + 20 + (incomingTotal <= 1 ? 24 : (incomingIndex / (incomingTotal - 1)) * 48);
    return {
      x1: source.x + source.width,
      y1: source.y + source.height / 2,
      x2: center.x,
      y2
    };
  }

  const target = nodes[link.target];
  const y1 = center.y + 20 + (outgoingTotal <= 1 ? 24 : (outgoingIndex / (outgoingTotal - 1)) * 48);
  return {
    x1: center.x + center.width,
    y1,
    x2: target.x,
    y2: target.y + target.height / 2
  };
}

function drawNode(svg, name, node, company) {
  const group = makeSvg("g", { class: `node-card ${node.side === "center" ? "center" : ""}` });
  group.appendChild(makeSvg("rect", {
    x: node.x,
    y: node.y,
    width: node.width,
    height: node.height,
    rx: node.side === "center" ? 24 : 18
  }));

  const title = makeSvg("text", {
    class: "node-title",
    x: node.x + 16,
    y: node.y + (node.side === "center" ? 35 : 24)
  });
  title.textContent = node.side === "center" ? company.name : truncate(name, 22);
  group.appendChild(title);

  const meta = makeSvg("text", {
    class: "node-meta",
    x: node.x + 16,
    y: node.y + (node.side === "center" ? 60 : 42)
  });
  meta.textContent = node.side === "center" ? `${company.ticker} central firm` : node.side === "left" ? "Upstream source" : "Buyer or market";
  group.appendChild(meta);

  svg.appendChild(group);
}

function drawChart() {
  const company = FLOW_DATA[state.company];
  const links = visibleLinks(company);
  const nodes = getNodeLayout(company);
  const svg = els.sankeyChart;
  svg.innerHTML = "";

  [
    ["Upstream dependencies", 70],
    ["Selected company", 433],
    ["Revenue, financing, market", 802]
  ].forEach(([label, x]) => {
    const text = makeSvg("text", { class: "column-label", x, y: 52 });
    text.textContent = label;
    svg.appendChild(text);
  });

  const incoming = links.filter((link) => link.side === "in");
  const outgoing = links.filter((link) => link.side === "out");
  const incomingIndex = {};
  const outgoingIndex = {};

  links.forEach((link) => {
    const indexMap = link.side === "in" ? incomingIndex : outgoingIndex;
    indexMap[link.id] = link.side === "in" ? incoming.findIndex((item) => item.id === link.id) : outgoing.findIndex((item) => item.id === link.id);
  });

  links.forEach((link) => {
    const endpoints = getLinkEndpoints(
      link,
      nodes,
      incomingIndex[link.id],
      outgoingIndex[link.id],
      incoming.length,
      outgoing.length
    );
    const path = makeSvg("path", {
      class: `flow-link ${state.selectedLinkId === link.id ? "selected" : ""}`,
      d: bezierPath(endpoints.x1, endpoints.y1, endpoints.x2, endpoints.y2),
      stroke: linkColor(link),
      "stroke-width": Math.max(8, link.exposure / 3.2),
      opacity: state.selectedLinkId && state.selectedLinkId !== link.id ? 0.28 : 0.76,
      "data-id": link.id
    });
    path.addEventListener("mousemove", (event) => showTooltip(event, link));
    path.addEventListener("mouseleave", hideTooltip);
    path.addEventListener("click", () => selectLink(link.id));
    svg.appendChild(path);
  });

  const nodeNames = new Set([company.ticker]);
  links.forEach((link) => {
    nodeNames.add(link.side === "in" ? link.source : link.target);
  });

  Array.from(nodeNames).forEach((name) => drawNode(svg, name, nodes[name], company));
}

function addNetworkNode(nodes, node) {
  if (!nodes.has(node.key)) nodes.set(node.key, node);
}

function expansionLinksFor(parentLink, nodeKey, nodeIsUpstream) {
  const expansions = SECOND_DEGREE_LINKS[nodeKey] || [];
  return expansions.map(([partner, detail, exposure, risk], index) => ({
    id: `${parentLink.id}-degree-${index}`,
    source: nodeIsUpstream ? partner : nodeKey,
    target: nodeIsUpstream ? nodeKey : partner,
    type: parentLink.type,
    exposure,
    risk,
    contribution: Math.max(2, Math.round(parentLink.contribution * 0.38)),
    depth: 2,
    primaryLinkId: parentLink.id,
    detail,
    parent: nodeKey
  }));
}

function buildNetworkGraph(company) {
  const primaryLinks = visibleLinks(company);
  const nodes = new Map();
  const links = [];
  addNetworkNode(nodes, {
    key: company.ticker,
    label: company.ticker,
    detail: company.name,
    role: "center",
    tier: "Selected company",
    risk: company.score,
    exposure: primaryLinks.reduce((sum, link) => sum + link.exposure, 0)
  });

  primaryLinks.forEach((link) => {
    const firstHopKey = link.side === "in" ? link.source : link.target;
    addNetworkNode(nodes, {
      key: firstHopKey,
      label: firstHopKey,
      detail: link.note,
      role: link.side === "in" ? "supplier" : "channel",
      tier: link.side === "in" ? "Direct supplier or financier" : "Direct buyer, market, or channel",
      risk: link.risk,
      exposure: link.exposure,
      primaryLinkId: link.id
    });
    links.push({
      id: link.id,
      source: link.source,
      target: link.target,
      type: link.type,
      exposure: link.exposure,
      risk: link.risk,
      contribution: link.contribution,
      depth: 1,
      primaryLinkId: link.id,
      detail: link.note
    });

    expansionLinksFor(link, firstHopKey, link.side === "in").forEach((expandedLink) => {
      const partnerKey = expandedLink.source === firstHopKey ? expandedLink.target : expandedLink.source;
      addNetworkNode(nodes, {
        key: partnerKey,
        label: partnerKey,
        detail: expandedLink.detail,
        role: link.side === "in" ? "supplier2" : "partner2",
        tier: link.side === "in" ? "Supplier of supplier" : "Partner of partner",
        risk: expandedLink.risk,
        exposure: expandedLink.exposure,
        primaryLinkId: link.id
      });
      links.push(expandedLink);
    });
  });

  return { nodes: Array.from(nodes.values()), links };
}

function resizeNetworkCanvas() {
  if (!els.networkCanvas) return;
  const rect = els.networkCanvas.getBoundingClientRect();
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const width = Math.max(1, Math.floor(rect.width * dpr));
  const height = Math.max(1, Math.floor(rect.height * dpr));
  if (els.networkCanvas.width === width && els.networkCanvas.height === height) return;
  els.networkCanvas.width = width;
  els.networkCanvas.height = height;
  const ctx = els.networkCanvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

function distributeY(index, count, height, pad) {
  if (count <= 1) return height / 2;
  return pad + (index / (count - 1)) * (height - pad * 2);
}

function layoutNetworkGraph(graph, width, height) {
  const pad = width < 760 ? 36 : 52;
  const columns = {
    supplier2: pad,
    supplier: width * 0.27,
    center: width * 0.5,
    channel: width * 0.73,
    partner2: width - pad
  };
  const byRole = {
    supplier2: graph.nodes.filter((node) => node.role === "supplier2"),
    supplier: graph.nodes.filter((node) => node.role === "supplier"),
    center: graph.nodes.filter((node) => node.role === "center"),
    channel: graph.nodes.filter((node) => node.role === "channel"),
    partner2: graph.nodes.filter((node) => node.role === "partner2")
  };
  const positions = new Map();

  Object.entries(byRole).forEach(([role, nodes]) => {
    nodes.forEach((node, index) => {
      const verticalPad = role === "center" ? height / 2 : 72;
      positions.set(node.key, {
        ...node,
        x: columns[role],
        y: role === "center" ? height / 2 : distributeY(index, nodes.length, height, verticalPad),
        r: node.role === "center" ? 26 : node.role.endsWith("2") ? 13 : 18
      });
    });
  });

  graph.links.forEach((link) => {
    const source = positions.get(link.source);
    const target = positions.get(link.target);
    if (!source || !target) return;
    if (link.depth === 2) {
      const parent = positions.get(link.parent);
      if (!parent) return;
      const peerNodes = byRole[source.role === "supplier2" ? "supplier2" : "partner2"].filter((node) => {
        const peerLink = graph.links.find((item) => item.depth === 2 && (item.source === node.key || item.target === node.key));
        return peerLink?.parent === link.parent;
      });
      const siblingIndex = peerNodes.findIndex((node) => node.key === (source.key === link.parent ? target.key : source.key));
      const offset = (siblingIndex - (peerNodes.length - 1) / 2) * 46;
      const child = source.key === link.parent ? target : source;
      child.y = clamp(parent.y + offset, 42, height - 42);
    }
  });

  return positions;
}

function relatedNetworkKeys(graph, key) {
  const keys = new Set([key]);
  const linkIds = new Set();
  graph.links.forEach((link) => {
    if (link.source === key || link.target === key || link.primaryLinkId === key) {
      linkIds.add(link.id);
      linkIds.add(link.primaryLinkId);
      keys.add(link.source);
      keys.add(link.target);
      if (link.parent) keys.add(link.parent);
    }
  });
  graph.links.forEach((link) => {
    if (linkIds.has(link.primaryLinkId)) {
      keys.add(link.source);
      keys.add(link.target);
    }
  });
  return { keys, linkIds };
}

function activeNetworkState(graph) {
  if (state.network.hoveredNodeKey) return relatedNetworkKeys(graph, state.network.hoveredNodeKey);
  if (state.network.hoveredLinkId) {
    const link = graph.links.find((item) => item.id === state.network.hoveredLinkId);
    if (!link) return { keys: new Set(), linkIds: new Set() };
    return relatedNetworkKeys(graph, link.primaryLinkId);
  }
  if (state.selectedLinkId) return relatedNetworkKeys(graph, state.selectedLinkId);
  if (state.network.selectedNodeKey) return relatedNetworkKeys(graph, state.network.selectedNodeKey);
  return { keys: new Set(), linkIds: new Set() };
}

function drawNetworkLabel(ctx, node, muted) {
  const text = truncate(node.label, node.role.endsWith("2") ? 20 : 24);
  ctx.font = node.role === "center" ? "800 15px Inter, sans-serif" : "700 12px Inter, sans-serif";
  const textWidth = ctx.measureText(text).width;
  const boxWidth = Math.min(textWidth + 18, node.role === "center" ? 150 : 185);
  const boxHeight = node.role === "center" ? 28 : 24;
  const boxX = clamp(node.x - boxWidth / 2, 8, ctx.canvas.clientWidth - boxWidth - 8);
  const boxY = clamp(node.y + node.r + 8, 8, ctx.canvas.clientHeight - boxHeight - 8);
  ctx.fillStyle = muted ? "rgba(7, 13, 25, 0.46)" : "rgba(7, 13, 25, 0.86)";
  ctx.strokeStyle = muted ? "rgba(114, 162, 255, 0.09)" : "rgba(114, 162, 255, 0.24)";
  ctx.lineWidth = 1;
  roundedRectPath(ctx, boxX, boxY, boxWidth, boxHeight, 12);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = muted ? "rgba(147, 168, 207, 0.48)" : "#dbeafe";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, boxX + boxWidth / 2, boxY + boxHeight / 2, boxWidth - 12);
}

function drawNetworkRiskLegend(ctx, width) {
  const compact = width < 540;
  const items = compact
    ? [["Safe", 34], ["Low", 48], ["Elev.", 62], ["High", 78]]
    : [["Contained", 34], ["Low", 48], ["Elevated", 62], ["High", 78]];
  const itemWidth = compact ? 64 : 88;
  const boxWidth = itemWidth * items.length + 22;
  const boxHeight = 40;
  const boxX = Math.max(14, width - boxWidth - 16);
  const boxY = 46;
  ctx.save();
  ctx.fillStyle = "rgba(7, 13, 25, 0.72)";
  ctx.strokeStyle = "rgba(114, 162, 255, 0.18)";
  ctx.lineWidth = 1;
  roundedRectPath(ctx, boxX, boxY, boxWidth, boxHeight, 18);
  ctx.fill();
  ctx.stroke();
  ctx.font = "700 10px Inter, sans-serif";
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  items.forEach(([label, risk], index) => {
    const x = boxX + 12 + index * itemWidth;
    ctx.fillStyle = contagionColor(risk);
    ctx.beginPath();
    ctx.arc(x, boxY + 20, 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "rgba(219, 234, 254, 0.82)";
    ctx.fillText(label, x + 10, boxY + 20);
  });
  ctx.restore();
}

function drawNetworkLink(ctx, link, source, target, active, muted) {
  const color = contagionColor(link.risk);
  const direction = target.x > source.x ? 1 : -1;
  const bend = link.depth === 2 ? 44 : 72;
  const cp1x = source.x + direction * bend;
  const cp2x = target.x - direction * bend;
  const cp1y = source.y;
  const cp2y = target.y;
  ctx.save();
  ctx.strokeStyle = hexToRgba(color, active ? 0.86 : muted ? 0.1 : 0.46);
  ctx.lineWidth = active ? 3.4 + link.exposure / 22 : link.depth === 2 ? 1.4 + link.exposure / 38 : 2 + link.exposure / 32;
  ctx.setLineDash(link.depth === 2 ? [6, 8] : []);
  ctx.shadowColor = color;
  ctx.shadowBlur = active ? 12 : 0;
  ctx.beginPath();
  ctx.moveTo(source.x, source.y);
  ctx.bezierCurveTo(cp1x, cp1y, cp2x, cp2y, target.x, target.y);
  ctx.stroke();
  if (active) {
    const t = (performance.now() / 1100) % 1;
    const pulseX = Math.pow(1 - t, 3) * source.x + 3 * Math.pow(1 - t, 2) * t * cp1x + 3 * (1 - t) * t * t * cp2x + t * t * t * target.x;
    const pulseY = Math.pow(1 - t, 3) * source.y + 3 * Math.pow(1 - t, 2) * t * cp1y + 3 * (1 - t) * t * t * cp2y + t * t * t * target.y;
    ctx.fillStyle = "#f5f8ff";
    ctx.beginPath();
    ctx.arc(pulseX, pulseY, 4.2, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

function drawNetworkNode(ctx, node, active, muted) {
  const color = contagionColor(node.risk);
  const radius = active ? node.r + 3 : node.r;
  ctx.save();
  ctx.shadowColor = color;
  ctx.shadowBlur = active ? 18 : muted ? 0 : 7;
  ctx.globalAlpha = muted ? 0.36 : 1;
  const gradient = ctx.createRadialGradient(
    node.x - radius * 0.32,
    node.y - radius * 0.32,
    2,
    node.x,
    node.y,
    radius * 1.1
  );
  gradient.addColorStop(0, hexToRgba(color, node.role === "center" ? 0.92 : 0.84));
  gradient.addColorStop(0.48, hexToRgba(color, node.role.endsWith("2") ? 0.34 : 0.48));
  gradient.addColorStop(1, "rgba(18, 22, 33, 0.96)");
  ctx.fillStyle = gradient;
  ctx.strokeStyle = active ? "rgba(255, 255, 255, 0.9)" : hexToRgba(color, 0.68);
  ctx.lineWidth = active ? 2.6 : 1.4;
  ctx.beginPath();
  ctx.arc(node.x, node.y, radius, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = "rgba(3, 9, 20, 0.46)";
  ctx.beginPath();
  ctx.arc(node.x - radius * 0.25, node.y - radius * 0.25, Math.max(3, radius * 0.26), 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
  if (active || node.role === "center" || !node.role.endsWith("2")) drawNetworkLabel(ctx, node, muted);
}

function drawNetworkGraph() {
  if (!els.networkCanvas) return;
  resizeNetworkCanvas();
  const canvas = els.networkCanvas;
  const ctx = canvas.getContext("2d");
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const company = FLOW_DATA[state.company];
  const graph = buildNetworkGraph(company);
  const positions = layoutNetworkGraph(graph, width, height);
  const active = activeNetworkState(graph);
  const hasActive = active.keys.size > 0 || active.linkIds.size > 0;
  const columns = [
    ["Supplier suppliers", 0.09],
    ["Direct dependencies", 0.29],
    [company.ticker, 0.5],
    ["Buyer and finance links", 0.71],
    ["Partner networks", 0.91]
  ];

  ctx.clearRect(0, 0, width, height);
  ctx.save();
  ctx.globalCompositeOperation = "lighter";
  const glow = ctx.createRadialGradient(width / 2, height / 2, 20, width / 2, height / 2, Math.min(width, height) * 0.62);
  glow.addColorStop(0, "rgba(121, 239, 255, 0.12)");
  glow.addColorStop(0.5, "rgba(69, 182, 255, 0.04)");
  glow.addColorStop(1, "rgba(0, 0, 0, 0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, width, height);
  ctx.restore();

  columns.forEach(([label, xRatio]) => {
    ctx.fillStyle = "rgba(121, 239, 255, 0.72)";
    ctx.font = "700 10px Inter, sans-serif";
    ctx.textAlign = "center";
    ctx.letterSpacing = "0px";
    ctx.fillText(label.toUpperCase(), width * xRatio, 26);
    ctx.strokeStyle = "rgba(114, 162, 255, 0.08)";
    ctx.beginPath();
    ctx.moveTo(width * xRatio, 44);
    ctx.lineTo(width * xRatio, height - 38);
    ctx.stroke();
  });
  drawNetworkRiskLegend(ctx, width);

  state.network.screenLinks = [];
  graph.links.forEach((link) => {
    const source = positions.get(link.source);
    const target = positions.get(link.target);
    if (!source || !target) return;
    const linkActive = active.linkIds.has(link.id) || active.linkIds.has(link.primaryLinkId);
    const muted = hasActive && !linkActive;
    drawNetworkLink(ctx, link, source, target, linkActive, muted);
    state.network.screenLinks.push({
      id: link.id,
      primaryLinkId: link.primaryLinkId,
      source: link.source,
      target: link.target,
      detail: link.detail,
      type: link.type,
      exposure: link.exposure,
      risk: link.risk,
      contribution: link.contribution,
      x1: source.x,
      y1: source.y,
      x2: target.x,
      y2: target.y
    });
  });

  state.network.screenNodes = Array.from(positions.values()).map((node) => ({
    key: node.key,
    label: node.label,
    detail: node.detail,
    tier: node.tier,
    role: node.role,
    x: node.x,
    y: node.y,
    r: node.r,
    risk: node.risk,
    exposure: node.exposure,
    primaryLinkId: node.primaryLinkId
  }));

  state.network.screenNodes.forEach((node) => {
    const nodeActive = active.keys.has(node.key);
    const muted = hasActive && !nodeActive;
    drawNetworkNode(ctx, node, nodeActive, muted);
  });
}

function nodeAtCanvasPoint(x, y) {
  return state.network.screenNodes.find((node) => {
    const dx = x - node.x;
    const dy = y - node.y;
    return Math.sqrt(dx * dx + dy * dy) <= node.r + 10;
  });
}

function distanceToSegment(px, py, x1, y1, x2, y2) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  if (dx === 0 && dy === 0) return Math.sqrt((px - x1) ** 2 + (py - y1) ** 2);
  const t = clamp(((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy), 0, 1);
  const x = x1 + t * dx;
  const y = y1 + t * dy;
  return Math.sqrt((px - x) ** 2 + (py - y) ** 2);
}

function linkAtCanvasPoint(x, y) {
  return state.network.screenLinks.find((link) => distanceToSegment(x, y, link.x1, link.y1, link.x2, link.y2) < 12);
}

function networkPointerPosition(event) {
  const rect = els.networkCanvas.getBoundingClientRect();
  return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

function updateNetworkTooltip(event, target) {
  if (!target) {
    els.networkTooltip.style.display = "none";
    return;
  }
  const rect = els.networkCanvas.getBoundingClientRect();
  const isLink = Boolean(target.source && target.target);
  els.networkTooltip.style.display = "block";
  els.networkTooltip.style.left = `${clamp(event.clientX - rect.left + 14, 12, Math.max(12, rect.width - 310))}px`;
  els.networkTooltip.style.top = `${Math.max(event.clientY - rect.top - 8, 12)}px`;
  els.networkTooltip.innerHTML = isLink
    ? `<strong>${target.source} to ${target.target}</strong>${contagionLabel(target.risk)} | exposure ${money(target.exposure)} | risk ${percent(target.risk)}<br>${target.detail}`
    : `<strong>${target.label}</strong>${target.tier} | ${contagionLabel(target.risk)} | risk ${percent(target.risk)}<br>${target.detail}`;
}

function strongestLinkForNode(nodeKey) {
  const company = FLOW_DATA[state.company];
  const graph = buildNetworkGraph(company);
  if (nodeKey === company.ticker) return visibleLinks(company).slice().sort((a, b) => b.contribution - a.contribution)[0];
  const graphLink = graph.links
    .filter((link) => link.source === nodeKey || link.target === nodeKey)
    .sort((a, b) => b.risk - a.risk || b.contribution - a.contribution)[0];
  if (!graphLink) return null;
  return company.links.find((link) => link.id === graphLink.primaryLinkId) || null;
}

function focusNetworkNode(nodeKey) {
  state.network.selectedNodeKey = nodeKey;
  const link = strongestLinkForNode(nodeKey);
  if (link) state.selectedLinkId = link.id;
  updateAll();
}

function updateNetworkStats() {
  const company = FLOW_DATA[state.company];
  const graph = buildNetworkGraph(company);
  const highlighted = state.network.hoveredNodeKey || state.network.selectedNodeKey || company.ticker;
  els.networkBadge.textContent = `${graph.nodes.length} nodes`;
  els.networkLinkCount.textContent = String(graph.links.length);
  els.selectedNetworkNode.textContent = highlighted === company.ticker ? company.ticker : highlighted;
}

function showTooltip(event, link) {
  const shell = els.sankeyChart.parentElement;
  const rect = shell.getBoundingClientRect();
  els.flowTooltip.style.display = "block";
  els.flowTooltip.style.left = `${clamp(event.clientX - rect.left + 16, 12, Math.max(12, rect.width - 320))}px`;
  els.flowTooltip.style.top = `${Math.max(event.clientY - rect.top - 18, 12)}px`;
  els.flowTooltip.innerHTML = `
    <strong>${link.source} to ${link.target}</strong>
    ${typeLabel(link.type)} | exposure ${money(link.exposure)} | risk ${percent(link.risk)}
  `;
}

function hideTooltip() {
  els.flowTooltip.style.display = "none";
}

function selectLink(linkId) {
  state.selectedLinkId = linkId;
  const company = FLOW_DATA[state.company];
  const link = company.links.find((item) => item.id === linkId);
  if (link) state.network.selectedNodeKey = link.side === "in" ? link.source : link.target;
  updateAll();
}

function selectedLink() {
  const company = FLOW_DATA[state.company];
  return company.links.find((link) => link.id === state.selectedLinkId) || visibleLinks(company)[0] || company.links[0];
}

function getQuestionLink(question) {
  const company = FLOW_DATA[state.company];
  if (question === "upstream") {
    return company.links.filter((link) => link.side === "in").sort((a, b) => b.dependency - a.dependency)[0];
  }
  if (question === "buyer") {
    return company.links.filter((link) => link.side === "out").sort((a, b) => b.risk - a.risk)[0];
  }
  if (question === "liquidity") {
    return company.links.filter((link) => link.type === "financial").sort((a, b) => b.risk - a.risk)[0];
  }
  return company.links.slice().sort((a, b) => b.contribution - a.contribution)[0];
}

function updateCompanyOptions() {
  els.companySelect.innerHTML = "";
  Object.values(FLOW_DATA).forEach((company) => {
    const option = document.createElement("option");
    option.value = company.ticker;
    option.textContent = `${company.ticker} - ${company.name}`;
    els.companySelect.appendChild(option);
  });
  els.companySelect.value = state.company;
}

function updateSummary() {
  const company = FLOW_DATA[state.company];
  const links = visibleLinks(company);
  const exposure = links.reduce((sum, link) => sum + link.exposure, 0);
  const supplier = getQuestionLink("upstream");
  const buyer = getQuestionLink("buyer");
  const liquidity = getQuestionLink("liquidity");
  const driver = getQuestionLink("driver");

  els.selectedTicker.textContent = company.ticker;
  els.networkExposure.textContent = money(exposure);
  els.explainedScore.textContent = percent(company.explained);
  els.chartTitle.textContent = `${company.ticker} relationship map`;
  els.chartSubtitle.textContent = "Thickness represents exposure size. Color follows the selected lens.";
  els.lensBadge.textContent = state.mode === "all" ? "All flows" : state.mode === "contagion" ? "Contagion risk" : typeLabel(state.mode);
  els.visibleCount.textContent = `${links.length} links`;
  els.fragilityScore.textContent = company.score;
  els.scoreNarrative.textContent = company.narrative;
  els.largestSupplier.textContent = supplier.source;
  els.fragileChannel.textContent = buyer.target;
  els.liquidityPath.textContent = liquidity.source === company.ticker ? liquidity.target : liquidity.source;
  els.scoreDriver.textContent = driver.side === "in" ? driver.source : driver.target;
  els.exposureFloorValue.textContent = money(state.exposureFloor);

  els.scoreCard.classList.remove("level-stable", "level-watch", "level-high");
  els.scoreCard.classList.add(company.score >= 70 ? "level-high" : company.score >= 55 ? "level-watch" : "level-stable");
}

function updateSelectedFlow() {
  const link = selectedLink();
  if (!link) return;
  const risk = riskClass(link.risk);
  els.selectedFlowTitle.textContent = `${link.source} to ${link.target}`;
  els.selectedFlowNote.textContent = link.note;
  els.selectedExposure.textContent = money(link.exposure);
  els.selectedDependency.textContent = percent(link.dependency);
  els.selectedConcentration.textContent = percent(link.concentration);
  els.selectedContribution.textContent = `${link.contribution} pts`;
  els.selectedRiskChip.textContent = `${risk} risk`;
  els.selectedRiskChip.className = `risk-chip ${risk}`;
}

function updateRelationshipRows() {
  const company = FLOW_DATA[state.company];
  const links = visibleLinks(company).slice().sort((a, b) => b.contribution - a.contribution);
  els.relationshipRows.innerHTML = "";

  if (!links.length) {
    const empty = document.createElement("p");
    empty.className = "selected-note";
    empty.textContent = "No links match the current exposure floor and lens.";
    els.relationshipRows.appendChild(empty);
    return;
  }

  links.forEach((link) => {
    const button = document.createElement("button");
    const risk = riskClass(link.risk);
    button.type = "button";
    button.className = `relationship-row ${state.selectedLinkId === link.id ? "active" : ""}`;
    button.innerHTML = `
      <div class="relationship-copy">
        <strong>${link.source} to ${link.target}</strong>
        <span>${typeLabel(link.type)} | ${money(link.exposure)} exposure | ${link.contribution} score pts</span>
      </div>
      <span class="row-score ${risk}">${percent(link.risk)}</span>
    `;
    button.addEventListener("click", () => selectLink(link.id));
    els.relationshipRows.appendChild(button);
  });
}

function updateDriverBars() {
  const company = FLOW_DATA[state.company];
  const totals = company.links.reduce((acc, link) => {
    acc[link.type] = (acc[link.type] || 0) + link.contribution;
    return acc;
  }, {});
  const max = Math.max(...Object.values(totals), 1);
  els.driverBars.innerHTML = "";

  Object.entries(totals)
    .sort((a, b) => b[1] - a[1])
    .forEach(([type, value]) => {
      const row = document.createElement("div");
      row.className = "driver-row";
      row.innerHTML = `
        <div class="driver-meta">
          <span>${typeLabel(type)}</span>
          <strong>${value} pts</strong>
        </div>
        <div class="driver-track">
          <div class="driver-fill" style="width:${(value / max) * 100}%; background:${TYPE_COLORS[type]}"></div>
        </div>
      `;
      els.driverBars.appendChild(row);
    });
}

function updateLegend() {
  const items = state.mode === "contagion"
    ? [
        ["Low contagion risk", "#32e397"],
        ["Medium contagion risk", "#ffba59"],
        ["High contagion risk", "#ff5a7f"]
      ]
    : [
        ["Operational flow", TYPE_COLORS.operational],
        ["Financial flow", TYPE_COLORS.financial],
        ["Contagion signal", TYPE_COLORS.contagion]
      ];
  els.legendRow.innerHTML = items.map(([label, color]) => `
    <span class="legend-pill"><span class="legend-swatch" style="background:${color}"></span>${label}</span>
  `).join("");
}

function updateSegments() {
  document.querySelectorAll(".segment").forEach((button) => {
    button.classList.toggle("active", button.dataset.mode === state.mode);
  });
}

function updateAll() {
  updateSummary();
  updateSegments();
  updateLegend();
  drawChart();
  updateNetworkStats();
  drawNetworkGraph();
  updateSelectedFlow();
  updateRelationshipRows();
  updateDriverBars();
}

function bindEvents() {
  els.companySelect.addEventListener("change", () => {
    state.company = els.companySelect.value;
    state.selectedLinkId = null;
    state.network.selectedNodeKey = state.company;
    updateAll();
  });

  document.querySelectorAll(".segment").forEach((button) => {
    button.addEventListener("click", () => {
      state.mode = button.dataset.mode;
      state.selectedLinkId = null;
      state.network.selectedNodeKey = state.company;
      updateAll();
    });
  });

  els.exposureFloor.addEventListener("input", () => {
    state.exposureFloor = Number(els.exposureFloor.value);
    state.selectedLinkId = null;
    state.network.selectedNodeKey = state.company;
    updateAll();
  });

  document.querySelectorAll(".answer-card").forEach((button) => {
    button.addEventListener("click", () => {
      const link = getQuestionLink(button.dataset.question);
      if (link) selectLink(link.id);
    });
  });

  els.resetView.addEventListener("click", () => {
    state.company = "AAPL";
    state.mode = "all";
    state.exposureFloor = 0;
    state.selectedLinkId = null;
    state.network.hoveredNodeKey = null;
    state.network.hoveredLinkId = null;
    state.network.selectedNodeKey = "AAPL";
    els.companySelect.value = state.company;
    els.exposureFloor.value = "0";
    updateAll();
  });

  bindNetworkEvents();
}

function bindNetworkEvents() {
  els.networkCanvas.addEventListener("pointermove", (event) => {
    const position = networkPointerPosition(event);
    const hoveredNode = nodeAtCanvasPoint(position.x, position.y);
    const hoveredLink = hoveredNode ? null : linkAtCanvasPoint(position.x, position.y);
    state.network.hoveredNodeKey = hoveredNode ? hoveredNode.key : null;
    state.network.hoveredLinkId = hoveredLink ? hoveredLink.id : null;
    els.networkCanvas.classList.toggle("is-hot", Boolean(hoveredNode || hoveredLink));
    updateNetworkTooltip(event, hoveredNode || hoveredLink);
    updateNetworkStats();
    drawNetworkGraph();
  });

  els.networkCanvas.addEventListener("click", (event) => {
    const position = networkPointerPosition(event);
    const node = nodeAtCanvasPoint(position.x, position.y);
    const link = node ? null : linkAtCanvasPoint(position.x, position.y);
    if (node) {
      focusNetworkNode(node.key);
      return;
    }
    if (link) {
      state.selectedLinkId = link.primaryLinkId;
      state.network.selectedNodeKey = link.target;
      updateAll();
    }
  });

  els.networkCanvas.addEventListener("mouseleave", () => {
    state.network.hoveredNodeKey = null;
    state.network.hoveredLinkId = null;
    els.networkTooltip.style.display = "none";
    els.networkCanvas.classList.remove("is-hot");
    updateNetworkStats();
    drawNetworkGraph();
  });

  els.clearNetworkFocus.addEventListener("click", () => {
    state.selectedLinkId = null;
    state.network.hoveredNodeKey = null;
    state.network.hoveredLinkId = null;
    state.network.selectedNodeKey = state.company;
    updateAll();
  });

  els.focusCentralNode.addEventListener("click", () => {
    state.network.selectedNodeKey = state.company;
    state.network.hoveredNodeKey = null;
    state.network.hoveredLinkId = null;
    updateAll();
  });
}

function initNetworkLoop() {
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  window.addEventListener("resize", drawNetworkGraph);

  function tick() {
    if (!reducedMotion) {
      drawNetworkGraph();
    }
    requestAnimationFrame(tick);
  }

  tick();
}

function initDust() {
  const canvas = document.getElementById("dustCanvas");
  const ctx = canvas.getContext("2d");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const particles = Array.from({ length: 74 }, (_, index) => ({
    x: (index * 137) % window.innerWidth,
    y: (index * 89) % window.innerHeight,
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
    "selectedTicker",
    "networkExposure",
    "explainedScore",
    "chartTitle",
    "chartSubtitle",
    "lensBadge",
    "sankeyChart",
    "flowTooltip",
    "legendRow",
    "networkBadge",
    "networkCanvas",
    "networkTooltip",
    "clearNetworkFocus",
    "focusCentralNode",
    "selectedNetworkNode",
    "networkLinkCount",
    "scoreCard",
    "fragilityScore",
    "scoreNarrative",
    "largestSupplier",
    "fragileChannel",
    "liquidityPath",
    "scoreDriver",
    "exposureFloor",
    "exposureFloorValue",
    "visibleCount",
    "relationshipRows",
    "selectedFlowTitle",
    "selectedFlowNote",
    "selectedRiskChip",
    "selectedExposure",
    "selectedDependency",
    "selectedConcentration",
    "selectedContribution",
    "driverBars",
    "resetView"
  ].forEach((id) => {
    els[id] = document.getElementById(id);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  cacheElements();
  updateCompanyOptions();
  bindEvents();
  updateAll();
  initNetworkLoop();
  initDust();
});
