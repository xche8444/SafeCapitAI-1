
const CURRENT_YEAR = 2026;
const YEARS = Array.from({ length: 10 }, (_, index) => 2017 + index);

const COUNTRY_MARKETS = [
  {
    name: "Australia",
    lat: -25.2744,
    lon: 133.7751,
    companies: [
      { name: "Southern Cross Systems", sector: "Technology", riskBias: 0.10 },
      { name: "Tasman Ridge Metals", sector: "Materials", riskBias: 0.18 },
      { name: "Coral Meridian Bank", sector: "Finance", riskBias: -0.04 }
    ]
  },
  {
    name: "Brazil",
    lat: -14.235,
    lon: -51.9253,
    companies: [
      { name: "Amazonia Nexus Logistics", sector: "Logistics", riskBias: 0.05 },
      { name: "Rio Vista Materials", sector: "Materials", riskBias: 0.12 },
      { name: "Atlantic Pulse Digital", sector: "Technology", riskBias: 0.08 }
    ]
  },
  {
    name: "Canada",
    lat: 56.1304,
    lon: -106.3468,
    companies: [
      { name: "NorthPeak Energy", sector: "Energy", riskBias: 0.11 },
      { name: "Maple Arc Telecom", sector: "Telecommunications", riskBias: 0.03 },
      { name: "Aurora Ledger Capital", sector: "Finance", riskBias: -0.02 }
    ]
  },
  {
    name: "China",
    lat: 35.8617,
    lon: 104.1954,
    companies: [
      { name: "Jade Harbor Manufacturing", sector: "Manufacturing", riskBias: 0.07 },
      { name: "Dragon Wave Commerce", sector: "Consumer", riskBias: 0.10 },
      { name: "Pearl Metric Tech", sector: "Technology", riskBias: 0.09 }
    ]
  },
  {
    name: "France",
    lat: 46.2276,
    lon: 2.2137,
    companies: [
      { name: "Lumiere Mobility", sector: "Industrials", riskBias: 0.03 },
      { name: "Hexagon Sante Holdings", sector: "Healthcare", riskBias: -0.06 },
      { name: "Seine Crest Finance", sector: "Finance", riskBias: 0.00 }
    ]
  },
  {
    name: "Germany",
    lat: 51.1657,
    lon: 10.4515,
    companies: [
      { name: "Rheinwerk Industrial", sector: "Manufacturing", riskBias: 0.05 },
      { name: "Vector Autobahn Components", sector: "Industrials", riskBias: 0.07 },
      { name: "Nordkern Analytics", sector: "Technology", riskBias: -0.02 }
    ]
  },
  {
    name: "Hong Kong",
    lat: 22.3193,
    lon: 114.1694,
    companies: [
      { name: "Victoria Harbor Finance", sector: "Finance", riskBias: 0.04 },
      { name: "Pearl Orbit Retail", sector: "Consumer", riskBias: 0.06 },
      { name: "East Gate Properties", sector: "Real Estate", riskBias: 0.16 }
    ]
  },
  {
    name: "India",
    lat: 20.5937,
    lon: 78.9629,
    companies: [
      { name: "Indus Matrix Services", sector: "Technology", riskBias: 0.04 },
      { name: "Monsoon Grid Power", sector: "Energy", riskBias: 0.13 },
      { name: "Lotus Capital Markets", sector: "Finance", riskBias: 0.05 }
    ]
  },
  {
    name: "Italy",
    lat: 41.8719,
    lon: 12.5674,
    companies: [
      { name: "Azzurra Fashion Group", sector: "Consumer", riskBias: 0.09 },
      { name: "Torino Drive Systems", sector: "Manufacturing", riskBias: 0.06 },
      { name: "Mediterraneo Banca", sector: "Finance", riskBias: 0.08 }
    ]
  },
  {
    name: "Japan",
    lat: 36.2048,
    lon: 138.2529,
    companies: [
      { name: "Sakura Robotics", sector: "Technology", riskBias: -0.03 },
      { name: "Pacific Circuit Holdings", sector: "Manufacturing", riskBias: 0.02 },
      { name: "Shinano Bank", sector: "Finance", riskBias: 0.01 }
    ]
  },
  {
    name: "Mexico",
    lat: 23.6345,
    lon: -102.5528,
    companies: [
      { name: "Azteca Logistics", sector: "Logistics", riskBias: 0.08 },
      { name: "Monterrey Steel Works", sector: "Materials", riskBias: 0.14 },
      { name: "Sol Nube Telecom", sector: "Telecommunications", riskBias: 0.05 }
    ]
  },
  {
    name: "Netherlands",
    lat: 52.1326,
    lon: 5.2913,
    companies: [
      { name: "Delta Port Energy", sector: "Energy", riskBias: 0.03 },
      { name: "Canal Flow Payments", sector: "Finance", riskBias: -0.01 },
      { name: "Tulip Grid Semiconductors", sector: "Technology", riskBias: 0.04 }
    ]
  },
  {
    name: "Saudi Arabia",
    lat: 23.8859,
    lon: 45.0792,
    companies: [
      { name: "Desert Arc Petrochem", sector: "Energy", riskBias: 0.18 },
      { name: "Riyadh Digital Finance", sector: "Finance", riskBias: 0.03 },
      { name: "Red Sea Logistics", sector: "Logistics", riskBias: 0.06 }
    ]
  },
  {
    name: "Singapore",
    lat: 1.3521,
    lon: 103.8198,
    companies: [
      { name: "Lion City Capital", sector: "Finance", riskBias: -0.03 },
      { name: "Strait Core Shipping", sector: "Logistics", riskBias: 0.05 },
      { name: "Orchid Cloud Systems", sector: "Technology", riskBias: 0.00 }
    ]
  },
  {
    name: "South Africa",
    lat: -30.5595,
    lon: 22.9375,
    companies: [
      { name: "Cape Meridian Mining", sector: "Materials", riskBias: 0.16 },
      { name: "Savanna Retail Bank", sector: "Finance", riskBias: 0.07 },
      { name: "Johannes Grid Power", sector: "Energy", riskBias: 0.12 }
    ]
  },
  {
    name: "South Korea",
    lat: 35.9078,
    lon: 127.7669,
    companies: [
      { name: "Han River Semicon", sector: "Technology", riskBias: 0.02 },
      { name: "Seoul Mobility Tech", sector: "Industrials", riskBias: 0.04 },
      { name: "Blue Tiger Finance", sector: "Finance", riskBias: 0.01 }
    ]
  },
  {
    name: "Spain",
    lat: 40.4637,
    lon: -3.7492,
    companies: [
      { name: "Iberia Renewables", sector: "Energy", riskBias: 0.07 },
      { name: "Catalan Network Services", sector: "Technology", riskBias: 0.02 },
      { name: "SolMar Banking Group", sector: "Finance", riskBias: 0.04 }
    ]
  },
  {
    name: "Switzerland",
    lat: 46.8182,
    lon: 8.2275,
    companies: [
      { name: "Alpine Precision Pharma", sector: "Healthcare", riskBias: -0.05 },
      { name: "Helvetic Wealth Systems", sector: "Finance", riskBias: -0.02 },
      { name: "Lakeside MedTech", sector: "Technology", riskBias: -0.01 }
    ]
  },
  {
    name: "Turkey",
    lat: 38.9637,
    lon: 35.2433,
    companies: [
      { name: "Anatolia Industrial", sector: "Industrials", riskBias: 0.11 },
      { name: "Bosphorus Payments", sector: "Finance", riskBias: 0.09 },
      { name: "Marmara Energy", sector: "Energy", riskBias: 0.15 }
    ]
  },
  {
    name: "United Arab Emirates",
    lat: 23.4241,
    lon: 53.8478,
    companies: [
      { name: "Falcon Horizon Holdings", sector: "Real Estate", riskBias: 0.17 },
      { name: "Desert Marina Logistics", sector: "Logistics", riskBias: 0.06 },
      { name: "Gulf Vertex Bank", sector: "Finance", riskBias: 0.03 }
    ]
  },
  {
    name: "United Kingdom",
    lat: 55.3781,
    lon: -3.4360,
    companies: [
      { name: "Sterling Grid Analytics", sector: "Technology", riskBias: 0.01 },
      { name: "North Sea Capital", sector: "Finance", riskBias: 0.02 },
      { name: "Crown BioTech", sector: "Healthcare", riskBias: -0.04 }
    ]
  },
  {
    name: "United States",
    lat: 37.0902,
    lon: -95.7129,
    companies: [
      { name: "Blue Ridge Cloud", sector: "Technology", riskBias: 0.04 },
      { name: "Liberty Industrial Finance", sector: "Finance", riskBias: 0.13 },
      { name: "Pacific Quantum Energy", sector: "Energy", riskBias: 0.09 }
    ]
  }
];

const SECTOR_PROFILES = {
  Technology: { assetMin: 52, assetMax: 132, leverageBase: 0.42, intangibleBase: 0.36, liquidityBase: 1.42, volatility: 0.18, inventoryBase: 0.05, ppeBase: 0.14, receivablesBase: 0.12 },
  Manufacturing: { assetMin: 88, assetMax: 172, leverageBase: 0.58, intangibleBase: 0.16, liquidityBase: 1.07, volatility: 0.14, inventoryBase: 0.14, ppeBase: 0.28, receivablesBase: 0.11 },
  Finance: { assetMin: 138, assetMax: 272, leverageBase: 0.72, intangibleBase: 0.12, liquidityBase: 1.05, volatility: 0.16, inventoryBase: 0.01, ppeBase: 0.05, receivablesBase: 0.18 },
  Energy: { assetMin: 96, assetMax: 228, leverageBase: 0.64, intangibleBase: 0.10, liquidityBase: 1.02, volatility: 0.19, inventoryBase: 0.07, ppeBase: 0.36, receivablesBase: 0.10 },
  Healthcare: { assetMin: 48, assetMax: 124, leverageBase: 0.46, intangibleBase: 0.24, liquidityBase: 1.38, volatility: 0.12, inventoryBase: 0.06, ppeBase: 0.18, receivablesBase: 0.12 },
  Logistics: { assetMin: 36, assetMax: 96, leverageBase: 0.55, intangibleBase: 0.10, liquidityBase: 1.16, volatility: 0.13, inventoryBase: 0.04, ppeBase: 0.24, receivablesBase: 0.12 },
  Consumer: { assetMin: 44, assetMax: 118, leverageBase: 0.50, intangibleBase: 0.15, liquidityBase: 1.22, volatility: 0.12, inventoryBase: 0.12, ppeBase: 0.16, receivablesBase: 0.10 },
  Industrials: { assetMin: 72, assetMax: 156, leverageBase: 0.57, intangibleBase: 0.13, liquidityBase: 1.10, volatility: 0.14, inventoryBase: 0.09, ppeBase: 0.26, receivablesBase: 0.12 },
  Telecommunications: { assetMin: 62, assetMax: 136, leverageBase: 0.63, intangibleBase: 0.21, liquidityBase: 0.98, volatility: 0.12, inventoryBase: 0.03, ppeBase: 0.28, receivablesBase: 0.12 },
  RealEstate: { assetMin: 92, assetMax: 184, leverageBase: 0.74, intangibleBase: 0.08, liquidityBase: 0.87, volatility: 0.15, inventoryBase: 0.02, ppeBase: 0.48, receivablesBase: 0.08 },
  "Real Estate": { assetMin: 92, assetMax: 184, leverageBase: 0.74, intangibleBase: 0.08, liquidityBase: 0.87, volatility: 0.15, inventoryBase: 0.02, ppeBase: 0.48, receivablesBase: 0.08 },
  Materials: { assetMin: 82, assetMax: 176, leverageBase: 0.61, intangibleBase: 0.09, liquidityBase: 1.03, volatility: 0.18, inventoryBase: 0.11, ppeBase: 0.30, receivablesBase: 0.10 }
};

const state = {
  globalYear: CURRENT_YEAR,
  detailYear: CURRENT_YEAR,
  globalSearch: "",
  sector: "All Industries",
  asset: "All Sizes",
  fragilityMin: 0,
  countryId: null,
  drawerOpen: false,
  countrySearch: "",
  countrySector: "All Industries",
  countryAsset: "All Sizes",
  selectedCompanyId: null,
  ledgerOpen: {
    assets: true,
    liabilities: true,
    equity: false
  }
};

const dom = {
  heroSearch: document.getElementById("heroSearch"),
  heroSearchBtn: document.getElementById("heroSearchBtn"),
  heroAction: document.getElementById("heroAction"),
  globalSearch: document.getElementById("globalSearch"),
  yearFilter: document.getElementById("yearFilter"),
  sectorFilter: document.getElementById("sectorFilter"),
  assetFilter: document.getElementById("assetFilter"),
  fragilityFilter: document.getElementById("fragilityFilter"),
  fragilityValue: document.getElementById("fragilityValue"),
  kpiCompanies: document.getElementById("kpiCompanies"),
  kpiCompaniesSub: document.getElementById("kpiCompaniesSub"),
  kpiHighRisk: document.getElementById("kpiHighRisk"),
  kpiHighRiskLabel: document.getElementById("kpiHighRiskLabel"),
  kpiHighRiskSub: document.getElementById("kpiHighRiskSub"),
  kpiConfidence: document.getElementById("kpiConfidence"),
  kpiConfidenceSub: document.getElementById("kpiConfidenceSub"),
  masterGrid: document.getElementById("masterGrid"),
  selectedCountryPill: document.getElementById("selectedCountryPill"),
  detailCompanyTitle: document.getElementById("detailCompanyTitle"),
  detailCompanyMeta: document.getElementById("detailCompanyMeta"),
  activeYearLabel: document.getElementById("activeYearLabel"),
  scoreColumn: document.getElementById("scoreColumn"),
  scoreValue: document.getElementById("scoreValue"),
  confidenceText: document.getElementById("confidenceText"),
  confidenceWarning: document.getElementById("confidenceWarning"),
  aiInsight: document.getElementById("aiInsight"),
  reasonKeys: document.getElementById("reasonKeys"),
  historyChart: document.getElementById("historyChart"),
  yearSlider: document.getElementById("yearSlider"),
  sliderReadout: document.getElementById("sliderReadout"),
  sliderTicks: document.getElementById("sliderTicks"),
  balanceChart: document.getElementById("balanceChart"),
  balanceSummary: document.getElementById("balanceSummary"),
  ledgerTable: document.getElementById("ledgerTable"),
  detailView: document.getElementById("detailView"),
  masterSection: document.getElementById("masterSection"),
  countryDrawer: document.getElementById("countryDrawer"),
  drawerClose: document.getElementById("drawerClose"),
  countryTitle: document.getElementById("countryTitle"),
  countrySubtitle: document.getElementById("countrySubtitle"),
  countryCompanySearch: document.getElementById("countryCompanySearch"),
  countrySectorFilter: document.getElementById("countrySectorFilter"),
  countryAssetFilter: document.getElementById("countryAssetFilter"),
  countryCompanyList: document.getElementById("countryCompanyList"),
  globeCanvas: document.getElementById("globeCanvas"),
  globeTooltip: document.getElementById("globeTooltip"),
  globeCountryList: document.getElementById("globeCountryList"),
  dustCanvas: document.getElementById("dustCanvas")
};

const ASSET_FILTERS = [
  { label: "All Sizes", test: () => true },
  { label: "Under $75B", test: value => value < 75 },
  { label: "$75B–$150B", test: value => value >= 75 && value <= 150 },
  { label: "Over $150B", test: value => value > 150 }
];

const ui = {
  allCompanies: [],
  companyMap: new Map(),
  countryMap: new Map(),
  globe: null,
  dust: null
};

function slugify(value) {
  return value
    .toLowerCase()
    .replace(/&/g, "and")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

function hashString(input) {
  let hash = 2166136261;
  for (let i = 0; i < input.length; i += 1) {
    hash ^= input.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a += 0x6D2B79F5;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

function round(value, digits = 0) {
  return Number(value.toFixed(digits));
}

function formatBillions(value) {
  return `$${value.toFixed(1)}B`;
}

function formatPercent(value, digits = 0) {
  return `${(value * 100).toFixed(digits)}%`;
}

function formatPercentValue(value, digits = 0) {
  return `${value.toFixed(digits)}%`;
}

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function riskLevel(score) {
  if (score >= 80) return "high";
  if (score >= 60) return "elevated";
  if (score >= 40) return "watch";
  return "stable";
}

function confidenceLevel(value) {
  if (value >= 85) return "High";
  if (value >= 70) return "Solid";
  if (value >= 50) return "Moderate";
  return "Low";
}

function riskHue(score) {
  return Math.max(0, 120 - Math.min(score, 100) * 1.15);
}

function scorePillMarkup(score) {
  const hue = riskHue(score);
  const background = `linear-gradient(90deg, hsla(${hue}, 88%, 56%, 0.18), hsla(${hue}, 88%, 56%, 0.62))`;
  const border = `hsla(${hue}, 92%, 65%, 0.28)`;
  return `<span class="score-pill" style="background:${background}; border:1px solid ${border};">${Math.round(score)}</span>`;
}

function assetBucketLabel(value) {
  if (value < 75) return "Under $75B";
  if (value <= 150) return "$75B–$150B";
  return "Over $150B";
}

function sparklineMarkup(values, activeValue) {
  const w = 110;
  const h = 36;
  const pad = 4;
  const min = Math.min(...values) - 5;
  const max = Math.max(...values) + 5;
  const points = values.map((value, index) => {
    const x = pad + ((w - pad * 2) * index) / Math.max(1, values.length - 1);
    const y = h - pad - ((value - min) / Math.max(1, max - min)) * (h - pad * 2);
    return [x, y];
  });
  const path = points.map(([x, y], index) => `${index === 0 ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`).join(" ");
  const hue = riskHue(activeValue);
  const stroke = `hsl(${hue}, 88%, 62%)`;
  const last = points[points.length - 1];
  return `
    <svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true">
      <path d="${path}" fill="none" stroke="${stroke}" stroke-width="2.4" stroke-linecap="round" />
      <circle cx="${last[0].toFixed(2)}" cy="${last[1].toFixed(2)}" r="2.8" fill="${stroke}" />
    </svg>
  `;
}

function buildUniverse() {
  const allCompanies = [];
  COUNTRY_MARKETS.forEach((countryDef, countryIndex) => {
    const countryId = slugify(countryDef.name);
    const country = {
      ...countryDef,
      id: countryId
    };
    ui.countryMap.set(countryId, country);
    country.companies.forEach((companyDef, companyIndex) => {
      const companyId = `${countryId}-${slugify(companyDef.name)}`;
      const company = {
        id: companyId,
        countryId,
        country: country.name,
        lat: country.lat,
        lon: country.lon,
        companyIndex,
        ...companyDef
      };
      company.series = buildSeries(company, countryIndex);
      company.seriesMap = Object.fromEntries(company.series.map(record => [record.year, record]));
      ui.companyMap.set(companyId, company);
      allCompanies.push(company);
    });
  });
  ui.allCompanies = allCompanies;
}

function buildSeries(company, countryIndex) {
  const seed = hashString(`${company.country}|${company.name}|${company.sector}|${countryIndex}`);
  const rand = mulberry32(seed);
  const sectorKey = company.sector in SECTOR_PROFILES ? company.sector : company.sector.replace(/\s+/g, "");
  const profile = SECTOR_PROFILES[sectorKey] || SECTOR_PROFILES[company.sector] || SECTOR_PROFILES.Industrials;
  const baseAssets = profile.assetMin + rand() * (profile.assetMax - profile.assetMin);
  const growth = -0.01 + rand() * 0.05;
  const riskBias = company.riskBias ?? (rand() * 0.36 - 0.12);
  const liquidityBias = rand() * 0.3 - 0.15;
  const coverageGapYear = YEARS[Math.floor(rand() * YEARS.length)];
  const eventYear = YEARS[Math.floor(rand() * YEARS.length)];
  let previousAssets = baseAssets * (0.86 + rand() * 0.16);
  const series = [];

  YEARS.forEach((year, index) => {
    const cyclical = Math.sin(index * 0.84 + rand() * Math.PI) * 0.38 + Math.cos(index * 0.31 + rand() * Math.PI) * 0.18;
    const isolatedShock = year === eventYear ? (0.06 + rand() * 0.14) : 0;
    let assets = previousAssets * (1 + growth + cyclical * 0.024 + isolatedShock * 0.03);
    assets = clamp(assets, profile.assetMin * 0.72, profile.assetMax * 1.65);
    const leverage = clamp(profile.leverageBase + riskBias * 0.34 + cyclical * 0.06 + isolatedShock * 0.18 + index * 0.003, 0.28, 0.9);
    const liquidityCompression = Math.max(0, 1.28 - profile.liquidityBase);
    const currentRatio = clamp(profile.liquidityBase - riskBias * 0.52 - leverage * 0.16 + cyclical * 0.11 - isolatedShock * 0.55 + liquidityBias - liquidityCompression * 0.08, 0.58, 2.18);
    const intangibleRatio = clamp(profile.intangibleBase + riskBias * 0.17 + Math.max(0, growth) * 0.08 + cyclical * 0.02 + (company.sector === "Technology" ? 0.04 : 0), 0.05, 0.58);
    const liabilities = assets * leverage;
    const equity = Math.max(assets - liabilities, assets * 0.08);

    const shortTermShare = clamp(0.18 + rand() * 0.14 + riskBias * 0.12 + Math.max(0, 1.1 - currentRatio) * 0.1 + isolatedShock * 0.18, 0.14, 0.52);
    const shortTermDebt = liabilities * shortTermShare;
    let longTermDebt = liabilities * clamp(0.34 + rand() * 0.18 + riskBias * 0.05, 0.28, 0.64);
    const deferredItems = liabilities * clamp(0.04 + rand() * 0.05, 0.03, 0.11);
    let payables = liabilities * clamp(0.12 + rand() * 0.08, 0.10, 0.24);
    let otherLiabilities = liabilities - shortTermDebt - longTermDebt - deferredItems - payables;

    if (otherLiabilities < liabilities * 0.06) {
      const deficit = liabilities * 0.06 - otherLiabilities;
      longTermDebt = Math.max(liabilities * 0.22, longTermDebt - deficit * 0.6);
      payables = Math.max(liabilities * 0.08, payables - deficit * 0.4);
      otherLiabilities = liabilities - shortTermDebt - longTermDebt - deferredItems - payables;
    }

    const cashWeight = 0.08 + currentRatio * 0.05 - leverage * 0.02 + liquidityBias * 0.04 + rand() * 0.02;
    const receivablesWeight = profile.receivablesBase + rand() * 0.04 + (company.sector === "Finance" ? 0.03 : 0);
    const inventoryWeight = profile.inventoryBase + rand() * 0.05;
    const ppeWeight = profile.ppeBase + rand() * 0.08;
    const intangibleWeight = intangibleRatio * 1.18;
    const otherWeight = 0.07 + rand() * 0.05;
    const totalWeight = cashWeight + receivablesWeight + inventoryWeight + ppeWeight + intangibleWeight + otherWeight;

    const cash = assets * (cashWeight / totalWeight);
    const receivables = assets * (receivablesWeight / totalWeight);
    const inventory = assets * (inventoryWeight / totalWeight);
    const ppe = assets * (ppeWeight / totalWeight);
    const intangibles = assets * (intangibleWeight / totalWeight);
    const otherAssets = Math.max(0, assets - cash - receivables - inventory - ppe - intangibles);

    const commonEquity = equity * clamp(0.38 + rand() * 0.18, 0.34, 0.64);
    const retainedEarnings = equity * clamp(0.24 + rand() * 0.22, 0.18, 0.42);
    const otherEquity = Math.max(0, equity - commonEquity - retainedEarnings);

    const fragility =
      19 +
      leverage * 40 +
      Math.max(0, 1.35 - currentRatio) * 20 +
      intangibleRatio * 24 +
      shortTermShare * 18 +
      profile.volatility * 19 +
      isolatedShock * 54 +
      riskBias * 26 +
      Math.max(0, cyclical) * 10;

    const coveragePenalty = year === coverageGapYear ? 24 + rand() * 12 : index < 2 ? 6 : 0;
    const confidence =
      79 +
      rand() * 10 -
      coveragePenalty -
      Math.abs(cyclical) * 8 -
      isolatedShock * 35 -
      profile.volatility * 13 -
      Math.max(0, riskBias) * 10 +
      Math.max(0, currentRatio - 1) * 5;

    const fragilityScore = clamp(fragility, 10, 97);
    const confidenceScore = clamp(confidence, 36, 97);

    const record = {
      year,
      assets: round(assets, 1),
      liabilities: round(liabilities, 1),
      equity: round(equity, 1),
      fragility: round(fragilityScore, 0),
      confidence: round(confidenceScore, 0),
      leverage: round(leverage, 3),
      currentRatio: round(currentRatio, 2),
      intangibleRatio: round(intangibleRatio, 3),
      shortTermDebt: round(shortTermDebt, 1),
      longTermDebt: round(longTermDebt, 1),
      totalDebt: round(shortTermDebt + longTermDebt, 1),
      payables: round(payables, 1),
      deferredItems: round(deferredItems, 1),
      otherLiabilities: round(otherLiabilities, 1),
      assetsBreakdown: {
        cash: round(cash, 1),
        receivables: round(receivables, 1),
        inventory: round(inventory, 1),
        ppe: round(ppe, 1),
        intangibles: round(intangibles, 1),
        otherAssets: round(otherAssets, 1)
      },
      liabilitiesBreakdown: {
        shortTermDebt: round(shortTermDebt, 1),
        longTermDebt: round(longTermDebt, 1),
        payables: round(payables, 1),
        deferredItems: round(deferredItems, 1),
        otherLiabilities: round(otherLiabilities, 1)
      },
      equityBreakdown: {
        commonEquity: round(commonEquity, 1),
        retainedEarnings: round(retainedEarnings, 1),
        otherEquity: round(otherEquity, 1)
      }
    };

    series.push(record);
    previousAssets = assets;
  });

  return series;
}

function buildFilterOptions() {
  const sectors = Array.from(new Set(ui.allCompanies.map(company => company.sector))).sort((a, b) => a.localeCompare(b));
  populateSelect(dom.yearFilter, YEARS.slice().reverse().map(year => ({ label: String(year), value: String(year) })), String(state.globalYear));
  populateSelect(
    dom.sectorFilter,
    [{ label: "All Industries", value: "All Industries" }, ...sectors.map(sector => ({ label: sector, value: sector }))],
    state.sector
  );
  populateSelect(dom.assetFilter, ASSET_FILTERS.map(filter => ({ label: filter.label, value: filter.label })), state.asset);
  populateSelect(
    dom.countrySectorFilter,
    [{ label: "All Industries", value: "All Industries" }, ...sectors.map(sector => ({ label: sector, value: sector }))],
    state.countrySector
  );
  populateSelect(dom.countryAssetFilter, ASSET_FILTERS.map(filter => ({ label: filter.label, value: filter.label })), state.countryAsset);

  dom.yearSlider.min = String(YEARS[0]);
  dom.yearSlider.max = String(YEARS[YEARS.length - 1]);
  dom.yearSlider.value = String(state.detailYear);
  dom.sliderTicks.innerHTML = YEARS.map(year => `<span>${year}</span>`).join("");
}

function populateSelect(select, options, selectedValue) {
  select.innerHTML = options
    .map(option => `<option value="${escapeHtml(option.value)}"${option.value === selectedValue ? " selected" : ""}>${escapeHtml(option.label)}</option>`)
    .join("");
}

function getGlobalSnapshots() {
  return ui.allCompanies
    .map(company => ({ company, record: company.seriesMap[state.globalYear] }))
    .filter(({ company, record }) => {
      if (!record) return false;
      const search = state.globalSearch.trim().toLowerCase();
      if (search) {
        const haystack = `${company.name} ${company.country} ${company.sector}`.toLowerCase();
        if (!haystack.includes(search)) return false;
      }
      if (state.sector !== "All Industries" && company.sector !== state.sector) return false;
      const assetFilter = ASSET_FILTERS.find(filter => filter.label === state.asset) || ASSET_FILTERS[0];
      if (!assetFilter.test(record.assets)) return false;
      if (record.fragility < state.fragilityMin) return false;
      return true;
    })
    .sort((left, right) => {
      if (right.record.fragility !== left.record.fragility) return right.record.fragility - left.record.fragility;
      return right.record.assets - left.record.assets;
    });
}

function renderKPIs(snapshots) {
  const count = snapshots.length;
  const highRiskCount = snapshots.filter(({ record }) => record.fragility >= 80).length;
  const avgConfidence = count ? round(snapshots.reduce((sum, item) => sum + item.record.confidence, 0) / count, 0) : 0;
  dom.kpiCompanies.textContent = String(count);
  dom.kpiCompaniesSub.textContent = count === ui.allCompanies.length ? "Across the full monitored universe" : "Across the current filtered view";
  dom.kpiHighRiskLabel.textContent = `High fragility in ${state.globalYear}`;
  dom.kpiHighRisk.textContent = String(highRiskCount);
  dom.kpiHighRiskSub.textContent = count ? `${round((highRiskCount / count) * 100, 0)}% of the visible company set` : "No company matches the current filters";
  dom.kpiConfidence.textContent = `${avgConfidence}%`;
  dom.kpiConfidenceSub.textContent = count ? "Average certainty across the visible company set" : "Expand the filters to restore coverage";
}

function renderMasterGrid() {
  const snapshots = getGlobalSnapshots();
  renderKPIs(snapshots);

  if (!snapshots.length) {
    dom.masterGrid.innerHTML = `<div class="empty-state">No companies match the current search and filter combination.</div>`;
    return;
  }

  dom.masterGrid.innerHTML = snapshots
    .map(({ company, record }) => {
      const yearIndex = YEARS.indexOf(state.globalYear);
      const sparkYears = YEARS.slice(Math.max(0, yearIndex - 4), yearIndex + 1);
      const sparkValues = sparkYears.map(year => company.seriesMap[year].fragility);
      const isActive = company.id === state.selectedCompanyId;
      return `
        <div class="master-row${isActive ? " active" : ""}" data-company-id="${escapeHtml(company.id)}" role="button" tabindex="0" aria-label="Open detail for ${escapeHtml(company.name)}">
          <div class="company-cell">
            <strong>${escapeHtml(company.name)}</strong>
            <small>${escapeHtml(company.country)} · ${escapeHtml(company.sector)}</small>
          </div>
          <div>${escapeHtml(company.sector)}</div>
          <div class="metric-cell">${formatBillions(record.assets)}</div>
          <div>${scorePillMarkup(record.fragility)}</div>
          <div class="confidence-cell">
            <div class="confidence-track">
              <div class="confidence-fill" style="width:${record.confidence}%;"></div>
            </div>
            <div class="confidence-value">${record.confidence}%</div>
          </div>
          <div class="sparkline">${sparklineMarkup(sparkValues, record.fragility)}</div>
        </div>
      `;
    })
    .join("");

  Array.from(dom.masterGrid.querySelectorAll(".master-row")).forEach(row => {
    row.addEventListener("click", () => selectCompany(row.dataset.companyId, { scroll: true, openDrawer: true }));
    row.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectCompany(row.dataset.companyId, { scroll: true, openDrawer: true });
      }
    });
  });
}

function renderCountryFocus() {
  if (!state.countryId) {
    dom.selectedCountryPill.textContent = "All markets";
    return;
  }
  const country = ui.countryMap.get(state.countryId);
  dom.selectedCountryPill.textContent = `Focus market · ${country.name}`;
}

function getCountryCompanies() {
  if (!state.countryId) return [];
  const country = ui.countryMap.get(state.countryId);
  return country.companies
    ? ui.allCompanies.filter(company => company.countryId === state.countryId)
    : [];
}

function renderCountryDrawer() {
  renderCountryFocus();
  if (!state.countryId) {
    dom.countryTitle.textContent = "Choose a market";
    dom.countrySubtitle.textContent = "Rotate the globe and click a glowing market marker to reveal the company list for that location.";
    dom.countryCompanyList.innerHTML = "";
    return;
  }

  const country = ui.countryMap.get(state.countryId);
  const companies = getCountryCompanies().filter(company => {
    const search = state.countrySearch.trim().toLowerCase();
    if (search) {
      const haystack = `${company.name} ${company.sector}`.toLowerCase();
      if (!haystack.includes(search)) return false;
    }
    if (state.countrySector !== "All Industries" && company.sector !== state.countrySector) return false;
    const assetFilter = ASSET_FILTERS.find(filter => filter.label === state.countryAsset) || ASSET_FILTERS[0];
    const record = company.seriesMap[state.globalYear];
    return assetFilter.test(record.assets);
  });

  dom.countryTitle.textContent = country.name;
  dom.countrySubtitle.textContent = `${companies.length} illustrative companies in this market. Use the search and dropdowns to narrow the local universe.`;

  if (!companies.length) {
    dom.countryCompanyList.innerHTML = `<div class="empty-state">No companies match the current market filters.</div>`;
    return;
  }

  dom.countryCompanyList.innerHTML = companies
    .sort((left, right) => right.seriesMap[state.globalYear].fragility - left.seriesMap[state.globalYear].fragility)
    .map(company => {
      const record = company.seriesMap[state.globalYear];
      const active = company.id === state.selectedCompanyId;
      return `
        <div class="company-item${active ? " active" : ""}" data-company-id="${escapeHtml(company.id)}" role="button" tabindex="0" aria-label="Open detail for ${escapeHtml(company.name)}">
          <strong>${escapeHtml(company.name)}</strong>
          <small>${escapeHtml(company.sector)} · ${formatBillions(record.assets)} core assets</small>
          <div class="company-strip">
            ${scorePillMarkup(record.fragility)}
            <small>${confidenceLevel(record.confidence)} · ${record.confidence}% confidence</small>
          </div>
        </div>
      `;
    })
    .join("");

  Array.from(dom.countryCompanyList.querySelectorAll(".company-item")).forEach(item => {
    item.addEventListener("click", () => selectCompany(item.dataset.companyId, { scroll: true, openDrawer: true }));
    item.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectCompany(item.dataset.companyId, { scroll: true, openDrawer: true });
      }
    });
  });
}

function term(label, tip) {
  return `<span class="term" tabindex="0" data-tip="${escapeHtml(tip)}">${escapeHtml(label)}</span>`;
}

function buildInsight(record, previousRecord) {
  const debtDelta = previousRecord ? (record.shortTermDebt - previousRecord.shortTermDebt) / Math.max(previousRecord.shortTermDebt, 0.1) : 0;
  const fragilityTone = riskLevel(record.fragility);
  const leveragePct = formatPercent(record.leverage, 0);
  const intangiblePct = formatPercent(record.intangibleRatio, 0);
  const debtChangeText = debtDelta >= 0 ? `${round(debtDelta * 100, 0)}%` : `${Math.abs(round(debtDelta * 100, 0))}%`;

  const debtTerm = term("short-term debt", `${record.year} short-term debt: ${formatBillions(record.shortTermDebt)}`);
  const ratioTerm = term("current ratio", `${record.year} current ratio: ${record.currentRatio.toFixed(2)}`);
  const intangibleTerm = term("intangible assets", `${record.year} intangibles: ${formatBillions(record.assetsBreakdown.intangibles)} (${intangiblePct} of assets)`);
  const leverageTerm = term("leverage", `${record.year} liabilities / assets: ${leveragePct}`);

  const phrases = [];
  if (debtDelta > 0.08) phrases.push(`${debtTerm} increased ${debtChangeText} year over year`);
  if (debtDelta < -0.08) phrases.push(`${debtTerm} eased by ${debtChangeText} year over year`);
  if (record.currentRatio < 1) phrases.push(`the ${ratioTerm} compressed to ${record.currentRatio.toFixed(2)}`);
  if (record.currentRatio >= 1.4) phrases.push(`the ${ratioTerm} stayed comfortable at ${record.currentRatio.toFixed(2)}`);
  if (record.intangibleRatio > 0.3) phrases.push(`${intangibleTerm} now represent ${intangiblePct} of the balance sheet`);
  if (record.leverage > 0.65) phrases.push(`${leverageTerm} remains elevated at ${leveragePct}`);
  if (record.confidence < 50) phrases.push(`data continuity is thinner than the peer set, reducing model certainty`);

  const lead = phrases.length
    ? `${phrases.slice(0, 2).join(", and ")}.`
    : `Balance sheet movements are broadly stable, with ${leverageTerm} and ${ratioTerm} staying close to the peer median.`;

  let close = "";
  if (fragilityTone === "high") {
    close = `This pushes the company into a high-fragility state, where refinancing pressure and asset-side markdown risk can amplify quickly under tighter funding conditions.`;
  } else if (fragilityTone === "elevated") {
    close = `The profile remains elevated because balance sheet flexibility is narrowing faster than the asset base is compounding.`;
  } else if (fragilityTone === "watch") {
    close = `The company stays on watch: manageable for now, but sensitive to another step-up in debt service or a further liquidity squeeze.`;
  } else {
    close = `The score stays in the stable range because liquidity headroom and equity support continue to absorb routine volatility.`;
  }

  const chips = [
    `Debt pressure ${debtDelta >= 0 ? "↑" : "↓"} ${Math.abs(round(debtDelta * 100, 0))}%`,
    `Current ratio ${record.currentRatio.toFixed(2)}`,
    `Intangibles ${intangiblePct}`,
    `Confidence ${record.confidence}%`
  ];

  return {
    html: `${lead} ${close}`,
    chips
  };
}

function renderDetailView() {
  const company = state.selectedCompanyId ? ui.companyMap.get(state.selectedCompanyId) : null;
  if (!company) {
    dom.detailCompanyTitle.textContent = "Select a company";
    dom.detailCompanyMeta.textContent = "Click any row or market company to open the fragility reasoning layer.";
    dom.activeYearLabel.textContent = String(state.detailYear);
    dom.scoreValue.textContent = "--";
    dom.confidenceText.textContent = "--";
    dom.aiInsight.innerHTML = `The reasoning commentary appears here after you select a company. Hover over underlined finance terms to see the exact yearly value behind the statement.`;
    dom.reasonKeys.innerHTML = "";
    dom.balanceSummary.textContent = "Awaiting company selection";
    renderHistoryChart(null);
    renderBalanceChart(null);
    renderLedger(null);
    return;
  }

  const record = company.seriesMap[state.detailYear];
  const previousRecord = company.seriesMap[state.detailYear - 1] || company.series[0];
  const level = riskLevel(record.fragility);
  const insight = buildInsight(record, previousRecord);

  dom.detailCompanyTitle.textContent = company.name;
  dom.detailCompanyMeta.textContent = `${company.country} · ${company.sector} · ${formatBillions(record.assets)} core assets`;
  dom.activeYearLabel.textContent = String(state.detailYear);
  dom.sliderReadout.textContent = String(state.detailYear);
  dom.scoreValue.textContent = String(record.fragility);
  dom.confidenceText.textContent = `${confidenceLevel(record.confidence)} (${record.confidence}%)`;
  dom.scoreColumn.className = `score-column level-${level}`;
  dom.confidenceWarning.classList.toggle("hidden", record.confidence >= 50);
  dom.aiInsight.innerHTML = insight.html;
  dom.reasonKeys.innerHTML = insight.chips.map(chip => `<span class="reason-chip">${escapeHtml(chip)}</span>`).join("");
  dom.balanceSummary.textContent = `Assets ${formatBillions(record.assets)} · Liabilities ${formatBillions(record.liabilities)} · Equity ${formatBillions(record.equity)}`;
  renderHistoryChart(company);
  renderBalanceChart(record);
  renderLedger(record);
}

function renderHistoryChart(company) {
  const svg = dom.historyChart;
  if (!company) {
    svg.innerHTML = `
      <rect x="0" y="0" width="900" height="320" fill="transparent"></rect>
      <text x="450" y="165" text-anchor="middle" fill="#6f84aa" font-size="15">Select a company to render the 10-year fragility history.</text>
    `;
    return;
  }

  const width = 900;
  const height = 320;
  const left = 64;
  const right = 30;
  const top = 24;
  const bottom = 42;
  const innerWidth = width - left - right;
  const innerHeight = height - top - bottom;
  const maxDebt = Math.max(...company.series.map(item => item.totalDebt)) * 1.15;
  const activeIndex = YEARS.indexOf(state.detailYear);

  const xForIndex = index => left + (innerWidth * index) / Math.max(1, YEARS.length - 1);
  const yForFragility = value => top + innerHeight * (1 - value / 100);
  const yForDebt = value => top + innerHeight * (1 - value / maxDebt);

  const fragilityPoints = company.series.map((item, index) => [xForIndex(index), yForFragility(item.fragility), item.fragility]);
  const linePath = fragilityPoints.map(([x, y], index) => `${index === 0 ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`).join(" ");
  const areaPath = `${linePath} L ${xForIndex(YEARS.length - 1).toFixed(2)},${(top + innerHeight).toFixed(2)} L ${xForIndex(0).toFixed(2)},${(top + innerHeight).toFixed(2)} Z`;

  let markup = `
    <defs>
      <linearGradient id="fragLineGrad" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#66f1ff"></stop>
        <stop offset="100%" stop-color="#7b63ff"></stop>
      </linearGradient>
      <linearGradient id="fragAreaGrad" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stop-color="rgba(102,241,255,0.24)"></stop>
        <stop offset="100%" stop-color="rgba(102,241,255,0.01)"></stop>
      </linearGradient>
      <linearGradient id="debtBarGrad" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stop-color="rgba(122,99,255,0.9)"></stop>
        <stop offset="100%" stop-color="rgba(122,99,255,0.18)"></stop>
      </linearGradient>
    </defs>
  `;

  for (let tick = 0; tick <= 5; tick += 1) {
    const value = tick * 20;
    const y = yForFragility(value);
    markup += `<line x1="${left}" y1="${y}" x2="${width - right}" y2="${y}" stroke="rgba(114,162,255,0.1)" stroke-width="1"></line>`;
    markup += `<text x="${left - 10}" y="${y + 4}" text-anchor="end" fill="#7287ab" font-size="11">${value}</text>`;
  }

  const activeX = xForIndex(activeIndex);
  markup += `<rect x="${activeX - innerWidth / (YEARS.length - 1) / 2}" y="${top}" width="${innerWidth / (YEARS.length - 1)}" height="${innerHeight}" fill="rgba(102,241,255,0.04)"></rect>`;

  const barWidth = 32;
  company.series.forEach((item, index) => {
    const x = xForIndex(index) - barWidth / 2;
    const y = yForDebt(item.totalDebt);
    const h = top + innerHeight - y;
    markup += `<rect x="${x.toFixed(2)}" y="${y.toFixed(2)}" width="${barWidth}" height="${h.toFixed(2)}" rx="10" fill="url(#debtBarGrad)" opacity="${index === activeIndex ? 1 : 0.72}"></rect>`;
  });

  markup += `<path d="${areaPath}" fill="rgba(102,241,255,0.12)"></path>`;
  markup += `<path d="${linePath}" fill="none" stroke="url(#fragLineGrad)" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"></path>`;

  fragilityPoints.forEach(([x, y, value], index) => {
    const isActive = index === activeIndex;
    markup += `<circle cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="${isActive ? 6 : 4}" fill="${isActive ? "#78f1ff" : "#cfe7ff"}" stroke="${isActive ? "#0b1322" : "none"}" stroke-width="${isActive ? 3 : 0}"></circle>`;
    markup += `<text x="${x}" y="${height - 14}" text-anchor="middle" fill="${isActive ? "#dff4ff" : "#7287ab"}" font-size="12">${company.series[index].year}</text>`;
    if (isActive) {
      markup += `<text x="${x}" y="${Math.max(18, y - 12)}" text-anchor="middle" fill="#eaf7ff" font-size="12">${value}</text>`;
    }
  });

  markup += `<text x="${width - right}" y="${top - 6}" text-anchor="end" fill="#7287ab" font-size="11">Debt scale max ${formatBillions(maxDebt)}</text>`;
  svg.innerHTML = markup;
}

function renderBalanceChart(record) {
  const svg = dom.balanceChart;
  if (!record) {
    svg.innerHTML = `
      <rect x="0" y="0" width="560" height="240" fill="transparent"></rect>
      <text x="280" y="122" text-anchor="middle" fill="#6f84aa" font-size="15">Select a company to see asset deployment and funding structure.</text>
    `;
    return;
  }

  const width = 560;
  const height = 240;
  const left = 124;
  const barWidth = 360;
  const barHeight = 24;
  const assetY = 72;
  const fundingY = 152;
  const total = record.assets;

  const assetSegments = [
    { label: "Cash", value: record.assetsBreakdown.cash, color: "#6df1ff" },
    { label: "Receivables", value: record.assetsBreakdown.receivables, color: "#47b9ff" },
    { label: "Inventory", value: record.assetsBreakdown.inventory, color: "#7b63ff" },
    { label: "PP&E", value: record.assetsBreakdown.ppe, color: "#6b8aff" },
    { label: "Intangibles", value: record.assetsBreakdown.intangibles, color: "#ffb85f" },
    { label: "Other", value: record.assetsBreakdown.otherAssets, color: "#9aa8c4" }
  ];

  const fundingSegments = [
    { label: "ST Debt", value: record.liabilitiesBreakdown.shortTermDebt, color: "#ff7197" },
    { label: "LT Debt", value: record.liabilitiesBreakdown.longTermDebt, color: "#a364ff" },
    { label: "Payables", value: record.liabilitiesBreakdown.payables, color: "#6b8aff" },
    { label: "Deferred", value: record.liabilitiesBreakdown.deferredItems, color: "#ffc86a" },
    { label: "Other Liab.", value: record.liabilitiesBreakdown.otherLiabilities, color: "#8393b4" },
    { label: "Equity", value: record.equity, color: "#33e69d" }
  ];

  const drawStack = (segments, y, title) => {
    let x = left;
    let output = `<text x="18" y="${y + 16}" fill="#dce7ff" font-size="13">${title}</text>`;
    output += `<rect x="${left}" y="${y}" width="${barWidth}" height="${barHeight}" rx="12" fill="rgba(255,255,255,0.04)" stroke="rgba(114,162,255,0.12)"></rect>`;
    segments.forEach(segment => {
      const widthValue = (segment.value / total) * barWidth;
      output += `<rect x="${x.toFixed(2)}" y="${y}" width="${widthValue.toFixed(2)}" height="${barHeight}" rx="12" fill="${segment.color}"></rect>`;
      if (widthValue > 46) {
        output += `<text x="${(x + widthValue / 2).toFixed(2)}" y="${y + 16}" text-anchor="middle" fill="#07101f" font-size="11">${segment.label}</text>`;
      }
      x += widthValue;
    });
    output += `<text x="${left + barWidth + 16}" y="${y + 16}" fill="#9cb0d4" font-size="12">${formatBillions(total)}</text>`;
    return output;
  };

  let legendY = 212;
  const legendSpacing = 84;
  let legendOutput = "";
  assetSegments.slice(0, 3).concat(fundingSegments.slice(0, 3)).forEach((segment, index) => {
    const x = 18 + index * legendSpacing;
    legendOutput += `<circle cx="${x}" cy="${legendY - 4}" r="6" fill="${segment.color}"></circle>`;
    legendOutput += `<text x="${x + 12}" y="${legendY}" fill="#9cb0d4" font-size="11">${segment.label}</text>`;
  });

  svg.innerHTML = `
    <rect x="0" y="0" width="${width}" height="${height}" fill="transparent"></rect>
    ${drawStack(assetSegments, assetY, "Asset deployment")}
    ${drawStack(fundingSegments, fundingY, "Funding structure")}
    ${legendOutput}
  `;
}

function renderLedger(record) {
  if (!record) {
    dom.ledgerTable.innerHTML = `<div class="empty-state">Structured balance sheet data appears here after a company is selected.</div>`;
    return;
  }

  const groups = [
    {
      key: "assets",
      title: "Assets",
      total: record.assets,
      rows: [
        ["Cash & Equivalents", record.assetsBreakdown.cash],
        ["Receivables", record.assetsBreakdown.receivables],
        ["Inventory", record.assetsBreakdown.inventory],
        ["PP&E", record.assetsBreakdown.ppe],
        ["Intangibles", record.assetsBreakdown.intangibles],
        ["Other Assets", record.assetsBreakdown.otherAssets]
      ]
    },
    {
      key: "liabilities",
      title: "Liabilities",
      total: record.liabilities,
      rows: [
        ["Short-Term Debt", record.liabilitiesBreakdown.shortTermDebt],
        ["Long-Term Debt", record.liabilitiesBreakdown.longTermDebt],
        ["Payables", record.liabilitiesBreakdown.payables],
        ["Deferred Items", record.liabilitiesBreakdown.deferredItems],
        ["Other Liabilities", record.liabilitiesBreakdown.otherLiabilities]
      ]
    },
    {
      key: "equity",
      title: "Equity",
      total: record.equity,
      rows: [
        ["Common Equity", record.equityBreakdown.commonEquity],
        ["Retained Earnings", record.equityBreakdown.retainedEarnings],
        ["OCI / Other", record.equityBreakdown.otherEquity]
      ]
    }
  ];

  dom.ledgerTable.innerHTML = groups
    .map(group => {
      const open = state.ledgerOpen[group.key];
      return `
        <div class="ledger-group${open ? " open" : ""}" data-ledger-key="${group.key}">
          <button class="ledger-head" type="button">
            <div>
              <strong>${group.title}</strong>
              <span>${formatBillions(group.total)}</span>
            </div>
            <span class="ledger-chevron">›</span>
          </button>
          <div class="ledger-body">
            ${group.rows
              .map(([label, value]) => `<div class="ledger-row"><span>${label}</span><strong>${formatBillions(value)}</strong></div>`)
              .join("")}
          </div>
        </div>
      `;
    })
    .join("");

  Array.from(dom.ledgerTable.querySelectorAll(".ledger-group")).forEach(group => {
    const key = group.dataset.ledgerKey;
    const button = group.querySelector(".ledger-head");
    button.addEventListener("click", () => {
      state.ledgerOpen[key] = !state.ledgerOpen[key];
      renderLedger(record);
    });
  });
}

function openCountryDrawer(countryId) {
  state.countryId = countryId;
  state.drawerOpen = true;
  dom.countryDrawer.classList.add("open");
  renderCountryDrawer();
  renderCountryFocus();
  if (ui.globe) ui.globe.focusCountry(countryId);
}

function closeCountryDrawer() {
  state.drawerOpen = false;
  dom.countryDrawer.classList.remove("open");
}

function selectCompany(companyId, options = {}) {
  const company = ui.companyMap.get(companyId);
  if (!company) return;
  state.selectedCompanyId = companyId;
  state.countryId = company.countryId;
  if (typeof options.syncDetailYear === "boolean" ? options.syncDetailYear : true) {
    state.detailYear = state.globalYear;
    dom.yearSlider.value = String(state.detailYear);
  }
  renderMasterGrid();
  openCountryDrawer(company.countryId);
  renderDetailView();
  if (options.scroll !== false) {
    dom.detailView.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

function syncSearchInput(value) {
  state.globalSearch = value;
  dom.globalSearch.value = value;
  dom.heroSearch.value = value;
}

function attachEvents() {
  dom.heroSearchBtn.addEventListener("click", () => {
    syncSearchInput(dom.heroSearch.value);
    renderMasterGrid();
    dom.masterSection.scrollIntoView({ behavior: "smooth", block: "start" });
  });

  dom.heroSearch.addEventListener("keydown", event => {
    if (event.key === "Enter") {
      event.preventDefault();
      syncSearchInput(dom.heroSearch.value);
      renderMasterGrid();
      dom.masterSection.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });

  dom.heroAction.addEventListener("click", () => {
    dom.detailView.scrollIntoView({ behavior: "smooth", block: "start" });
  });

  dom.globalSearch.addEventListener("input", event => {
    syncSearchInput(event.target.value);
    renderMasterGrid();
  });

  dom.yearFilter.addEventListener("change", event => {
    state.globalYear = Number(event.target.value);
    state.detailYear = state.globalYear;
    dom.yearSlider.value = String(state.detailYear);
    dom.sliderReadout.textContent = String(state.detailYear);
    renderMasterGrid();
    renderCountryDrawer();
    renderDetailView();
  });

  dom.sectorFilter.addEventListener("change", event => {
    state.sector = event.target.value;
    renderMasterGrid();
  });

  dom.assetFilter.addEventListener("change", event => {
    state.asset = event.target.value;
    renderMasterGrid();
  });

  dom.fragilityFilter.addEventListener("input", event => {
    state.fragilityMin = Number(event.target.value);
    dom.fragilityValue.textContent = String(state.fragilityMin);
    renderMasterGrid();
  });

  dom.countryCompanySearch.addEventListener("input", event => {
    state.countrySearch = event.target.value;
    renderCountryDrawer();
  });

  dom.countrySectorFilter.addEventListener("change", event => {
    state.countrySector = event.target.value;
    renderCountryDrawer();
  });

  dom.countryAssetFilter.addEventListener("change", event => {
    state.countryAsset = event.target.value;
    renderCountryDrawer();
  });

  dom.drawerClose.addEventListener("click", closeCountryDrawer);

  dom.yearSlider.addEventListener("input", event => {
    state.detailYear = Number(event.target.value);
    dom.sliderReadout.textContent = String(state.detailYear);
    renderDetailView();
  });

  document.addEventListener("keydown", event => {
    if (event.key === "Escape") closeCountryDrawer();
  });
}

function renderGlobeCountryChips() {
  dom.globeCountryList.innerHTML = COUNTRY_MARKETS.map(country => {
    const id = slugify(country.name);
    return `<button class="globe-chip" type="button" data-country-id="${id}">${escapeHtml(country.name)}</button>`;
  }).join("");

  Array.from(dom.globeCountryList.querySelectorAll(".globe-chip")).forEach(button => {
    button.addEventListener("click", () => openCountryDrawer(button.dataset.countryId));
  });
}

function lonDiff(a, b) {
  let diff = a - b;
  while (diff > 180) diff -= 360;
  while (diff < -180) diff += 360;
  return diff;
}

function latLonToVector(lat, lon) {
  const latRad = (lat * Math.PI) / 180;
  const lonRad = (lon * Math.PI) / 180;
  return {
    x: Math.cos(latRad) * Math.sin(lonRad),
    y: Math.sin(latRad),
    z: Math.cos(latRad) * Math.cos(lonRad)
  };
}

function generateLandDots() {
  const ellipses = [
    { lat: 47, lon: -102, rLat: 28, rLon: 50 },
    { lat: 22, lon: -99, rLat: 14, rLon: 20 },
    { lat: 61, lon: -42, rLat: 16, rLon: 16 },
    { lat: -16, lon: -60, rLat: 36, rLon: 18 },
    { lat: 50, lon: 55, rLat: 24, rLon: 74 },
    { lat: 25, lon: 82, rLat: 18, rLon: 42 },
    { lat: 6, lon: 20, rLat: 32, rLon: 24 },
    { lat: -26, lon: 134, rLat: 16, rLon: 20 },
    { lat: 54, lon: -3, rLat: 7, rLon: 7 },
    { lat: 36, lon: 138, rLat: 7, rLon: 7 },
    { lat: -3, lon: 118, rLat: 9, rLon: 24 },
    { lat: -20, lon: 47, rLat: 10, rLon: 6 }
  ];

  const dots = [];
  for (let lat = -58; lat <= 78; lat += 3.8) {
    for (let lon = -180; lon <= 180; lon += 3.8) {
      const inside = ellipses.some(ellipse => {
        const dLat = (lat - ellipse.lat) / ellipse.rLat;
        const dLon = lonDiff(lon, ellipse.lon) / ellipse.rLon;
        return dLat * dLat + dLon * dLon <= 1;
      });
      const cutout =
        (lat > 8 && lat < 30 && lon > -92 && lon < -74) ||
        (lat > 24 && lat < 35 && lon > 30 && lon < 48) ||
        (lat < 2 && lat > -20 && lon > 8 && lon < 24);

      if (inside && !cutout) {
        dots.push(latLonToVector(lat, lon));
      }
    }
  }
  return dots;
}

function createGlobe() {
  const canvas = dom.globeCanvas;
  const ctx = canvas.getContext("2d");
  const tooltip = dom.globeTooltip;
  const landDots = generateLandDots();
  const markers = COUNTRY_MARKETS.map(country => ({
    id: slugify(country.name),
    name: country.name,
    lat: country.lat,
    lon: country.lon,
    vector: latLonToVector(country.lat, country.lon)
  }));

  const globe = {
    ctx,
    canvas,
    tooltip,
    landDots,
    markers,
    hover: null,
    interactables: [],
    yaw: -0.7,
    pitch: 0.18,
    targetYaw: null,
    targetPitch: null,
    zoom: 1,
    dragging: false,
    moved: false,
    pointerX: 0,
    pointerY: 0,
    lastX: 0,
    lastY: 0,
    radius: 0,
    width: 0,
    height: 0
  };

  function resize() {
    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    globe.width = rect.width;
    globe.height = rect.height;
    globe.radius = Math.min(rect.width, rect.height) * 0.29 * globe.zoom;
  }

  function rotate(vector) {
    const cy = Math.cos(globe.yaw);
    const sy = Math.sin(globe.yaw);
    const x1 = vector.x * cy + vector.z * sy;
    const z1 = -vector.x * sy + vector.z * cy;
    const cp = Math.cos(globe.pitch);
    const sp = Math.sin(globe.pitch);
    const y2 = vector.y * cp - z1 * sp;
    const z2 = vector.y * sp + z1 * cp;
    return { x: x1, y: y2, z: z2 };
  }

  function project(rotated) {
    const cx = globe.width / 2;
    const cy = globe.height / 2;
    const perspective = 1.8;
    const depth = perspective / (perspective - rotated.z * 0.75);
    return {
      x: cx + rotated.x * globe.radius * depth,
      y: cy + rotated.y * globe.radius * depth,
      scale: depth,
      visible: rotated.z > 0
    };
  }

  function drawGridLine(samples, alpha, color) {
    ctx.beginPath();
    let drawing = false;
    samples.forEach((sample, index) => {
      const rotated = rotate(sample);
      const projected = project(rotated);
      if (projected.visible) {
        if (!drawing || index === 0) {
          ctx.moveTo(projected.x, projected.y);
        } else {
          ctx.lineTo(projected.x, projected.y);
        }
        drawing = true;
      } else {
        drawing = false;
      }
    });
    ctx.strokeStyle = color;
    ctx.lineWidth = 1;
    ctx.globalAlpha = alpha;
    ctx.stroke();
    ctx.globalAlpha = 1;
  }

  function updateTooltip(event) {
    if (!globe.hover) {
      tooltip.style.display = "none";
      return;
    }
    const rect = canvas.getBoundingClientRect();
    tooltip.style.display = "block";
    tooltip.textContent = globe.hover.name;
    tooltip.style.left = `${event.clientX - rect.left + 16}px`;
    tooltip.style.top = `${event.clientY - rect.top + 16}px`;
  }

  function findHover(event) {
    const rect = canvas.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    const hit = globe.interactables.find(item => {
      const dx = item.x - x;
      const dy = item.y - y;
      return Math.sqrt(dx * dx + dy * dy) <= item.radius + 4;
    });
    globe.hover = hit || null;
    updateTooltip(event);
  }

  function focusCountry(countryId) {
    const marker = markers.find(item => item.id === countryId);
    if (!marker) return;
    globe.targetYaw = (-marker.lon * Math.PI) / 180;
    globe.targetPitch = clamp((marker.lat * Math.PI) / 180, -0.65, 0.65);
  }

  function shortestAngle(current, target) {
    let diff = target - current;
    while (diff > Math.PI) diff -= Math.PI * 2;
    while (diff < -Math.PI) diff += Math.PI * 2;
    return diff;
  }

  function render(time) {
    if (!globe.width || !globe.height) resize();
    globe.radius = Math.min(globe.width, globe.height) * 0.29 * globe.zoom;
    ctx.clearRect(0, 0, globe.width, globe.height);

    if (!globe.dragging) {
      if (globe.targetYaw !== null && globe.targetPitch !== null) {
        globe.yaw += shortestAngle(globe.yaw, globe.targetYaw) * 0.08;
        globe.pitch += (globe.targetPitch - globe.pitch) * 0.08;
        if (Math.abs(shortestAngle(globe.yaw, globe.targetYaw)) < 0.002 && Math.abs(globe.pitch - globe.targetPitch) < 0.002) {
          globe.targetYaw = null;
          globe.targetPitch = null;
        }
      } else {
        globe.yaw += 0.0024;
      }
    }

    const cx = globe.width / 2;
    const cy = globe.height / 2;
    const radius = globe.radius;

    const glow = ctx.createRadialGradient(cx, cy, radius * 0.65, cx, cy, radius * 1.42);
    glow.addColorStop(0, "rgba(29, 96, 255, 0)");
    glow.addColorStop(0.45, "rgba(34, 108, 255, 0.03)");
    glow.addColorStop(1, "rgba(63, 206, 255, 0.16)");
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 1.48, 0, Math.PI * 2);
    ctx.fill();

    const bodyGradient = ctx.createRadialGradient(cx - radius * 0.44, cy - radius * 0.58, radius * 0.12, cx, cy, radius * 1.05);
    bodyGradient.addColorStop(0, "rgba(90, 138, 255, 0.95)");
    bodyGradient.addColorStop(0.38, "rgba(22, 54, 138, 0.98)");
    bodyGradient.addColorStop(0.84, "rgba(7, 15, 31, 1)");
    bodyGradient.addColorStop(1, "rgba(4, 9, 19, 1)");

    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.fillStyle = bodyGradient;
    ctx.fill();

    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.clip();

    landDots.forEach(vector => {
      const rotated = rotate(vector);
      if (rotated.z > 0) {
        const projected = project(rotated);
        const size = 1.2 + projected.scale * 1.25;
        ctx.fillStyle = `rgba(102, 245, 203, ${0.08 + rotated.z * 0.12})`;
        ctx.beginPath();
        ctx.arc(projected.x, projected.y, size, 0, Math.PI * 2);
        ctx.fill();
      }
    });

    for (let latitude = -60; latitude <= 60; latitude += 15) {
      const samples = [];
      for (let longitude = -180; longitude <= 180; longitude += 5) {
        samples.push(latLonToVector(latitude, longitude));
      }
      drawGridLine(samples, 0.2, "rgba(145, 200, 255, 0.35)");
    }

    for (let longitude = -180; longitude < 180; longitude += 15) {
      const samples = [];
      for (let latitude = -90; latitude <= 90; latitude += 4) {
        samples.push(latLonToVector(latitude, longitude));
      }
      drawGridLine(samples, 0.18, "rgba(145, 200, 255, 0.28)");
    }

    ctx.restore();

    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(139, 196, 255, 0.22)";
    ctx.lineWidth = 1.2;
    ctx.stroke();

    globe.interactables = [];

    const pulse = (Math.sin(time * 0.0022) + 1) / 2;
    markers.forEach(marker => {
      const rotated = rotate(marker.vector);
      if (rotated.z > 0) {
        const projected = project(rotated);
        const active = state.countryId === marker.id;
        const baseRadius = active ? 7 : 5;
        const radiusPulse = baseRadius + pulse * 1.4 + projected.scale * 1.4;
        ctx.beginPath();
        ctx.arc(projected.x, projected.y, radiusPulse * 2.8, 0, Math.PI * 2);
        ctx.fillStyle = active ? "rgba(122, 99, 255, 0.18)" : "rgba(121, 239, 255, 0.16)";
        ctx.fill();

        ctx.beginPath();
        ctx.arc(projected.x, projected.y, radiusPulse, 0, Math.PI * 2);
        ctx.fillStyle = active ? "#7b63ff" : "#79efff";
        ctx.fill();

        ctx.beginPath();
        ctx.arc(projected.x, projected.y, radiusPulse * 0.38, 0, Math.PI * 2);
        ctx.fillStyle = "#ffffff";
        ctx.fill();

        globe.interactables.push({
          ...marker,
          x: projected.x,
          y: projected.y,
          radius: radiusPulse
        });
      }
    });
  }

  resize();
  window.addEventListener("resize", resize);

  canvas.addEventListener("pointerdown", event => {
    globe.dragging = true;
    globe.moved = false;
    globe.lastX = event.clientX;
    globe.lastY = event.clientY;
    canvas.setPointerCapture(event.pointerId);
  });

  canvas.addEventListener("pointermove", event => {
    if (globe.dragging) {
      const dx = event.clientX - globe.lastX;
      const dy = event.clientY - globe.lastY;
      if (Math.abs(dx) > 1 || Math.abs(dy) > 1) globe.moved = true;
      globe.yaw += dx * 0.006;
      globe.pitch = clamp(globe.pitch + dy * 0.006, -0.72, 0.72);
      globe.lastX = event.clientX;
      globe.lastY = event.clientY;
      tooltip.style.display = "none";
      return;
    }
    findHover(event);
  });

  canvas.addEventListener("pointerup", event => {
    canvas.releasePointerCapture(event.pointerId);
    globe.dragging = false;
    if (!globe.moved) {
      findHover(event);
      if (globe.hover) {
        openCountryDrawer(globe.hover.id);
      }
    }
  });

  canvas.addEventListener("pointerleave", () => {
    globe.dragging = false;
    globe.hover = null;
    tooltip.style.display = "none";
  });

  canvas.addEventListener(
    "wheel",
    event => {
      event.preventDefault();
      globe.zoom = clamp(globe.zoom + (event.deltaY < 0 ? 0.05 : -0.05), 0.84, 1.22);
    },
    { passive: false }
  );

  globe.focusCountry = focusCountry;
  globe.resize = resize;
  globe.render = render;
  return globe;
}

function createDustField() {
  const canvas = dom.dustCanvas;
  const ctx = canvas.getContext("2d");
  const particles = [];

  function resize() {
    const dpr = window.devicePixelRatio || 1;
    canvas.width = window.innerWidth * dpr;
    canvas.height = window.innerHeight * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    particles.length = 0;
    const count = Math.round(Math.max(80, window.innerWidth / 18));
    for (let index = 0; index < count; index += 1) {
      particles.push({
        x: Math.random() * window.innerWidth,
        y: Math.random() * window.innerHeight,
        size: Math.random() * 1.8 + 0.3,
        alpha: Math.random() * 0.5 + 0.1,
        speedX: (Math.random() - 0.5) * 0.06,
        speedY: (Math.random() - 0.5) * 0.08
      });
    }
  }

  function render() {
    ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    particles.forEach(particle => {
      particle.x += particle.speedX;
      particle.y += particle.speedY;
      if (particle.x < -10) particle.x = window.innerWidth + 10;
      if (particle.x > window.innerWidth + 10) particle.x = -10;
      if (particle.y < -10) particle.y = window.innerHeight + 10;
      if (particle.y > window.innerHeight + 10) particle.y = -10;

      ctx.beginPath();
      ctx.arc(particle.x, particle.y, particle.size, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(190, 220, 255, ${particle.alpha})`;
      ctx.fill();
    });
  }

  resize();
  window.addEventListener("resize", resize);
  return { render };
}

function startAnimation() {
  function frame(time) {
    if (ui.dust) ui.dust.render(time);
    if (ui.globe) ui.globe.render(time);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

function pickDefaultCompany() {
  const sorted = ui.allCompanies
    .map(company => ({ company, record: company.seriesMap[CURRENT_YEAR] }))
    .sort((left, right) => right.record.fragility - left.record.fragility);
  return sorted[0]?.company || ui.allCompanies[0];
}

function init() {
  buildUniverse();
  buildFilterOptions();
  attachEvents();
  renderGlobeCountryChips();
  ui.globe = createGlobe();
  ui.dust = createDustField();
  state.fragilityMin = 0;
  dom.fragilityValue.textContent = "0";

  const defaultCompany = pickDefaultCompany();
  state.selectedCompanyId = defaultCompany.id;
  state.countryId = defaultCompany.countryId;
  renderMasterGrid();
  openCountryDrawer(defaultCompany.countryId);
  renderDetailView();
  ui.globe.focusCountry(defaultCompany.countryId);
  startAnimation();
}

init();
