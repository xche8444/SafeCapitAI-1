import json
import html
import os
import re
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Set
from urllib.parse import unquote, urljoin, urlparse

import requests
import urllib3

try:
    import feedparser
except ImportError:  # Optional dependency for RSS sources only.
    feedparser = None

try:
    from bs4 import BeautifulSoup
except ImportError:  # Optional dependency; stdlib fallback is available below.
    BeautifulSoup = None

try:
    from dateutil import parser as dateutil_parser
except ImportError:  # Optional dependency; RSS date parsing falls back gracefully.
    dateutil_parser = None

try:
    from transformers import pipeline as hf_pipeline
except ImportError:  # Optional dependency; sentiment scoring falls back gracefully.
    hf_pipeline = None

from government_priority_sources import PRIORITY_GOVERNMENT_SOURCES
from government_sources import GOVERNMENT_SOURCES


REQUEST_ERRORS: Dict[str, str] = {}
FINBERT_PIPELINE = None
FINBERT_LOAD_ATTEMPTED = False
FINBERT_LOAD_ERROR = ""

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

REQUEST_TIMEOUT = 20
PER_PAGE_CANDIDATE_LIMIT = 40
PER_SOURCE_ARTICLE_LIMIT = 20
PER_RSS_SOURCE_ARTICLE_LIMIT = int(os.getenv("GOVERNMENT_NEWS_RSS_LIMIT", "80").strip())
SOURCE_DELAY_SECONDS = 1
PRIMARY_RECENT_DAYS = int(os.getenv("GOVERNMENT_NEWS_PRIMARY_DAYS", "60").strip())
FALLBACK_RECENT_DAYS = int(os.getenv("GOVERNMENT_NEWS_RECENT_DAYS", "240").strip())
FUTURE_DATE_TOLERANCE_DAYS = int(os.getenv("GOVERNMENT_NEWS_FUTURE_TOLERANCE_DAYS", "1").strip())
OUTPUT_JSON_PATH = os.getenv(
    "GOVERNMENT_NEWS_OUTPUT_JSON",
    str(Path(__file__).resolve().parent.parent / "backend" / "_lib" / "mock_government_data.json"),
).strip()
CURRENT_YEAR = str(datetime.now(timezone.utc).year)
PREVIOUS_YEAR = str(datetime.now(timezone.utc).year - 1)

# =========================
# 1. SOURCE + FILTER SETUP
# =========================
# Add more RSS countries here when an official and stable RSS feed exists.
RSS_SOURCES = [
    {
        "country_code": "AU",
        "country_name": "Australia",
        "institution_name": "RBA",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.rba.gov.au/rss/rss-cb-media-releases.xml",
        "language": "en",
    },
    {
        "country_code": "US",
        "country_name": "United States",
        "institution_name": "FED",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.federalreserve.gov/feeds/press_all.xml",
        "language": "en",
    },
    {
        "country_code": "UK",
        "country_name": "United Kingdom",
        "institution_name": "BOE",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.bankofengland.co.uk/rss/news",
        "language": "en",
    },
    {
        "country_code": "EU",
        "country_name": "European Union",
        "institution_name": "ECB",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.ecb.europa.eu/rss/press.html",
        "language": "en",
    },
    {
        "country_code": "CA",
        "country_name": "Canada",
        "institution_name": "BOC",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.bankofcanada.ca/utility/news/feed/",
        "language": "en",
    },
    {
        "country_code": "JP",
        "country_name": "Japan",
        "institution_name": "BOJ",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.boj.or.jp/en/rss/whatsnew.xml",
        "language": "en",
    },
    {
        "country_code": "SG",
        "country_name": "Singapore",
        "institution_name": "MAS",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.mas.gov.sg/rss",
        "language": "en",
        "direct_items": [
            {
                "url": "https://www.sgpc.gov.sg/api/file/getfile/Media%20release_MAS%20Announces%20Expansion%20of%20Equity%20Market%20Development%20Programme.pdf?path=%2Fsgpcmedia%2Fmedia_releases%2Fmas%2Fpress_release%2FP-20260212-2%2Fattachment%2FMedia+release_MAS+Announces+Expansion+of+Equity+Market+Development+Programme.pdf",
                "title": "MAS Announces Expansion of Equity Market Development Programme",
                "summary": "MAS expands the Equity Market Development Programme to support Singapore equities and capital markets.",
                "published_at": "2026-02-12",
                "domains": ["stocks"],
            },
            {
                "url": "https://www.sgpc.gov.sg/api/file/getfile/Media%20release_Singapore%20Strengthens%20Position%20as%20Third%20Largest%20Global%20FX%20Centre.pdf?path=%2Fsgpcmedia%2Fmedia_releases%2Fmas%2Fpress_release%2FP-20251001-2%2Fattachment%2FMedia+release_Singapore+Strengthens+Position+as+Third+Largest+Global+FX+Centre.pdf",
                "title": "Singapore Strengthens Position as Third Largest Global FX Centre",
                "summary": "MAS reports stronger foreign exchange trading activity and market depth in Singapore.",
                "published_at": "2025-10-01",
                "domains": ["fx"],
            },
        ],
        "list_urls": [
            "https://www.mas.gov.sg/news/media-releases",
            "https://www.mas.gov.sg/news-and-publications/media-releases",
        ],
        "allowed_domains": ["mas.gov.sg"],
        "candidate_url_regexes": [
            r"/(?:news|news-and-publications)/media-releases/",
            r"/media-releases/\d{4}/",
        ],
        "article_url_regexes": [
            r"/(?:news|news-and-publications)/media-releases/",
            r"/media-releases/\d{4}/",
        ],
        "include_url_keywords": ["media-releases", "media-release"],
        "fallback_domains": ["finance_general"],
        "include_title_keywords": [
            "exchange rate",
            "foreign exchange",
            "inflation",
            "monetary policy",
            "interest rate",
            "financial",
            "economy",
            "payment",
            "payments",
            "digital asset",
            "digital token",
            "bond",
            "security",
            "securities",
            "capital",
            "market",
        ],
    },
    {
        "country_code": "IN",
        "country_name": "India",
        "institution_name": "RBI",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.rbi.org.in/Scripts/RSS.aspx",
        "language": "en",
        "list_urls": [
            "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=",
        ],
        "allowed_domains": ["rbi.org.in"],
        "candidate_url_regexes": [r"BS_PressReleaseDisplay\.aspx\?prid=\d+"],
        "allow_documents": True,
    },
    {
        "country_code": "CH",
        "country_name": "Switzerland",
        "institution_name": "SNB",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.snb.ch/public/en/rss/pressrel",
        "language": "en",
        "list_urls": [
            "https://www.snb.ch/en/media",
        ],
        "allowed_domains": ["snb.ch"],
        "candidate_url_regexes": [
            r"/en/.+(monetary|policy|exchange|interest|inflation|financial|press|news)",
        ],
        "article_url_regexes": [
            r"/en/.+(monetary|policy|exchange|interest|inflation|financial|press|news)",
        ],
        "include_url_keywords": [
            "monetary",
            "policy",
            "exchange",
            "interest",
            "inflation",
            "financial",
            "press",
            "news",
        ],
        "fallback_domains": ["finance_general"],
        "include_title_keywords": [
            "monetary policy",
            "interest rate",
            "inflation",
            "exchange rate",
            "financial stability",
            "financial market",
            "franc",
            "foreign exchange",
            "debt",
            "bond",
        ],
    },
    {
        "country_code": "NZ",
        "country_name": "New Zealand",
        "institution_name": "RBNZ",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.rbnz.govt.nz/rss",
        "language": "en",
        "direct_items": [
            {
                "url": "https://www.rbnz.govt.nz/news-and-events/news/2026/02/ocr-on-hold-at-2-25-with-inflation-expected-to-fall",
                "title": "OCR on hold at 2.25% with inflation expected to fall",
                "summary": "The RBNZ holds the OCR and discusses inflation, economic recovery, and monetary policy conditions.",
                "published_at": "2026-02-18",
                "domains": ["fx"],
            },
            {
                "url": "https://www.rbnz.govt.nz/news-and-events/news/2026/03/rbnz-releases-summary-of-submissions-and-key-decisions-from-liquidity-management-consultation",
                "title": "RBNZ releases Summary of Submissions and Key Decisions from Liquidity Management Consultation",
                "summary": "The RBNZ outlines liquidity management changes and weekly operations to support market liquidity and monetary policy implementation.",
                "published_at": "2026-03-19",
                "domains": ["fx"],
            },
            {
                "url": "https://www.rbnz.govt.nz/financial-markets/domestic-markets/domestic-markets-media-releases-listing-page/2026/02/reserve-bank-financial-markets-statement-february-2026",
                "title": "Reserve Bank Financial Markets Statement February 2026",
                "summary": "The RBNZ confirms standing facility pricing, bond lending terms, and financial markets settings.",
                "published_at": "2026-02-19",
                "domains": ["fx"],
            },
        ],
        "list_urls": [
            "https://www.rbnz.govt.nz/en/home",
            "https://www.rbnz.govt.nz/",
        ],
        "allowed_domains": ["rbnz.govt.nz"],
        "candidate_url_regexes": [
            r"/news(?:-and-events)?/news/",
            r"/news/",
        ],
        "article_url_regexes": [
            r"/news(?:-and-events)?/news/",
            r"/news/",
        ],
        "include_url_keywords": ["/news/"],
        "fallback_domains": ["finance_general"],
        "include_title_keywords": [
            "inflation",
            "cash rate",
            "monetary policy",
            "financial stability",
            "exchange rate",
            "liquidity",
            "funding",
            "economy",
            "governor",
            "review",
            "financial",
            "ocr",
            "decision",
            "submissions",
        ],
    },
    {
        "country_code": "RS",
        "country_name": "Serbia",
        "institution_name": "NBS",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://nbs.rs/system/modules/yu.nbs.news/elements/responsive/RSSnews.xml?kategorija=191&konverzija=no&lang=en",
        "language": "en",
        "direct_items": [
            {
                "url": "https://www.nbs.rs/en/scripts/showcontent/index.html?id=21226",
                "title": "Key policy rate kept on hold",
                "summary": "The National Bank of Serbia kept the key policy rate and standing facility rates unchanged.",
                "published_at": "2026-02-12",
                "domains": ["fx"],
            },
            {
                "url": "https://www.nbs.rs/en/scripts/showcontent/index.html?id=21153&konverzija=no",
                "title": "NBS extends exchange market stability measures by thirty days",
                "summary": "The National Bank of Serbia extended measures aimed at preserving exchange market stability and foreign cash supply.",
                "published_at": "2026-01-08",
                "domains": ["fx"],
            },
        ],
        "list_urls": [
            "https://www.nbs.rs/en/drugi-nivo-navigacije/pres/",
            "https://www.nbs.rs/en/indeks/",
        ],
        "allowed_domains": ["nbs.rs", "www.nbs.rs"],
        "candidate_url_regexes": [r"/scripts/showcontent/index\.html\?id=\d+"],
        "article_url_regexes": [r"/scripts/showcontent/index\.html\?id=\d+"],
        "include_url_keywords": ["/scripts/showcontent/index.html?id="],
        "fallback_domains": ["finance_general"],
        "include_title_keywords": [
            "key policy rate",
            "exchange market",
            "foreign exchange",
            "interest rate",
            "inflation",
            "financial stability",
            "payment",
            "reserves",
            "liquidity",
        ],
    },
    {
        "country_code": "LT",
        "country_name": "Lithuania",
        "institution_name": "Bank of Lithuania",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.lb.lt/en/news/rss",
        "language": "en",
        "direct_items": [
            {
                "url": "https://www.lb.lt/en/news/lietuvos-bankas-the-economy-will-grow-rapidly-but-inflation-will-be-higher-than-expected",
                "title": "Lietuvos bankas: the economy will grow rapidly, but inflation will be higher than expected",
                "summary": "The Bank of Lithuania updated its economic outlook and inflation projections.",
                "published_at": "2026-04-02",
                "domains": ["fx"],
            },
            {
                "url": "https://www.lb.lt/en/news/in-february-2026-interest-rates-on-deposits-fell-while-those-on-loans-rose",
                "title": "In February 2026, interest rates on deposits fell, while those on loans rose",
                "summary": "The Bank of Lithuania reported changes in deposit and loan interest rates for February 2026.",
                "published_at": "2026-03-26",
                "domains": ["fx"],
            },
        ],
        "list_urls": [
            "https://www.lb.lt/en/news",
        ],
        "allowed_domains": ["lb.lt", "www.lb.lt"],
        "candidate_url_regexes": [r"/en/news/[a-z0-9-]+$"],
        "article_url_regexes": [r"/en/news/[a-z0-9-]+$"],
        "include_url_keywords": ["/en/news/"],
        "fallback_domains": ["finance_general"],
        "include_title_keywords": [
            "inflation",
            "interest rates",
            "deposits",
            "loans",
            "balance of payments",
            "payment",
            "financial market",
            "digital euro",
            "crypto asset",
            "economic",
        ],
    },
    {
        "country_code": "IS",
        "country_name": "Iceland",
        "institution_name": "Central Bank of Iceland",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://sedlabanki.is/api/documents/views/greinasafn-si/RSS/Frettatilkynningar",
        "language": "is",
        "list_urls": [
            "https://sedlabanki.is/frettir-og-utgefid-efni/askrift-og-rss/",
            "https://sedlabanki.is/",
        ],
        "allowed_domains": ["sedlabanki.is", "www.sedlabanki.is"],
        "fallback_domains": ["finance_general"],
        "include_title_keywords": [
            "verðbólga",
            "vextir",
            "gjaldeyrisforði",
            "gjaldeyrismarkaður",
            "greiðslur",
            "fjármálastöðugleiki",
            "peningastefna",
            "mynt",
            "skýrsla",
        ],
    },

    {
        "country_code": "BW",
        "country_name": "Botswana",
        "institution_name": "Bank of Botswana",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.bankofbotswana.bw/rss/press_releases",
        "language": "en",
    },

    {
        "country_code": "CO",
        "country_name": "Colombia",
        "institution_name": "Banco de la República",
        "institution_type": "central_bank",
        "source_type": "rss",
        "rss_url": "https://www.banrep.gov.co/en/noticias-rss",
        "language": "en",
        "list_urls": [
            "https://www.banrep.gov.co/en/press-releases",
            "https://www.banrep.gov.co/en/press-releases-board",
        ],
        "base_url": "https://www.banrep.gov.co",
        "allowed_domains": ["banrep.gov.co", "www.banrep.gov.co"],
        "article_url_regexes": [
            r"/en/news/",
            r"/en/publications-research/monetary-policy-report/",
        ],
        "candidate_url_regexes": [
            r"/en/news/",
            r"/en/publications-research/monetary-policy-report/",
        ],
        "include_url_keywords": [
            "/en/news/",
            "monetary-policy-report",
            "press-releases",
            "board-directors",
            "benchmark-rate",
        ],
        "exclude_url_keywords": [
            "calendar",
            "statistics",
            "research",
            "vacancy",
            "tender",
            "procurement",
            "schedule",
        ],
        "candidate_title_keywords": [
            "benchmark rate",
            "monetary policy",
            "policy report",
            "foreign currency",
            "exchange rate",
            "financial markets",
            "reserves",
            "board of directors",
            "minutes",
        ],
        "exclude_title_keywords": [
            "calendar",
            "statistics",
            "working paper",
            "vacancy",
            "tender",
            "procurement",
            "schedule",
        ],
        "selectors": {
            "link_selectors": [
                "a[href*='/en/news/']",
                "a[href*='/en/publications-research/monetary-policy-report/']",
            ],
            "content_selectors": [
                "article",
                "main",
                ".content",
                ".article-content",
                ".news-content",
            ],
            "date_selectors": [
                "time",
                ".date",
                "[class*='date']",
            ],
            "title_selectors": [
                "h1",
                "h2",
                ".title",
            ],
        },
        "fallback_domains": ["fx"],
        "direct_items": [
            {
                "url": "https://www.banrep.gov.co/en/news/board-directors-january-2026",
                "title": "The Board of Directors of Banco de la República decided by majority vote to increase the benchmark rate by 100 basis points (bps) to 10.25%",
                "published_at": "2026-01-30",
                "domains": ["fx"],
            },
            {
                "url": "https://www.banrep.gov.co/en/news/monetary-policy-report-january-2026",
                "title": "Monetary Policy Report - January 2026",
                "published_at": "2026-02-03",
                "domains": ["fx"],
            }
        ],
    },

]

# Add more HTML / non-RSS countries in government_sources.py.
MERGED_GOVERNMENT_SOURCES = GOVERNMENT_SOURCES + RSS_SOURCES + PRIORITY_GOVERNMENT_SOURCES
SELECTED_COUNTRY_CODES = {
    code.strip().upper()
    for code in os.getenv("GOVERNMENT_NEWS_COUNTRIES", "").split(",")
    if code.strip()
}

COUNTRY_REGION_MAP = {
    "ID": "southeast_asia",
    "TH": "southeast_asia",
    "MY": "southeast_asia",
    "PH": "southeast_asia",
    "VN": "southeast_asia",
    "SG": "southeast_asia",
    "KH": "southeast_asia",
    "LA": "southeast_asia",
    "MM": "southeast_asia",
    "PK": "south_asia",
    "BD": "south_asia",
    "IN": "south_asia",
    "LK": "south_asia",
    "NP": "south_asia",
    "IR": "middle_east",
    "IQ": "middle_east",
    "IL": "middle_east",
    "QA": "middle_east",
    "KW": "middle_east",
    "OM": "middle_east",
    "JO": "middle_east",
    "BH": "middle_east",
    "SA": "middle_east",
    "AE": "middle_east",
    "TR": "middle_east",
    "JP": "east_asia",
    "CN": "east_asia",
    "KR": "east_asia",
    "KZ": "central_asia",
    "UZ": "central_asia",
    "US": "north_america",
    "CA": "north_america",
    "MX": "north_america",
    "UK": "europe",
    "CH": "europe",
    "EU": "europe",
    "AL": "europe",
    "AM": "europe",
    "AT": "europe",
    "BE": "europe",
    "BG": "europe",
    "DE": "europe",
    "LU": "europe",
    "FR": "europe",
    "HR": "europe",
    "GE": "europe",
    "SI": "europe",
    "RS": "europe",
    "IE": "europe",
    "IT": "europe",
    "LT": "europe",
    "LV": "europe",
    "EE": "europe",
    "IS": "europe",
    "CY": "europe",
    "ES": "europe",
    "MK": "europe",
    "MT": "europe",
    "NL": "europe",
    "SE": "europe",
    "AU": "oceania",
    "NZ": "oceania",
    "NO": "europe",
    "DK": "europe",
    "FI": "europe",
    "PT": "europe",
    "CZ": "europe",
    "HU": "europe",
    "RO": "europe",
    "GR": "europe",
    "UA": "europe",
    "SK": "europe",
    "EC": "south_america",
    "UY": "south_america",
    "PY": "south_america",
    "BO": "south_america",
    "AR": "south_america",
    "BR": "south_america",
    "CL": "south_america",
    "CO": "south_america",
    "PE": "south_america",
    "PA": "central_america",
    "CR": "central_america",
    "GT": "central_america",
    "DO": "caribbean",
    "DZ": "africa",
    "BW": "africa",
    "CI": "africa",
    "EG": "africa",
    "ET": "africa",
    "GH": "africa",
    "KE": "africa",
    "MA": "africa",
    "MG": "africa",
    "NG": "africa",
    "TN": "africa",
    "ZA": "africa",
    "ZM": "africa",
    "ZW": "africa",
}

PRESS_HINTS = [
    "press",
    "release",
    "news",
    "media",
    "announcement",
    "statement",
    "speech",
    "publication",
    "update",
    "notice",
    "advisory",
    "monetary",
    "policy",
]

DOMAIN_KEYWORDS = {
    "macro": [
        "gdp",
        "gross domestic product",
        "economic growth",
        "growth outlook",
        "economic outlook",
        "economic activity",
        "economic bulletin",
        "economic update",
        "macroeconomic",
        "macroeconomic outlook",
        "inflation",
        "cpi",
        "consumer price index",
        "ppi",
        "producer price index",
        "employment",
        "unemployment",
        "labor market",
        "labour market",
        "pmi",
        "purchasing managers",
        "industrial production",
        "retail sales",
        "business sentiment",
        "confidence indicator",
        "forecast",
        "projections",
    ],
    "monetary_policy": [
        "monetary policy",
        "monetary policy committee",
        "policy rate",
        "interest rate",
        "interest rates",
        "cash rate",
        "official cash rate",
        "benchmark rate",
        "base rate",
        "overnight policy rate",
        "deposit rate",
        "lending rate",
        "refinancing rate",
        "repo rate",
        "reserve requirement",
        "standing facility",
        "liquidity",
        "money market",
        "interbank market",
        "inter-bank market",
        "market operations",
        "open market operations",
    ],
    "external_sector": [
        "foreign exchange",
        "forex",
        "fx",
        "exchange rate",
        "exchange rates",
        "currency",
        "currencies",
        "foreign reserves",
        "foreign exchange reserves",
        "international reserves",
        "reserve",
        "reserves",
        "balance of payments",
        "current account",
        "trade balance",
        "investment position",
        "international investment position",
        "remittance",
        "remittances",
        "fx intervention",
    ],
    "fiscal": [
        "budget",
        "budget policy statement",
        "fiscal",
        "fiscal deficit",
        "public debt",
        "debt management",
        "debt strategy",
        "government debt",
        "treasury",
        "treasury bill",
        "treasury bills",
        "treasury bond",
        "treasury bonds",
        "government bond",
        "government bonds",
        "sovereign bond",
        "sovereign bonds",
        "bond issuance",
        "issuance",
        "auction",
        "auctions",
        "borrowing",
        "financing",
    ],
    "stocks": [
        "stock",
        "stocks",
        "equity",
        "equities",
        "share",
        "shares",
        "capital market",
        "capital markets",
        "securities",
        "bond",
        "bonds",
        "sukuk",
        "chứng khoán",
        "co phieu",
        "cổ phiếu",
        "trái phiếu",
        "trai phieu",
        "listed company",
        "listed companies",
        "ipo",
        "bourse",
        "capital securities",
        "subordinated notes",
        "floating rate notes",
        "notes issuance",
        "bond issuance",
        "bonos",
        "valores",
        "mercado de valores",
        "emisión de bonos",
        "emision de bonos",
        "deuda pública",
        "deuda publica",
    ],
    "fx": [
        "foreign exchange",
        "forex",
        "fx",
        "exchange rate",
        "exchange rates",
        "currency",
        "currencies",
        "reserve",
        "reserves",
        "dollar",
        "ngoại tệ",
        "ngoại hối",
        "ngoai hoi",
        "liên ngân hàng",
        "lien ngan hang",
        "dự trữ ngoại hối",
        "du tru ngoai hoi",
        "سعر الصرف",
        "الدولار",
        "العملة",
        "احتياطي",
        "intervention",
        "remittance",
        "remittances",
        "policy rate",
        "bi-rate",
        "interest rate",
        "interest rates",
        "money market",
        "interbank market",
        "inter-bank market",
        "local currency swap",
        "swap arrangement",
        "foreign reserves",
        "foreign exchange reserves",
        "liquidity",
        "domestic liquidity",
        "statement of affairs",
        "banking department",
        "tasa de interés",
        "tasa de interes",
        "tasa de política monetaria",
        "tasa de politica monetaria",
        "tipo de cambio",
        "reservas internacionales",
        "política monetaria",
        "politica monetaria",
        "mercado cambiario",
        "dólar",
        "dolar",
        "colón",
        "guaraní",
        "guarani",
        "peso dominicano",
        "remesas",
    ],
    "bitcoin": [
        "bitcoin",
        "btc",
        "crypto",
        "cryptocurrency",
        "cryptocurrencies",
        "digital asset",
        "digital assets",
        "virtual asset",
        "virtual assets",
        "stablecoin",
        "stablecoins",
        "token",
        "tokens",
        "blockchain",
        "cbdc",
        "tài sản số",
        "tai san so",
        "tiền số",
        "tien so",
        "الأصول الرقمية",
        "العملات المشفرة",
    ],
    "gold": [
        "gold",
        "bullion",
        "precious metal",
        "precious metals",
        "xau",
        "gold reserve",
        "gold reserves",
        "vàng",
        "vang",
        "الذهب",
        "oro",
        "reservas de oro",
    ],
}

GENERAL_FINANCE_KEYWORDS = [
    "financial market",
    "financial markets",
    "financial stability",
    "banking",
    "monetary policy",
    "policy rate",
    "bi-rate",
    "interest rate",
    "interest rates",
    "payments",
    "payment systems",
    "bond",
    "bonds",
    "treasury",
    "treasury bill",
    "treasury bills",
    "treasury bond",
    "treasury bonds",
    "public debt",
    "debt issuance",
    "public debt issuance",
    "tawarruq",
    "government bonds",
    "government bond",
    "government ijara sukuk",
    "sovereign bond",
    "sovereign bonds",
    "base rate",
    "policy decision",
    "overnight policy rate",
    "external sector",
    "market operations",
    "liquidity review",
    "government securities",
    "government debt",
    "financial inclusion",
    "market development",
    "banknotes",
    "swap arrangement",
    "local currency swap",
    "financial assets",
    "foreign reserves",
    "foreign exchange reserves",
    "capital market",
    "interbank market",
    "inter-bank market",
    "money market",
    "credit institutions",
    "auction",
    "auctions",
    "sukuk",
    "issuance",
    "issuances",
    "lãi suất",
    "lai suat",
    "thị trường tiền tệ",
    "thi truong tien te",
    "ngoại tệ",
    "ngoại hối",
    "ngoai hoi",
    "سوق",
    "مصرفي",
    "تمويل",
    "سندات",
]

DIRECT_INDICATOR_KEYWORDS = [
    "gdp",
    "gross domestic product",
    "growth rate",
    "economic growth",
    "quarterly growth",
    "annual growth",
    "cpi",
    "consumer price index",
    "core inflation",
    "inflation",
    "inflation rate",
    "ppi",
    "producer price index",
    "policy rate",
    "interest rate",
    "interest rates",
    "base rate",
    "reference rate",
    "deposit rate",
    "lending rate",
    "overnight rate",
    "repo rate",
    "exchange rate",
    "exchange rates",
    "foreign exchange",
    "foreign reserves",
    "foreign exchange reserves",
    "international reserves",
    "reserve assets",
    "reserve money",
    "money supply",
    "m1",
    "m2",
    "credit growth",
    "loan growth",
    "bank lending",
    "balance of payments",
    "current account",
    "trade balance",
    "international investment position",
    "unemployment",
    "employment",
    "jobless rate",
    "industrial production",
    "retail sales",
    "pmi",
    "purchasing managers",
    "monetary policy committee",
    "treasury bill",
    "treasury bills",
    "government securities",
    "government bond",
    "government bonds",
    "bond auction",
    "auction allotment",
    "yield",
    "coupon",
    "taux d'inflation",
    "taux de change",
    "taux d'interet",
    "taux d'intérêt",
    "croissance du pib",
    "pib",
    "reserves de change",
    "réserves de change",
    "balance des paiements",
    "inflacion",
    "inflación",
    "indice de precios",
    "pib trimestral",
    "crecimiento del pib",
    "tasa de interes",
    "tasa de interés",
    "tipo de cambio",
    "reservas internacionales",
    "balanza de pagos",
    "raport asupra inflației",
    "raport asupra inflatiei",
    "rata dobânzii",
    "rata dobanzii",
    "rezerve internaționale",
    "rezerve internationale",
    "balanța de plăți",
    "balanta de plati",
]

INDICATOR_REPORTING_PERIOD_KEYWORDS = [
    "monthly",
    "quarterly",
    "annual",
    "annually",
    "month-on-month",
    "quarter-on-quarter",
    "year-on-year",
    "y/y",
    "m/m",
    "q/q",
    "q1",
    "q2",
    "q3",
    "q4",
    "month of",
    "quarter of",
    "for the quarter",
    "for the month",
    "for the year",
    "in january",
    "in february",
    "in march",
    "in april",
    "in may",
    "in june",
    "in july",
    "in august",
    "in september",
    "in october",
    "in november",
    "in december",
]

NON_INDICATOR_NEWS_KEYWORDS = [
    "appointment",
    "appointments",
    "management committee",
    "retires",
    "retirement",
    "resigns",
    "delegation",
    "courtesy call",
    "receives a delegation",
    "memorandum of understanding",
    "mou",
    "conference",
    "forum",
    "seminar",
    "speech",
    "remarks",
    "opening ceremony",
    "workshop",
    "visit",
    "visited",
    "financial literacy",
    "career",
    "recruitment",
    "vacancy",
    "award",
    "competition",
    "scholarship",
    "museum",
    "holiday",
    "condolence",
    "csr",
    "training program",
]

INDICATOR_URL_HINTS = [
    "inflation",
    "cpi",
    "ppi",
    "gdp",
    "policy-rate",
    "policy_rate",
    "interest-rate",
    "interest_rate",
    "exchange-rate",
    "exchange_rate",
    "reserves",
    "reserve",
    "balance-of-payments",
    "balance_of_payments",
    "current-account",
    "current_account",
    "monetary-policy",
    "monetary_policy",
    "treasury-bill",
    "treasury_bill",
    "government-securities",
    "government_securities",
    "bond-auction",
    "bond_auction",
    "statistical",
    "statistics",
]

NUMERIC_EVIDENCE_PATTERNS = [
    r"\b\d+(?:[.,]\d+)?\s*(?:%|percent|percentage points?|pct)\b",
    r"\b\d+(?:[.,]\d+)?\s*(?:basis points?|bps)\b",
    r"\b(?:usd|eur|gbp|cad|aud|nzd|jpy|cny|bhd|qar|kwd|omr|pkr|bdt|lak|mnt|ron|pln|dzd|zmk|zmw)\s*\d",
    r"\b\d+(?:[.,]\d+)?\s*(?:usd|eur|gbp|cad|aud|nzd|jpy|cny|bhd|qar|kwd|omr|pkr|bdt|lak|mnt|ron|pln|dzd|zmk|zmw)\b",
    r"\b\d+(?:[.,]\d+)?\s*(?:million|billion|trillion|mn|bn|mln|bln)\b",
    r"\b\d+(?:[.,]\d+)?\s*(?:points|index)\b",
]

GENERIC_TITLE_BLACKLIST = [
    "title",
    "news",
    "press release",
    "press releases",
    "announcements",
    "circulars/circular letters",
    "public holiday",
    "publications",
    "news and articles",
    "news and media",
    "1 news & media back news & media",
    "latest news from the bot",
    "what's new at bot",
    "monetary policy",
    "monetary policy target",
    "mpc meetings",
    "monetary operations",
    "about monetary policy",
    "financial markets",
    "price stability",
    "media and research",
    "bsp live",
    "research and publications",
    "bangladesh bank",
    "policy interest rate",
    "israel's banking system",
    "bank negara malaysia",
    "fast public browse",
    "retail price",
    "state bank of pakistan",
    "news page",
    "bank of thailand",
    "ministry news archive",
    "banco central de la república dominicana",
    "banco central de la republica dominicana",
    "inicio",
    "banco central del paraguay",
    "inicio - banco central del paraguay",
]

GENERIC_URL_BLACKLIST = [
    "/our-roles/",
    "/economic-roles/",
    "/regular-publications/",
    "/research-and-publications/",
    "mprarchives",
    "scheduleofmeetings",
    "pricestability",
    "medialist.aspx",
    "bsplivestream",
    "/news/section/",
    "fastpublicbrowseservlet.do?mode=main",
    "/news-category/",
    "/en/home.html",
    "/en/news-and-media.html",
]

TARGET_MARKET_KEYWORDS = [
    "foreign exchange",
    "fx",
    "exchange rate",
    "exchange company",
    "exchange companies",
    "reserve",
    "reserves",
    "gold",
    "bullion",
    "bitcoin",
    "crypto",
    "cryptocurrency",
    "digital asset",
    "digital assets",
    "virtual asset",
    "stablecoin",
    "token",
    "blockchain",
    "cbdc",
    "stock",
    "stocks",
    "equity",
    "equities",
    "securities",
    "capital market",
    "capital markets",
    "bond",
    "bonds",
    "government bond",
    "government bonds",
    "public debt",
    "debt issuance",
    "public debt issuance",
    "tawarruq",
    "sukuk",
    "issuance",
    "issuances",
    "auction",
    "auctions",
    "payment system",
    "payment systems",
    "payment account",
    "payment accounts",
    "bank account",
    "bank accounts",
    "digital payment",
    "digital payments",
    "cross-border payment",
    "cross-border payments",
    "remittance",
    "remittances",
    "interbank market",
    "inter-bank market",
    "money market",
    "policy rate",
    "base rate",
    "overnight policy rate",
    "bi-rate",
    "interest rate",
    "interest rates",
    "liquidity",
    "liquidity position",
    "market operations",
    "external sector",
    "financial stability",
    "green finance",
    "financial services",
    "banking services",
    "foreign exchange reserves",
    "capital securities",
    "subordinated notes",
    "floating rate notes",
    "ngoại tệ",
    "ngoại hối",
    "ngoai hoi",
    "chứng khoán",
    "co phieu",
    "cổ phiếu",
    "trái phiếu",
    "trai phieu",
    "lãi suất",
    "lai suat",
    "سعر الصرف",
    "الذهب",
    "سندات",
    "tasa de politica monetaria",
    "tasa de política monetaria",
    "tasa de interes",
    "tasa de interés",
    "tipo de cambio",
    "reservas internacionales",
    "politica monetaria",
    "política monetaria",
    "mercado cambiario",
    "deuda publica",
    "deuda pública",
    "bonos",
    "inflacion",
    "inflación",
    "pagos instantaneos",
    "pagos instantáneos",
    "sistema de pagos",
    "divisas",
    "moneda",
]

OFF_TARGET_KEYWORDS = [
    "consumer confidence",
    "consumer survey",
    "retail sales survey",
    "broad money",
    "external debt",
    "financial literacy",
    "career",
    "recruitment",
    "vacancy",
    "award",
    "competition",
    "scholarship",
    "museum",
    "holiday",
    "state welfare registration scheme",
    "balikbayan boxes",
]

MACRO_PRIORITY_KEYWORDS = [
    "gdp",
    "gross domestic product",
    "economic growth",
    "economic outlook",
    "macroeconomic",
    "inflation",
    "cpi",
    "consumer price index",
    "ppi",
    "employment",
    "unemployment",
    "pmi",
    "industrial production",
    "retail sales",
    "monetary policy",
    "policy rate",
    "interest rate",
    "cash rate",
    "benchmark rate",
    "financial stability report",
    "economic bulletin",
    "economic update",
    "balance of payments",
    "current account",
    "international reserves",
    "foreign exchange reserves",
    "exchange rate",
    "foreign exchange",
    "budget",
    "fiscal",
    "public debt",
    "debt management",
    "treasury bond",
    "treasury bill",
    "government bond",
    "bond issuance",
    "auction",
]

MACRO_EXCLUDE_KEYWORDS = [
    "appointed",
    "appointment",
    "appoints",
    "governor appointed",
    "deputy governor",
    "meets",
    "meeting with",
    "receives",
    "received in audience",
    "audience with",
    "participate in",
    "participates in",
    "annual meetings",
    "speech",
    "speeches",
    "remarks",
    "conference",
    "forum",
    "seminar",
    "workshop",
    "visit",
    "visits",
    "memorandum",
    "mou",
    "cooperation",
    "partnership",
    "award",
    "anniversary",
    "holiday notice",
    "public holiday",
    "telephone scams",
    "fraudulent schemes",
    "impersonating",
    "revealing personal data",
    "financial education",
    "international fair",
    "for reuters",
    "press briefing",
    "numismatic",
    "collector coin",
    "collector coins",
    "commemorative coin",
    "podcast",
    "competition in financial knowledge",
    "public lecture",
    "lecture by",
    "visiting latvia",
    "spring meetings",
    "meet with high officials",
    "conferencia de prensa",
    "news and articles",
]

GENERIC_TITLE_CONTAINS = [
    "search for latest updates",
    "latest news from the bot",
    "what's new at bot",
    "back news & media",
    "media and research",
    "publications and reports",
    "multimedia resources",
    "about the bank",
    "financial institutions holiday",
    "official financial update",
    "official financial market update",
    "governor's statement",
    "governor’s statement",
    "for reuters",
    "minutas de reuniones cpm",
]

HARD_EXCLUDE_KEYWORDS = [
    "public holiday",
    "holiday",
    "telephone scams",
    "scam",
    "scammers",
    "fraudulent schemes",
    "impersonating",
    "revealing personal data",
    "financial education",
    "international fair",
    "for reuters",
    "governor's statement",
    "governor’s statement",
    "speech by",
    "remarks by",
    "press briefing",
    "board of directors extended",
    "director extended",
    "numismatic",
    "collector coin",
    "collector coins",
    "commemorative coin",
    "podcast",
    "competition in financial knowledge",
    "public lecture",
    "lecture by",
    "news and articles",
    "publications",
    "visiting latvia",
    "meet with high officials",
    "conferencia de prensa",
]

NAVIGATION_TEXT_KEYWORDS = [
    "search for latest updates",
    "see all",
    "view all",
    "manage dashboard",
    "latest news from the bot",
    "what's new at bot",
    "latest speeches",
    "activities and events",
    "publications and reports",
    "multimedia resources",
    "calendar",
    "speeches",
    "holidays",
    "about the bank",
    "read more",
]

NAVIGATION_URL_HINTS = [
    "/en/home.html",
    "/en/news-and-media.html",
    "medialist.aspx",
    "speeches.html",
    "activities.html",
    "calendar.aspx",
    "publicationsandreports",
    "multimediaresources",
    "aboutthebank",
]

NEWS_ACTION_KEYWORDS = [
    "announces",
    "announce",
    "announced",
    "issues",
    "issued",
    "decides",
    "decision",
    "published",
    "publishes",
    "signed",
    "signs",
    "launches",
    "renewal",
    "arrangement",
    "auction",
    "report",
    "statement",
    "forecast",
    "developments",
    "meeting",
    "liquidity",
    "swap",
    "reserves",
]

SUMMARY_SENTENCE_LIMIT = 2
SUMMARY_CHAR_LIMIT = 220
STRICT_DIRECT_INDICATOR_FILTER = os.getenv(
    "GOVERNMENT_NEWS_STRICT_INDICATOR_FILTER",
    "true",
).strip().lower() not in {"0", "false", "no", "off"}


class _SimpleAnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: List[Dict[str, str]] = []
        self._current_href: Optional[str] = None
        self._text_parts: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() == "a":
            self._current_href = dict(attrs).get("href")
            self._text_parts = []

    def handle_data(self, data: str) -> None:
        if self._current_href is not None:
            self._text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._current_href is not None:
            text = normalize_text(" ".join(self._text_parts))
            self.links.append({"href": self._current_href, "text": text})
            self._current_href = None
            self._text_parts = []


def _extract_title_fallback(raw_html: str) -> Optional[str]:
    match = re.search(r"<title[^>]*>(.*?)</title>", raw_html, flags=re.IGNORECASE | re.DOTALL)
    if not match:
        return None
    return normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", match.group(1))))


def _extract_meta_content(raw_html: str, attr_name: str, attr_value: str) -> Optional[str]:
    pattern = (
        rf"<meta[^>]+{attr_name}\s*=\s*[\"']{re.escape(attr_value)}[\"'][^>]+content\s*=\s*[\"'](.*?)[\"']"
        rf"|<meta[^>]+content\s*=\s*[\"'](.*?)[\"'][^>]+{attr_name}\s*=\s*[\"']{re.escape(attr_value)}[\"']"
    )
    match = re.search(pattern, raw_html, flags=re.IGNORECASE | re.DOTALL)
    if not match:
        return None
    content = match.group(1) or match.group(2)
    return normalize_text(html.unescape(content)) if content else None


def normalize_text(text: Optional[str]) -> str:
    normalized = html.unescape(text or "")
    normalized = re.sub(r"[\u200b-\u200f\u2060\ufeff]+", " ", normalized)
    if any(marker in normalized for marker in ["Ã", "â", "Â", "Ø", "Ù", "Ä", "á»"]):
        try:
            repaired = normalized.encode("latin-1", errors="ignore").decode("utf-8", errors="ignore")
            if repaired:
                normalized = repaired
        except Exception:
            pass
    return re.sub(r"\s+", " ", normalized).strip()


def load_finbert():
    global FINBERT_PIPELINE, FINBERT_LOAD_ATTEMPTED, FINBERT_LOAD_ERROR

    if FINBERT_PIPELINE is not None:
        return FINBERT_PIPELINE
    if FINBERT_LOAD_ATTEMPTED:
        return None

    FINBERT_LOAD_ATTEMPTED = True
    if hf_pipeline is None:
        FINBERT_LOAD_ERROR = "transformers is not installed"
        return None

    try:
        FINBERT_PIPELINE = hf_pipeline(
            "sentiment-analysis",
            model="ProsusAI/finbert",
        )
        FINBERT_LOAD_ERROR = ""
        return FINBERT_PIPELINE
    except Exception as exc:
        FINBERT_LOAD_ERROR = f"{type(exc).__name__}: {exc}"
        FINBERT_PIPELINE = None
        return None


_SITE_NAME_SUFFIXES = [
    r"\s*-\s*official website.*$",
    r"\s*-\s*Banco Central del? [\w\s]+$",
    r"\s*\|\s*Banco Central.*$",
    r"\s*-\s*Superintendencia de [\w\s]+$",
]


def clean_title(text: Optional[str]) -> str:
    cleaned = normalize_text(text)
    cleaned = re.sub(r"\s*\|\s*.*$", "", cleaned)
    for suffix_pattern in _SITE_NAME_SUFFIXES:
        cleaned = re.sub(suffix_pattern, "", cleaned, flags=re.IGNORECASE)
    return normalize_text(cleaned)


def looks_english(text: str) -> bool:
    cleaned = normalize_text(text)
    if not cleaned:
        return False
    ascii_letters = sum(char.isascii() and char.isalpha() for char in cleaned)
    letters = sum(char.isalpha() for char in cleaned)
    return letters > 0 and (ascii_letters / letters) >= 0.8


def make_excel_hyperlink(url: Optional[str]) -> str:
    if not url:
        return ""
    safe_url = url.replace('"', '""')
    return f'=HYPERLINK("{safe_url}","Open")'


def contains_any(text: str, keywords: List[str]) -> bool:
    lowered = text.lower()
    return any(keyword.lower() in lowered for keyword in keywords)


def keyword_in_text(text: str, keyword: str) -> bool:
    lowered = text.lower()
    token = keyword.lower().strip()
    if not token:
        return False

    pattern = re.escape(token).replace(r"\ ", r"\s+")
    if token[0].isalnum():
        pattern = r"(?<!\w)" + pattern
    if token[-1].isalnum():
        pattern = pattern + r"(?!\w)"
    return re.search(pattern, lowered) is not None


def contains_any_keyword(text: str, keywords: List[str]) -> bool:
    return any(keyword_in_text(text, keyword) for keyword in keywords)


def find_keyword_matches(text: str, keywords: List[str], limit: Optional[int] = None) -> List[str]:
    matches: List[str] = []
    normalized = normalize_text(text)
    for keyword in keywords:
        if keyword_in_text(normalized, keyword):
            matches.append(keyword)
            if limit is not None and len(matches) >= limit:
                break
    return matches


def has_reporting_period_signal(text: str) -> bool:
    normalized = normalize_text(text)
    return contains_any_keyword(normalized, INDICATOR_REPORTING_PERIOD_KEYWORDS)


def has_numeric_indicator_evidence(text: str) -> bool:
    normalized = normalize_text(text).lower()
    if not normalized:
        return False
    if any(re.search(pattern, normalized, flags=re.IGNORECASE) for pattern in NUMERIC_EVIDENCE_PATTERNS):
        return True
    return bool(re.search(r"\b\d{4}\b", normalized)) and has_reporting_period_signal(normalized)


def has_indicator_url_hint(url: str) -> bool:
    return contains_any(decoded_url_text(url).lower(), INDICATOR_URL_HINTS)


def has_non_indicator_news_signal(text: str) -> bool:
    return contains_any_keyword(normalize_text(text), NON_INDICATOR_NEWS_KEYWORDS)


def lead_indicator_text(title: str, context_text: str, body_text: str, sentence_limit: int = 3) -> str:
    lead_sentences = split_sentences(body_text)[:sentence_limit]
    return normalize_text(" ".join([title, context_text, *lead_sentences]))


def direct_indicator_quality_reason(
    title: str,
    context_text: str,
    body_text: str,
    url: str,
) -> str:
    if not STRICT_DIRECT_INDICATOR_FILTER:
        return "kept"

    full_text = normalize_text(" ".join([title, context_text, body_text, decoded_url_text(url)]))
    lead_text = lead_indicator_text(title, context_text, body_text)
    direct_full_hits = find_keyword_matches(full_text, DIRECT_INDICATOR_KEYWORDS, limit=8)
    direct_lead_hits = find_keyword_matches(lead_text, DIRECT_INDICATOR_KEYWORDS, limit=6)
    indicator_url = has_indicator_url_hint(url)
    numeric_full = has_numeric_indicator_evidence(full_text)
    numeric_lead = has_numeric_indicator_evidence(lead_text)
    reporting_period = has_reporting_period_signal(full_text)
    title_noise = has_non_indicator_news_signal(f"{title} {context_text}")

    if not direct_full_hits and not indicator_url:
        return "no_direct_indicator_signal"
    if title_noise and not direct_lead_hits:
        return "non_indicator_event"
    if not direct_lead_hits and not (indicator_url and numeric_full):
        return "indicator_not_primary_topic"
    if not (numeric_lead or (numeric_full and reporting_period) or (indicator_url and numeric_full)):
        return "missing_numeric_indicator_evidence"
    return "kept"


def to_absolute_url(base_url: str, href: str) -> Optional[str]:
    if not href:
        return None
    href = href.strip()
    if href.startswith(("javascript:", "mailto:", "#")):
        return None
    return urljoin(base_url, href)


def is_document_url(url: str) -> bool:
    lowered = url.lower()
    return lowered.endswith((".pdf", ".doc", ".docx", ".xls", ".xlsx"))


def comparable_url(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path.rstrip("/") or "/"
    query = parsed.query
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{path}?{query}"


def is_same_resource(url_a: str, url_b: str) -> bool:
    return comparable_url(url_a) == comparable_url(url_b)


def decoded_url_text(url: str) -> str:
    return normalize_text(unquote(url or ""))


def is_allowed_domain(url: str, allowed_domains: List[str]) -> bool:
    netloc = urlparse(url).netloc.lower()
    return any(netloc == domain or netloc.endswith("." + domain) for domain in allowed_domains)


def looks_like_press_link(text: str, url: str) -> bool:
    blob = f"{text} {url}".lower()
    return any(hint in blob for hint in PRESS_HINTS)


def looks_like_article_url(url: str, source: Dict) -> bool:
    lowered = url.lower()

    if contains_any(lowered, source.get("exclude_url_keywords", [])):
        return False
    if contains_any(lowered, GENERIC_URL_BLACKLIST):
        return False

    regexes = source.get("article_url_regexes", [])
    if regexes:
        if any(re.search(pattern, url, flags=re.IGNORECASE) for pattern in regexes):
            return True

    include_keywords = source.get("include_url_keywords", [])
    if include_keywords:
        if contains_any(lowered, include_keywords):
            return True

    generic_article_hints = [
        "news/view/",
        "/news/",
        "/press/",
        "/media%20releases/",
        "/media-releases/",
        "/press-release/",
        "press-releases",
        "news-20",
        "news_chitiet",
        "ddocname=",
        "publicinfoservlet.do?",
        "blobfolder",
        "announcement",
        "release",
    ]
    return contains_any(lowered, generic_article_hints) or bool(re.search(r"\d{4}", lowered))


def is_generic_title(title: str, source: Dict) -> bool:
    lowered = title.lower().strip()
    if lowered in GENERIC_TITLE_BLACKLIST:
        return True
    if contains_any(lowered, GENERIC_TITLE_CONTAINS):
        return True
    if contains_any_keyword(lowered, source.get("exclude_title_keywords", [])):
        return True
    return False


def has_target_market_signal(text: str) -> bool:
    normalized = normalize_text(text)
    return contains_any_keyword(normalized, TARGET_MARKET_KEYWORDS) or contains_any_keyword(
        normalized,
        DIRECT_INDICATOR_KEYWORDS,
    )


def has_off_target_signal(text: str) -> bool:
    return contains_any_keyword(normalize_text(text), OFF_TARGET_KEYWORDS)


def has_macro_priority_signal(text: str) -> bool:
    return contains_any_keyword(normalize_text(text), MACRO_PRIORITY_KEYWORDS)


def has_macro_exclude_signal(text: str) -> bool:
    return contains_any_keyword(normalize_text(text), MACRO_EXCLUDE_KEYWORDS)


def has_hard_exclude_signal(text: str) -> bool:
    return contains_any_keyword(normalize_text(text), HARD_EXCLUDE_KEYWORDS)


def is_macro_risk_relevant(title: str, context_text: str, url: str, domains: List[str]) -> bool:
    combined = normalize_text(f"{title} {context_text} {decoded_url_text(url)}")
    if not combined:
        return False

    has_priority = has_macro_priority_signal(combined)
    has_exclude = has_macro_exclude_signal(combined)
    macro_domains = {"macro", "monetary_policy", "external_sector", "fiscal"}
    has_macro_domain = any(domain in macro_domains for domain in domains)

    if has_hard_exclude_signal(combined):
        return False
    if has_exclude and not has_priority:
        return False
    if has_priority or has_macro_domain:
        return True
    return False


def is_navigation_like_page(title: str, url: str, context_text: str) -> bool:
    lowered_title = clean_title(title).lower()
    lowered_context = normalize_text(context_text).lower()
    lowered_url = url.lower()
    article_like_url = any(
        marker in lowered_url
        for marker in [
            "/press-release/",
            "/press-releases/",
            "/communication-and-publications/press-releases/",
            "/news/news-",
            "publicinfoservlet.do?",
            "/media%20releases/",
            "/w/",
            "/news/",
        ]
    )

    if contains_any(lowered_url, NAVIGATION_URL_HINTS):
        return True

    combined = f"{lowered_title} {lowered_context}".strip()
    if contains_any(combined, NAVIGATION_TEXT_KEYWORDS) and not article_like_url:
        return True

    if (
        ("news & media" in lowered_title or "media and research" in lowered_title)
        and not article_like_url
        and not has_target_market_signal(combined)
    ):
        return True

    return False


def detect_domains(text: str) -> List[str]:
    lowered = text.lower()
    matched = []
    for domain_name, keywords in DOMAIN_KEYWORDS.items():
        if any(keyword_in_text(lowered, keyword) for keyword in keywords):
            matched.append(domain_name)

    if matched:
        return matched

    if find_keyword_matches(lowered, DIRECT_INDICATOR_KEYWORDS, limit=1):
        return ["finance_general"]

    if any(keyword_in_text(lowered, keyword) for keyword in GENERAL_FINANCE_KEYWORDS):
        return ["finance_general"]

    return []


def shorten_headline(title: str) -> str:
    clean = clean_title(title)
    if len(clean) <= 96:
        return clean
    return clean[:93].rsplit(" ", 1)[0].rstrip() + "..."


def compact_headline(text: str, limit: int = 110) -> str:
    clean = clean_title(text)
    if not clean:
        return ""
    if len(clean) <= limit:
        return clean

    for separator in [". ", ": ", " - ", "; "]:
        head = clean.split(separator, 1)[0].strip()
        if 20 <= len(head) <= limit:
            return head

    trimmed = clean[:limit].rsplit(" ", 1)[0].strip()
    return trimmed or clean[:limit].strip()


def split_sentences(text: str) -> List[str]:
    text = normalize_text(text)
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+", text)
    return [normalize_text(part) for part in parts if normalize_text(part)]


def build_relevant_summary(text: str, domains: List[str]) -> str:
    sentences = split_sentences(text)
    if not sentences:
        return ""

    direct_indicator_sentences = [
        sentence
        for sentence in sentences
        if find_keyword_matches(sentence, DIRECT_INDICATOR_KEYWORDS, limit=1)
        and has_numeric_indicator_evidence(sentence)
    ]
    if direct_indicator_sentences:
        summary = " ".join(direct_indicator_sentences[:SUMMARY_SENTENCE_LIMIT])
        if len(summary) <= SUMMARY_CHAR_LIMIT:
            return summary
        return summary[: SUMMARY_CHAR_LIMIT - 3].rsplit(" ", 1)[0].rstrip() + "..."

    keywords: List[str] = []
    for domain_name in domains:
        keywords.extend(DOMAIN_KEYWORDS.get(domain_name, []))
    if "finance_general" in domains or not keywords:
        keywords.extend(DIRECT_INDICATOR_KEYWORDS)
        keywords.extend(GENERAL_FINANCE_KEYWORDS)

    selected: List[str] = []
    for sentence in sentences:
        lowered = sentence.lower()
        if (
            len(sentence) < 30
            or "function(" in lowered
            or "gtm.start" in lowered
            or "contact us" in lowered
            or "career" in lowered
            or "arrange a visit" in lowered
            or "manage dashboard" in lowered
            or "view all" in lowered
            or "see all" in lowered
            or "0:00 / 0:00" in lowered
            or "read more" in lowered
        ):
            continue
        if has_non_indicator_news_signal(sentence) and not find_keyword_matches(sentence, DIRECT_INDICATOR_KEYWORDS, limit=1):
            continue
        if any(keyword_in_text(lowered, keyword) for keyword in keywords):
            selected.append(sentence)
        if len(selected) >= SUMMARY_SENTENCE_LIMIT:
            break

    if not selected:
        selected = [
            sentence
            for sentence in sentences
            if len(sentence) >= 30
            and "function(" not in sentence.lower()
            and "contact us" not in sentence.lower()
            and "career" not in sentence.lower()
        ][:1]

    summary = " ".join(selected)
    if len(summary) <= SUMMARY_CHAR_LIMIT:
        return summary
    return summary[: SUMMARY_CHAR_LIMIT - 3].rsplit(" ", 1)[0].rstrip() + "..."


def headline_from_summary(title: str, summary: str) -> str:
    clean_title_text = compact_headline(title)
    if clean_title_text and clean_title_text.lower() not in GENERIC_TITLE_BLACKLIST:
        return clean_title_text

    summary_sentences = split_sentences(summary)
    for sentence in summary_sentences:
        compact = compact_headline(sentence)
        lowered = compact.lower()
        if (
            compact
            and 20 <= len(compact) <= 110
            and "read more" not in lowered
            and "news & media" not in lowered
            and "press release press citations" not in lowered
        ):
            return compact

    if summary:
        return compact_headline(summary)
    return compact_headline(title)


def infer_headline_market_label(domains: List[str], text: str) -> str:
    lowered = normalize_text(text).lower()

    if any(keyword_in_text(lowered, keyword) for keyword in DOMAIN_KEYWORDS["macro"]):
        return "Macro"
    if any(keyword_in_text(lowered, keyword) for keyword in DOMAIN_KEYWORDS["monetary_policy"]):
        return "Rates"
    if any(keyword_in_text(lowered, keyword) for keyword in DOMAIN_KEYWORDS["external_sector"]):
        return "External"
    if any(keyword_in_text(lowered, keyword) for keyword in DOMAIN_KEYWORDS["fiscal"]):
        return "Fiscal"
    if any(keyword_in_text(lowered, keyword) for keyword in DOMAIN_KEYWORDS["bitcoin"]):
        return "Bitcoin"
    if any(keyword_in_text(lowered, keyword) for keyword in DOMAIN_KEYWORDS["gold"]):
        return "Gold"
    if any(keyword_in_text(lowered, keyword) for keyword in DOMAIN_KEYWORDS["stocks"]):
        return "Stocks"
    if any(keyword_in_text(lowered, keyword) for keyword in DOMAIN_KEYWORDS["fx"]):
        return "FX"

    if "macro" in domains:
        return "Macro"
    if "monetary_policy" in domains:
        return "Rates"
    if "external_sector" in domains:
        return "External"
    if "fiscal" in domains:
        return "Fiscal"
    if "bitcoin" in domains:
        return "Bitcoin"
    if "gold" in domains:
        return "Gold"
    if "stocks" in domains:
        return "Stocks"
    return "FX"


def infer_headline_detail(text: str, market_label: str) -> str:
    lowered = normalize_text(text).lower()

    if "held at" in lowered or "held steady" in lowered or "maintaining stability" in lowered:
        return "policy settings hold steady"
    if "kept under control" in lowered:
        return "price pressures stay contained"
    if "gdp" in lowered or "gross domestic product" in lowered or "economic growth" in lowered:
        return "growth outlook is updated"
    if "inflation" in lowered or "consumer price index" in lowered or "cpi" in lowered:
        return "inflation trend is updated"
    if "renewal" in lowered and "swap" in lowered:
        return "swap support is extended"
    if "balance of payments" in lowered or "current account" in lowered:
        return "external balance is updated"
    if "foreign exchange reserves" in lowered or "reserve levels" in lowered:
        return "reserve levels rise"
    if "foreign exchange" in lowered or "exchange rate" in lowered:
        return "exchange-rate conditions shift"
    if "money market" in lowered or "inter-bank market" in lowered or "interbank market" in lowered:
        return "money-market conditions shift"
    if "interest rate" in lowered or "policy rate" in lowered or "bi-rate" in lowered:
        return "interest-rate conditions hold steady"
    if "capital securities" in lowered or "subordinated notes" in lowered:
        return "capital-market funding expands"
    if "issuance" in lowered or "issued" in lowered or "issue" in lowered or "sukuk" in lowered:
        return "new issuance activity increases"
    if "distribution payment" in lowered:
        return "distribution payments move ahead"
    if "bond" in lowered or "bonds" in lowered or "notes" in lowered or "securities" in lowered:
        return "bond-market activity picks up"
    if "digital asset" in lowered or "crypto" in lowered or "bitcoin" in lowered or "blockchain" in lowered:
        return "digital-asset policy shifts"
    if "gold" in lowered or "bullion" in lowered:
        return "gold-market conditions soften"
    if "payment system" in lowered or "payments" in lowered or "remittance" in lowered:
        return "payment flows strengthen"
    if "liquidity" in lowered:
        return "liquidity conditions improve"

    fallback_by_market = {
        "Macro": "macro outlook is updated",
        "Rates": "rate outlook is updated",
        "External": "external conditions shift",
        "Fiscal": "fiscal conditions are updated",
        "Stocks": "market activity improves",
        "FX": "market conditions shift",
        "Bitcoin": "policy conditions shift",
        "Gold": "market conditions move",
    }
    return fallback_by_market.get(market_label, "market conditions are updated")


def build_market_move_headline(title: str, summary: str, domains: List[str]) -> str:
    combined = f"{title} {summary}".strip()
    market_label = infer_headline_market_label(domains, combined)
    detail = infer_headline_detail(combined, market_label)
    return f"{market_label}: {detail}."


def primary_domain(domains: List[str]) -> str:
    for preferred in [
        "macro",
        "monetary_policy",
        "external_sector",
        "fiscal",
        "stocks",
        "fx",
        "bitcoin",
        "gold",
        "finance_general",
        "general",
    ]:
        if preferred in domains:
            return preferred
    return domains[0] if domains else "general"


def analyze_sentiment(text: str) -> Dict[str, object]:
    classifier = load_finbert()
    if classifier is None:
        return {
            "sentiment_label": "unavailable",
            "sentiment_score": 0.0,
        }

    try:
        input_text = normalize_text(text)[:512]
        if not input_text:
            return {"sentiment_label": "neutral", "sentiment_score": 0.0}

        result = classifier(input_text)[0]
        label = str(result.get("label", "neutral")).lower()
        raw_score = float(result.get("score", 0.0))
        if label == "positive":
            score = raw_score
        elif label == "negative":
            score = -raw_score
        else:
            score = 0.0

        return {
            "sentiment_label": label,
            "sentiment_score": round(score, 4),
        }
    except Exception:
        return {
            "sentiment_label": "error",
            "sentiment_score": 0.0,
        }


def classify_domain_for_article(domains: List[str]) -> str:
    return primary_domain(domains)


def is_direct_seed(candidate: Dict) -> bool:
    return bool(candidate.get("direct_seed"))


def translate_title_to_english(source: Dict, title: str, domains: List[str]) -> str:
    cleaned = clean_title(title)
    lowered = cleaned.lower()

    if looks_english(cleaned):
        return cleaned

    if source.get("country_code") == "VN":
        if "thị trường ngoại tệ" in lowered or "ngoại tệ" in lowered:
            return "Foreign exchange and interbank market developments"
        if "lãi suất" in lowered:
            return "Interest rate developments"
        if "quản lý ngoại hối" in lowered:
            return "Draft circular on foreign exchange management"
        if "chứng khoán" in lowered:
            return "Securities market update"
        return f"{source['institution_name']} official financial market update"

    if source.get("country_code") == "IQ":
        if "الدولار" in lowered or "سعر الصرف" in lowered:
            return "Central Bank of Iraq foreign exchange update"
        if "الذهب" in lowered:
            return "Central Bank of Iraq gold-related update"
        return f"{source['institution_name']} official financial update"

    if source.get("language") == "es":
        if "tasa de interés" in lowered or "tasa de interes" in lowered or "tasa de politica monetaria" in lowered or "tasa de política monetaria" in lowered:
            return f"{source['institution_name']} interest rate policy decision"
        if "reservas internacionales" in lowered or "reservas" in lowered:
            return f"{source['institution_name']} international reserves update"
        if "tipo de cambio" in lowered or "mercado cambiario" in lowered:
            return f"{source['institution_name']} foreign exchange update"
        if "oro" in lowered:
            return f"{source['institution_name']} gold reserves update"
        if "inflacion" in lowered or "inflación" in lowered:
            return f"{source['institution_name']} inflation update"
        if "pagos" in lowered or "sistema de pagos" in lowered:
            return f"{source['institution_name']} payment system update"
        if "subasta" in lowered or "oma" in lowered:
            return f"{source['institution_name']} open market operations update"
        if "bonos" in lowered or "deuda" in lowered or "emisión" in lowered or "emision" in lowered:
            return f"{source['institution_name']} bond market update"
        if "moneda" in lowered:
            return f"{source['institution_name']} currency update"
        return f"{source['institution_name']} official financial update"

    domain_labels = {
        "stocks": "stock market",
        "fx": "foreign exchange",
        "bitcoin": "digital asset",
        "gold": "gold market",
        "finance_general": "financial",
        "general": "financial",
    }
    if domains:
        label = domain_labels.get(domains[0], "financial")
        return f"{source['institution_name']} official {label} update"
    return f"{source['institution_name']} official update"


def build_english_summary(source: Dict, title: str, summary: str, domains: List[str]) -> str:
    cleaned_summary = normalize_text(summary)
    if cleaned_summary and looks_english(cleaned_summary):
        return cleaned_summary
    return translate_title_to_english(source, title, domains)


def should_keep_article(
    source: Dict,
    title: str,
    url: str,
    context_text: str,
    body_text: str,
    published_at: Optional[str],
    domains: List[str],
    recent_days: Optional[int] = None,
) -> bool:
    combined = f"{title} {context_text}".strip()
    decoded_url = decoded_url_text(url)
    published_dt = parse_published_datetime(published_at, url)
    market_scope_text = f"{title} {context_text} {decoded_url}"
    target_market_signal = has_target_market_signal(market_scope_text)
    off_target_signal = has_off_target_signal(market_scope_text)

    if is_generic_title(title, source):
        return False
    if is_navigation_like_page(title, url, context_text):
        return False
    if contains_any(url.lower(), source.get("exclude_url_keywords", [])):
        return False
    if contains_any(url.lower(), GENERIC_URL_BLACKLIST):
        return False

    include_title_keywords = source.get("include_title_keywords", [])
    if include_title_keywords and not contains_any_keyword(combined, include_title_keywords):
        if not contains_any_keyword(decoded_url, include_title_keywords) and not domains:
            return False

    if not domains:
        return False

    article_like_url = looks_like_article_url(url, source)
    news_like_title = contains_any_keyword(combined, NEWS_ACTION_KEYWORDS)
    news_container_url = contains_any(
        url.lower(),
        [
            "/news/",
            "/press/",
            "/press-release",
            "/press-releases",
            "/media%20releases/",
            "publicinfoservlet.do?",
            "/communication-and-publications/",
            "blobfolder",
            "/w/",
        ],
    )

    if not is_recent_enough(published_dt, recent_days):
        return False

    if off_target_signal and not target_market_signal:
        return False

    if domains == ["finance_general"] and not target_market_signal:
        return False

    if direct_indicator_quality_reason(title, context_text, body_text, url) != "kept":
        return False

    if domains == ["finance_general"]:
        if not (article_like_url or news_like_title or (published_dt and news_container_url)):
            if not has_indicator_url_hint(url):
                return False
    elif not published_dt and not article_like_url:
        if not has_indicator_url_hint(url):
            return False

    return True


def rejection_reason(
    source: Dict,
    title: str,
    url: str,
    context_text: str,
    body_text: str,
    published_at: Optional[str],
    domains: List[str],
    recent_days: Optional[int] = None,
) -> str:
    combined = f"{title} {context_text}".strip()
    decoded_url = decoded_url_text(url)
    published_dt = parse_published_datetime(published_at, url)
    market_scope_text = f"{title} {context_text} {decoded_url}"
    target_market_signal = has_target_market_signal(market_scope_text)
    off_target_signal = has_off_target_signal(market_scope_text)

    if is_generic_title(title, source):
        return "generic_title"
    if is_navigation_like_page(title, url, context_text):
        return "navigation_or_list_page"
    if contains_any(url.lower(), source.get("exclude_url_keywords", [])):
        return "excluded_url"
    if contains_any(url.lower(), GENERIC_URL_BLACKLIST):
        return "generic_url"

    include_title_keywords = source.get("include_title_keywords", [])
    if include_title_keywords and not contains_any_keyword(combined, include_title_keywords):
        if not contains_any_keyword(decoded_url, include_title_keywords) and not domains:
            return "missing_include_title_keyword"

    if not domains:
        return "no_domain_match"

    if has_hard_exclude_signal(f"{title} {context_text} {decoded_url}"):
        return "hard_excluded_noise"

    if not is_macro_risk_relevant(title, context_text, url, domains):
        return "not_macro_risk_relevant"

    article_like_url = looks_like_article_url(url, source)
    news_like_title = contains_any_keyword(combined, NEWS_ACTION_KEYWORDS)
    news_container_url = contains_any(
        url.lower(),
        [
            "/news/",
            "/press/",
            "/press-release",
            "/press-releases",
            "/media%20releases/",
            "publicinfoservlet.do?",
            "/communication-and-publications/",
            "blobfolder",
            "/w/",
        ],
    )

    if not is_recent_enough(published_dt, recent_days):
        return "not_recent_or_missing_date"

    if off_target_signal and not target_market_signal:
        return "off_target_market_scope"

    if domains == ["finance_general"] and not target_market_signal:
        return "finance_general_not_market_specific"

    direct_indicator_reason = direct_indicator_quality_reason(title, context_text, body_text, url)
    if direct_indicator_reason != "kept":
        return direct_indicator_reason

    if domains == ["finance_general"] and not (
        article_like_url or news_like_title or (published_dt and news_container_url)
    ):
        if not has_indicator_url_hint(url):
            return "finance_general_not_news_like"

    if not published_dt and not article_like_url:
        if not has_indicator_url_hint(url):
            return "missing_date_and_non_article_url"

    return "kept"


def add_debug_entry(
    debug_bucket: Dict[str, Dict],
    source: Dict,
    stage: str,
    reason: str,
    title: str = "",
    url: str = "",
    published_at: Optional[str] = None,
    domains: Optional[List[str]] = None,
    error: str = "",
) -> None:
    source_key = f"{source['country_code']} - {source['institution_name']}"
    entry = debug_bucket.setdefault(
        source_key,
        {
            "country_code": source["country_code"],
            "country_name": source["country_name"],
            "institution_name": source["institution_name"],
            "stage_counts": {},
            "metrics": {
                "list_pages_total": 0,
                "list_pages_failed": 0,
                "list_pages_with_no_candidates": 0,
                "direct_seed_total": 0,
                "raw_candidates_total": 0,
                "deduped_candidates_total": 0,
                "article_attempted_total": 0,
                "article_fetch_failed_total": 0,
                "kept_total": 0,
            },
            "samples": [],
        },
    )
    counter_key = f"{stage}:{reason}"
    entry["stage_counts"][counter_key] = entry["stage_counts"].get(counter_key, 0) + 1

    if len(entry["samples"]) < 12:
        entry["samples"].append(
            {
                "stage": stage,
                "reason": reason,
                "title": clean_title(title),
                "url": url,
                "published_at": published_at,
                "domains": domains or [],
                "error": error,
            }
        )


def increment_debug_metric(
    debug_bucket: Dict[str, Dict],
    source: Dict,
    metric_name: str,
    amount: int = 1,
) -> None:
    source_key = f"{source['country_code']} - {source['institution_name']}"
    entry = debug_bucket.setdefault(
        source_key,
        {
            "country_code": source["country_code"],
            "country_name": source["country_name"],
            "institution_name": source["institution_name"],
            "stage_counts": {},
            "metrics": {},
            "samples": [],
        },
    )
    metrics = entry.setdefault("metrics", {})
    metrics[metric_name] = int(metrics.get(metric_name, 0)) + amount


def print_source_debug_summary(source: Dict, kept_count: int) -> None:
    debug_info = source.get("_debug_info")
    if not isinstance(debug_info, dict):
        print(f"     kept={kept_count}")
        return

    metrics = debug_info.get("metrics", {})
    stage_counts = debug_info.get("stage_counts", {})
    filter_reason_counts = {
        key.split(":", 1)[1]: value
        for key, value in stage_counts.items()
        if key.startswith("article_filter:")
    }

    print(
        "     "
        f"list_pages={metrics.get('list_pages_total', 0)} "
        f"list_failed={metrics.get('list_pages_failed', 0)} "
        f"direct_seeds={metrics.get('direct_seed_total', 0)} "
        f"raw_candidates={metrics.get('raw_candidates_total', 0)} "
        f"deduped_candidates={metrics.get('deduped_candidates_total', 0)} "
        f"article_attempted={metrics.get('article_attempted_total', 0)} "
        f"article_fetch_failed={metrics.get('article_fetch_failed_total', 0)} "
        f"kept={metrics.get('kept_total', kept_count)}"
    )

    if filter_reason_counts:
        reason_summary = ", ".join(
            f"{reason}={count}"
            for reason, count in sorted(
                filter_reason_counts.items(),
                key=lambda item: (-int(item[1]), item[0]),
            )
        )
        print(f"     filtered: {reason_summary}")


SPANISH_MONTH_MAP = {
    "enero": "January", "febrero": "February", "marzo": "March",
    "abril": "April", "mayo": "May", "junio": "June",
    "julio": "July", "agosto": "August", "septiembre": "September",
    "octubre": "October", "noviembre": "November", "diciembre": "December",
}


def extract_date(text: str) -> Optional[str]:
    if not text:
        return None

    spanish_pattern = r"\b(\d{1,2})\s+de\s+([a-záéíóú]+)\s+de\s+(\d{4})\b"
    match = re.search(spanish_pattern, text, flags=re.IGNORECASE)
    if match:
        day, month_es, year = match.group(1), match.group(2).lower(), match.group(3)
        month_en = SPANISH_MONTH_MAP.get(month_es)
        if month_en:
            return f"{day} {month_en} {year}"

    spanish_comma_pattern = r"\b(\d{1,2})\s+de\s+([a-záéíóú]+),\s+(\d{4})\b"
    match = re.search(spanish_comma_pattern, text, flags=re.IGNORECASE)
    if match:
        day, month_es, year = match.group(1), match.group(2).lower(), match.group(3)
        month_en = SPANISH_MONTH_MAP.get(month_es)
        if month_en:
            return f"{day} {month_en} {year}"

    patterns = [
        r"\b\d{4}-\d{2}-\d{2}\b",
        r"\b\d{2}/\d{2}/\d{4}\b",
        r"\b\d{1,2}\.\d{1,2}\.\d{2,4}\b",
        r"\b\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\b",
        r"\b\d{1,2}\s+[A-Za-z]{3,9},\s+\d{4}\b",
        r"\b[A-Za-z]{3,9}\s+\d{1,2},\s+\d{4}\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0)
    return None


def extract_date_from_url(url: str) -> Optional[str]:
    if not url:
        return None

    patterns = [
        r"\b(20\d{2}-\d{2}-\d{2})\b",
        r"\b(20\d{6})\b",
        r"\b(\d{1,2}-[A-Za-z]{3}-20\d{2})\b",
        r"\b(\d{1,2}-\d{1,2}-\d{2,4})\b",
        r"\b(\d{1,2}\.\d{1,2}\.\d{2,4})\b",
        r"\b(\d{1,2}_\d{1,2}_\d{2,4})\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None


def parse_published_datetime(value: Optional[str], url: Optional[str] = None) -> Optional[datetime]:
    raw = normalize_text(value)
    if not raw and url:
        raw = normalize_text(extract_date_from_url(url))
    if not raw:
        return None

    iso_candidate = raw.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass

    if dateutil_parser is not None:
        try:
            dt = dateutil_parser.parse(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            pass

    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass

    formats = [
        "%Y-%m-%d",
        "%Y%m%d",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%d.%m.%Y",
        "%d.%m.%y",
        "%d-%b-%Y",
        "%d %B %Y",
        "%d %b %Y",
        "%d %B, %Y",
        "%d %b, %Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%d-%m-%Y",
        "%d-%m-%y",
        "%d_%m_%Y",
        "%d_%m_%y",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    dd_mm_yy = re.search(r"\b(\d{1,2})-(\d{1,2})-(\d{2})\b", raw)
    if dd_mm_yy:
        day, month, year = dd_mm_yy.groups()
        try:
            return datetime(2000 + int(year), int(month), int(day), tzinfo=timezone.utc)
        except ValueError:
            pass

    return None


def is_recent_enough(published_dt: Optional[datetime], recent_days: Optional[int] = None) -> bool:
    if not published_dt:
        return False
    window_days = recent_days if recent_days is not None else FALLBACK_RECENT_DAYS
    now_utc = datetime.now(timezone.utc)
    cutoff_date = (now_utc - timedelta(days=window_days)).date()
    latest_allowed_date = (now_utc + timedelta(days=FUTURE_DATE_TOLERANCE_DAYS)).date()
    return cutoff_date <= published_dt.date() <= latest_allowed_date


def datetime_from_struct_time(value) -> Optional[datetime]:
    if value is None:
        return None
    try:
        return datetime(
            value.tm_year,
            value.tm_mon,
            value.tm_mday,
            value.tm_hour,
            value.tm_min,
            value.tm_sec,
            tzinfo=timezone.utc,
        )
    except Exception:
        return None


def safe_get(session: requests.Session, url: str) -> Optional[requests.Response]:
    request_url = url
    if request_url.startswith("http://"):
        request_url = "https://" + request_url[len("http://"):]

    attempts = [
        {"verify": True, "headers": HEADERS},
        {"verify": False, "headers": HEADERS},
    ]

    last_error = ""
    for attempt in attempts:
        try:
            response = session.get(
                request_url,
                headers=attempt["headers"],
                timeout=REQUEST_TIMEOUT,
                verify=attempt["verify"],
                allow_redirects=True,
            )
            apparent_encoding = getattr(response, "apparent_encoding", None)
            if apparent_encoding:
                response.encoding = apparent_encoding
            response.raise_for_status()
            REQUEST_ERRORS.pop(request_url, None)
            return response
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"

    REQUEST_ERRORS[request_url] = last_error
    return None


def fetch_article_metadata(
    session: requests.Session,
    article_url: str,
    source: Optional[Dict] = None,
) -> Dict[str, Optional[str]]:
    source = source or {}
    source_selectors = source.get("selectors", {})
    response = safe_get(session, article_url)
    if not response:
        return {"title": None, "published_at": None, "body_text": None}

    if BeautifulSoup is not None:
        soup = BeautifulSoup(response.text, "html.parser")
        for tag_name in ["script", "style", "noscript", "svg", "header", "footer", "nav", "form"]:
            for node in soup.find_all(tag_name):
                node.decompose()

        title = None
        for selector in source_selectors.get("title_selectors", []):
            selected = soup.select_one(selector)
            if selected:
                title = clean_title(selected.get_text(" ", strip=True))
                if title:
                    break

        if not title:
            og_title = soup.find("meta", attrs={"property": "og:title"})
            if og_title and og_title.get("content"):
                title = clean_title(og_title.get("content"))

        if not title and soup.title and soup.title.text:
            title = clean_title(soup.title.text)

        published_at = None
        for selector in source_selectors.get("date_selectors", []):
            selected = soup.select_one(selector)
            if selected:
                published_at = (
                    selected.get("datetime")
                    or selected.get("content")
                    or extract_date(selected.get_text(" ", strip=True))
                )
                if published_at:
                    break

        if not published_at:
            meta_selectors = [
                {"property": "article:published_time"},
                {"name": "article:published_time"},
                {"name": "publishdate"},
                {"name": "pubdate"},
                {"name": "date"},
                {"itemprop": "datePublished"},
            ]
            for attrs in meta_selectors:
                tag = soup.find("meta", attrs=attrs)
                if tag and tag.get("content"):
                    published_at = normalize_text(tag.get("content"))
                    break

        if not published_at:
            time_tag = soup.find("time")
            if time_tag:
                published_at = (
                    time_tag.get("datetime")
                    or extract_date(time_tag.get_text(" ", strip=True))
                )

        body_roots = []
        for selector in source_selectors.get("content_selectors", []):
            body_roots = soup.select(selector)
            if body_roots:
                break

        if not body_roots:
            for selector in [
                "article",
                "main",
                ".article-content",
                ".article-body",
                ".news-content",
                ".content-detail",
                ".page-content",
                ".field--name-body",
            ]:
                body_roots = soup.select(selector)
                if body_roots:
                    break

        if not body_roots:
            body_roots = [soup]

        body_parts: List[str] = []
        for root in body_roots:
            for tag in root.find_all(["p", "li", "div"]):
                classes = " ".join(tag.get("class", [])) if hasattr(tag, "get") else ""
                if any(
                    blocked in classes.lower()
                    for blocked in ["menu", "breadcrumb", "footer", "header", "sidebar", "share"]
                ):
                    continue
                text = normalize_text(tag.get_text(" ", strip=True))
                if (
                    len(text) >= 40
                    and "contact us" not in text.lower()
                    and "arrange a visit" not in text.lower()
                    and "career" not in text.lower()
                ):
                    body_parts.append(text)
                if len(body_parts) >= 12:
                    break
            if len(body_parts) >= 12:
                break

        deduped_body_parts: List[str] = []
        seen_parts: Set[str] = set()
        for text in body_parts:
            if text in seen_parts:
                continue
            seen_parts.add(text)
            deduped_body_parts.append(text)
        body_text = " ".join(deduped_body_parts)
    else:
        cleaned_html = re.sub(r"<script.*?</script>", " ", response.text, flags=re.IGNORECASE | re.DOTALL)
        cleaned_html = re.sub(r"<style.*?</style>", " ", cleaned_html, flags=re.IGNORECASE | re.DOTALL)
        title = (
            _extract_meta_content(cleaned_html, "property", "og:title")
            or _extract_title_fallback(cleaned_html)
        )
        title = clean_title(title)
        published_at = None
        for attr_name, attr_value in [
            ("property", "article:published_time"),
            ("name", "article:published_time"),
            ("name", "publishdate"),
            ("name", "pubdate"),
            ("name", "date"),
            ("itemprop", "datePublished"),
        ]:
            published_at = _extract_meta_content(cleaned_html, attr_name, attr_value)
            if published_at:
                break
        if not published_at:
            published_at = extract_date(cleaned_html[:6000])
        body_text = normalize_text(re.sub(r"<[^>]+>", " ", cleaned_html))

    return {
        "title": title,
        "published_at": published_at,
        "body_text": body_text,
    }


def build_article_record(
    source: Dict,
    source_url: str,
    news_url: str,
    raw_title: str,
    relevant_summary: str,
    english_title: str,
    english_summary: str,
    published_at: Optional[str],
    domains: List[str],
    recent_days: int,
) -> Dict:
    published_dt = parse_published_datetime(published_at, news_url)
    return {
        "country_code": source["country_code"],
        "country_name": source["country_name"],
        "institution_name": source["institution_name"],
        "institution_type": source["institution_type"],
        "source_type": resolve_source_mode(source),
        "window_used": recent_days,
        "source_url": source_url,
        "news_url": news_url,
        "news_link": make_excel_hyperlink(news_url),
        "raw_title": clean_title(raw_title),
        "short_headline": build_market_move_headline(english_title, english_summary, domains),
        "relevant_summary": relevant_summary,
        "english_title": english_title,
        "english_summary": english_summary,
        "published_at": (
            published_dt.date().isoformat()
            if published_dt is not None
            else published_at
        ),
        "domains": domains,
        "language": source.get("language", "en"),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def resolve_source_mode(source: Dict) -> str:
    if source.get("rss_url"):
        return "rss"
    return source.get("source_type", "html")


def fetch_from_rss(source: Dict, recent_days: int) -> List[Dict]:
    rss_url = source.get("rss_url")
    if not rss_url or feedparser is None:
        return []

    parsed = feedparser.parse(rss_url)
    results = []

    for entry in parsed.entries[:PER_RSS_SOURCE_ARTICLE_LIMIT]:
        title = normalize_text(entry.get("title"))
        news_url = entry.get("link")
        if not title or not news_url:
            continue

        published_at = entry.get("published") or entry.get("updated")
        published_dt = datetime_from_struct_time(
            entry.get("published_parsed") or entry.get("updated_parsed")
        ) or parse_published_datetime(published_at, news_url)
        if published_dt is None:
            # Match a.py behavior more closely: keep RSS items even when feed dates are missing.
            published_dt = datetime.now(timezone.utc)
            if not published_at:
                published_at = published_dt.date().isoformat()
        if not is_recent_enough(published_dt, recent_days):
            continue

        combined_text = normalize_text(f"{title} {entry.get('summary', '')}")
        domains = detect_domains(combined_text) or detect_domains(title) or ["general"]

        english_title = translate_title_to_english(source, title, domains)
        english_summary = build_english_summary(source, title, entry.get("summary", ""), domains)
        results.append(
            build_article_record(
                source=source,
                source_url=rss_url,
                news_url=news_url,
                raw_title=title,
                relevant_summary=normalize_text(entry.get("summary")) or title,
                english_title=english_title,
                english_summary=english_summary,
                published_at=published_at,
                domains=domains,
                recent_days=recent_days,
            )
        )

    return results


def candidate_priority_score(source: Dict, candidate: Dict, recent_days: Optional[int] = None) -> int:
    combined = " ".join(
        [
            candidate.get("news_url", ""),
            candidate.get("title_hint", ""),
            candidate.get("context_text", ""),
        ]
    ).lower()

    score = 0
    if candidate.get("direct_seed"):
        score += 50
    if looks_like_article_url(candidate.get("news_url", ""), source):
        score += 8
    candidate_url_regexes = source.get("candidate_url_regexes", [])
    if candidate_url_regexes and any(
        re.search(pattern, candidate.get("news_url", ""), flags=re.IGNORECASE)
        for pattern in candidate_url_regexes
    ):
        score += 5
    if CURRENT_YEAR in combined:
        score += 6
    if PREVIOUS_YEAR in combined:
        score += 2
    if contains_any_keyword(combined, NEWS_ACTION_KEYWORDS):
        score += 4
    candidate_title_keywords = source.get("candidate_title_keywords", [])
    if candidate_title_keywords and contains_any_keyword(combined, candidate_title_keywords):
        score += 4
    include_title_keywords = source.get("include_title_keywords", [])
    if include_title_keywords and contains_any_keyword(combined, include_title_keywords):
        score += 3
    if detect_domains(combined):
        score += 2
    if candidate.get("published_hint") and is_recent_enough(
        parse_published_datetime(candidate.get("published_hint"), candidate.get("news_url")),
        recent_days,
    ):
        score += 3
    if is_generic_title(candidate.get("title_hint", ""), source):
        score -= 6
    if is_same_resource(candidate.get("news_url", ""), candidate.get("source_url", "")) and not is_direct_seed(candidate):
        score -= 10
    return score


def extract_candidate_links(
    html: str,
    page_url: str,
    allowed_domains: List[str],
    source: Dict,
    recent_days: Optional[int] = None,
) -> List[Dict]:
    candidates: List[Dict] = []
    seen_urls: Set[str] = set()

    if BeautifulSoup is not None:
        soup = BeautifulSoup(html, "html.parser")
        link_items = []
        selectors = source.get("selectors", {})
        link_selectors = selectors.get("link_selectors", [])
        list_item_selectors = selectors.get("list_item_selectors", [])
        if link_selectors:
            selected_links = []
            for selector in link_selectors:
                selected_links = soup.select(selector)
                if selected_links:
                    break
            if selected_links:
                for anchor in selected_links:
                    link_items.append(
                        {
                            "href": anchor.get("href", ""),
                            "text": normalize_text(anchor.get_text(" ", strip=True)),
                            "context_text": normalize_text(anchor.parent.get_text(" ", strip=True)),
                        }
                    )
        if not link_items and list_item_selectors:
            selected_items = []
            for selector in list_item_selectors:
                selected_items = soup.select(selector)
                if selected_items:
                    break
            for item in selected_items:
                anchor = item.find("a", href=True)
                if not anchor:
                    continue
                link_items.append(
                    {
                        "href": anchor.get("href", ""),
                        "text": normalize_text(anchor.get_text(" ", strip=True)),
                        "context_text": normalize_text(item.get_text(" ", strip=True)),
                    }
                )
        if not link_items:
            for anchor in soup.find_all("a", href=True):
                link_items.append(
                    {
                        "href": anchor.get("href", ""),
                        "text": normalize_text(anchor.get_text(" ", strip=True)),
                        "context_text": normalize_text(anchor.parent.get_text(" ", strip=True)),
                    }
                )
    else:
        parser = _SimpleAnchorParser()
        parser.feed(html)
        link_items = [
            {"href": item["href"], "text": item["text"], "context_text": item["text"]}
            for item in parser.links
        ]

    for item in link_items:
        anchor_text = normalize_text(item["text"])
        context_text = normalize_text(item.get("context_text"))
        title_hint = anchor_text
        if len(title_hint) < 12 or title_hint.lower() in {"click here", "read more", "more"}:
            if len(context_text) >= 18:
                title_hint = context_text
            else:
                continue

        absolute = to_absolute_url(page_url, item["href"])
        if not absolute:
            continue
        if source.get("force_https", True) and absolute.startswith("http://"):
            absolute = "https://" + absolute[len("http://"):]
        if is_same_resource(page_url, absolute):
            continue
        if is_document_url(absolute) and not source.get("allow_documents", False):
            continue
        if not is_allowed_domain(absolute, allowed_domains):
            continue
        if absolute in seen_urls:
            continue
        if contains_any(absolute.lower(), source.get("exclude_url_keywords", [])):
            continue

        if (
            not looks_like_press_link(title_hint, absolute)
            and not looks_like_press_link(context_text, absolute)
            and not looks_like_article_url(absolute, source)
        ):
            continue

        seen_urls.add(absolute)
        candidates.append(
            {
                "title_hint": title_hint[:400],
                "context_text": context_text[:400],
                "news_url": absolute,
                "source_url": page_url,
                "published_hint": extract_date(context_text),
                "domains": detect_domains(f"{title_hint} {context_text} {decoded_url_text(absolute)}"),
            }
        )
    candidates.sort(
        key=lambda candidate: candidate_priority_score(source, candidate, recent_days),
        reverse=True,
    )
    return candidates[: source.get("per_page_candidate_limit", PER_PAGE_CANDIDATE_LIMIT)]


def fetch_from_html(session: requests.Session, source: Dict, recent_days: int) -> List[Dict]:
    # For new non-RSS countries, extend selectors/list_urls/direct_items in government_sources.py.
    all_candidates: List[Dict] = []
    debug_info: Dict[str, Dict] = {}
    source_key = f"{source['country_code']} - {source['institution_name']}"

    for direct_item in source.get("direct_items", []):
        increment_debug_metric(debug_info, source, "direct_seed_total")
        all_candidates.append(
            {
                "title_hint": direct_item.get("title", direct_item.get("url", "")),
                "context_text": direct_item.get("summary", ""),
                "news_url": direct_item["url"],
                "source_url": direct_item["url"],
                "published_hint": direct_item.get("published_at"),
                "direct_seed": True,
                "domains": direct_item.get(
                    "domains",
                    detect_domains(
                        f"{direct_item.get('title', '')} {direct_item.get('summary', '')}"
                    ),
                ),
            }
        )

    for page_url in source.get("list_urls", []):
        increment_debug_metric(debug_info, source, "list_pages_total")
        response = safe_get(session, page_url)
        if not response:
            increment_debug_metric(debug_info, source, "list_pages_failed")
            add_debug_entry(
                debug_info,
                source,
                stage="list_page",
                reason="request_failed",
                url=page_url,
                error=REQUEST_ERRORS.get(page_url, ""),
            )
            continue

        candidates = extract_candidate_links(
            html=response.text,
            page_url=page_url,
            allowed_domains=source["allowed_domains"],
            source=source,
            recent_days=recent_days,
        )
        if not candidates:
            increment_debug_metric(debug_info, source, "list_pages_with_no_candidates")
            add_debug_entry(
                debug_info,
                source,
                stage="list_page",
                reason="no_candidates_found",
                url=page_url,
            )
        increment_debug_metric(debug_info, source, "raw_candidates_total", len(candidates))
        all_candidates.extend(candidates)

    deduped_candidates: List[Dict] = []
    local_seen: Set[str] = set()
    for candidate in all_candidates:
        news_url = candidate["news_url"]
        if news_url in local_seen:
            continue
        local_seen.add(news_url)
        deduped_candidates.append(candidate)
    deduped_candidates.sort(
        key=lambda candidate: candidate_priority_score(source, candidate, recent_days),
        reverse=True,
    )
    increment_debug_metric(debug_info, source, "deduped_candidates_total", len(deduped_candidates))

    limited_candidates = deduped_candidates[:PER_SOURCE_ARTICLE_LIMIT]
    for c in deduped_candidates[PER_SOURCE_ARTICLE_LIMIT:]:
        if is_direct_seed(c) and c["news_url"] not in {x["news_url"] for x in limited_candidates}:
            limited_candidates.append(c)

    results = []
    for candidate in limited_candidates:
        increment_debug_metric(debug_info, source, "article_attempted_total")
        metadata = fetch_article_metadata(session, candidate["news_url"], source)
        if (
            not metadata["title"]
            and not metadata["published_at"]
            and not metadata["body_text"]
            and not (
                source.get("allow_documents", False)
                and (candidate.get("title_hint") or candidate.get("published_hint"))
            )
            and not is_direct_seed(candidate)
        ):
            increment_debug_metric(debug_info, source, "article_fetch_failed_total")
            add_debug_entry(
                debug_info,
                source,
                stage="article_page",
                reason="article_fetch_failed",
                title=candidate["title_hint"],
                url=candidate["news_url"],
                error=REQUEST_ERRORS.get(candidate["news_url"], ""),
            )
            continue
        raw_title = metadata["title"] or candidate["title_hint"]
        if is_generic_title(raw_title, source) and candidate.get("title_hint"):
            raw_title = candidate["title_hint"]
        body_text = normalize_text(metadata.get("body_text"))
        url_signal_text = f"{raw_title} {decoded_url_text(candidate['news_url'])}"
        context_signal_text = f"{url_signal_text} {candidate['context_text']}"
        combined_text = f"{context_signal_text} {body_text}"
        domains = detect_domains(url_signal_text)
        if not domains and candidate["context_text"]:
            domains = detect_domains(context_signal_text)
        if not domains and body_text:
            domains = detect_domains(combined_text)
        if not domains:
            domains = source.get("fallback_domains", [])
        if not domains:
            domains = candidate["domains"]

        published_at = (
            metadata["published_at"]
            or candidate.get("published_hint")
            or extract_date(raw_title)
            or extract_date(body_text)
            or extract_date(candidate["context_text"])
            or extract_date_from_url(candidate["news_url"])
        )
        published_dt = parse_published_datetime(published_at, candidate["news_url"])
        relevant_summary = build_relevant_summary(body_text or combined_text, domains)
        english_title = translate_title_to_english(source, raw_title, domains)
        english_summary = build_english_summary(source, raw_title, relevant_summary, domains)
        keep_reason = rejection_reason(
            source=source,
            title=clean_title(raw_title),
            url=candidate["news_url"],
            context_text=candidate["context_text"],
            body_text=body_text,
            published_at=published_at,
            domains=domains,
            recent_days=recent_days,
        )
        if (
            keep_reason == "finance_general_not_news_like"
            and is_direct_seed(candidate)
            and published_dt is not None
            and domains
        ):
            keep_reason = "kept"
        if (
            keep_reason == "not_recent_or_missing_date"
            and is_direct_seed(candidate)
            and published_dt is not None
            and is_recent_enough(published_dt, FALLBACK_RECENT_DAYS)
        ):
            keep_reason = "kept"
        if keep_reason != "kept":
            add_debug_entry(
                debug_info,
                source,
                stage="article_filter",
                reason=keep_reason,
                title=raw_title,
                url=candidate["news_url"],
                published_at=published_at,
                domains=domains,
            )
            continue

        results.append(
            build_article_record(
                source=source,
                source_url=candidate["source_url"],
                news_url=candidate["news_url"],
                raw_title=raw_title,
                relevant_summary=relevant_summary,
                english_title=english_title,
                english_summary=english_summary,
                published_at=published_at,
                domains=domains,
                recent_days=recent_days,
            )
        )
        increment_debug_metric(debug_info, source, "kept_total")

    source["_debug_info"] = debug_info.get(source_key, {})
    return results


def source_has_rss(source: Dict) -> bool:
    return bool(source.get("rss_url")) and feedparser is not None


def source_has_html(source: Dict) -> bool:
    return bool(source.get("list_urls") or source.get("direct_items"))


def source_recent_days(source: Dict, recent_days: int) -> int:
    override = source.get("recent_days")
    if override is None:
        return recent_days
    try:
        return int(override)
    except Exception:
        return recent_days


def recent_windows() -> List[int]:
    windows = [PRIMARY_RECENT_DAYS]
    if FALLBACK_RECENT_DAYS != PRIMARY_RECENT_DAYS:
        windows.append(FALLBACK_RECENT_DAYS)
    return windows


def fetch_source_articles(session: requests.Session, source: Dict) -> List[Dict]:
    fetchers = []
    # RSS sources use the simpler a.py-style path; HTML sources keep the official-site scraping path.
    if source_has_rss(source):
        fetchers.append(("rss", lambda days: fetch_from_rss(source, days)))
    if source_has_html(source):
        fetchers.append(("html", lambda days: fetch_from_html(session, source, days)))

    if not fetchers:
        return []

    fallback_items: List[Dict] = []
    for recent_days in recent_windows():
        effective_days = source_recent_days(source, recent_days)
        for mode_name, fetcher in fetchers:
            items = fetcher(effective_days)
            if items:
                for item in items:
                    item["source_type"] = mode_name
                    item["window_used"] = effective_days
                return items
            if recent_days == FALLBACK_RECENT_DAYS:
                fallback_items.extend(items)

    return fallback_items


def dedupe_against_seen(items: List[Dict], seen_urls: Set[str]) -> List[Dict]:
    kept = []
    local_seen: Set[str] = set()
    for item in items:
        url = item.get("news_url")
        if not url:
            continue
        if url in seen_urls or url in local_seen:
            continue
        local_seen.add(url)
        kept.append(item)
    return kept


# =========================
# 6. CLEAN
# =========================
def clean_articles(items: List[Dict]) -> List[Dict]:
    return dedupe_against_seen(items, set())


# =========================
# 7. PROCESS
# =========================
def process_articles(items: List[Dict]) -> List[Dict]:
    processed = []
    for item in items:
        enriched = dict(item)
        domains = list(enriched.get("domains", []))
        domain = classify_domain_for_article(domains)
        sentiment_input = normalize_text(
            " ".join(
                [
                    enriched.get("english_title", ""),
                    enriched.get("english_summary", ""),
                    enriched.get("relevant_summary", ""),
                ]
            )
        )
        sentiment = analyze_sentiment(sentiment_input)
        enriched["domain"] = domain
        enriched["sentiment"] = sentiment["sentiment_score"]
        enriched["sentiment_label"] = sentiment["sentiment_label"]
        enriched["sentiment_score"] = sentiment["sentiment_score"]
        processed.append(enriched)
    return processed


# =========================
# 8. AGGREGATE
# =========================
def aggregate_articles(items: List[Dict]) -> Dict[str, object]:
    domain_scores: Dict[str, List[float]] = {}

    for item in items:
        score = float(item.get("sentiment", 0.0))
        item_domains = list(item.get("domains", [])) or [item.get("domain", "finance_general")]
        for domain_name in item_domains:
            domain_scores.setdefault(domain_name, []).append(score)

    def average(values: List[float]) -> float:
        return round(sum(values) / len(values), 4) if values else 0.0

    overall_values = [float(item.get("sentiment", 0.0)) for item in items]
    return {
        "overall_sentiment": average(overall_values),
        "domains": {
            domain_name: average(values)
            for domain_name, values in sorted(domain_scores.items())
        },
        "total_articles": len(items),
    }


# =========================
# 9. FETCH ALL
# =========================
def fetch_articles(session: requests.Session) -> List[Dict]:
    collected: List[Dict] = []

    sources = MERGED_GOVERNMENT_SOURCES
    if SELECTED_COUNTRY_CODES:
        sources = [
            source
            for source in MERGED_GOVERNMENT_SOURCES
            if source.get("country_code", "").upper() in SELECTED_COUNTRY_CODES
        ]

    for source in sources:
        print(f"Fetching: {source['country_name']} - {source['institution_name']}")
        items = fetch_source_articles(session, source)
        items = clean_articles(items)
        items = process_articles(items)
        collected.extend(items)
        print(f"  -> collected {len(items)} items")
        print_source_debug_summary(source, len(items))
        time.sleep(SOURCE_DELAY_SECONDS)

    return collected


def format_metrics_for_result(items: List[Dict]) -> List[Dict]:
    formatted = []
    for item in items:
        formatted.append(
            {
                "metric_name": item.get("domain", "finance_general"),
                "sentiment_label": sentiment_label_from_score(float(item.get("sentiment", 0.0))),
                "sentiment_score": round(float(item.get("sentiment", 0.0)), 4),
                "analysis_note": item.get("english_title") or item.get("raw_title", ""),
                "metric_value": None,
                "previous_value": None,
                "unit": None,
                "source": item.get("news_url") or item.get("source_url") or "government_news",
                "data_date": item.get("published_at", ""),
            }
        )
    return formatted


def sentiment_label_from_score(score: float) -> str:
    if score > 0.05:
        return "positive"
    if score < -0.05:
        return "negative"
    return "neutral"


def region_for_country(country_code: str) -> str:
    return COUNTRY_REGION_MAP.get(country_code, "other")


def build_country_summary(country_code: str, country_name: str, items: List[Dict], analyzed_at: str) -> Dict[str, object]:
    scores = [float(item.get("sentiment", 0.0)) for item in items]
    overall_score = round(sum(scores) / len(scores), 4) if scores else 0.0
    positive_count = sum(1 for score in scores if score > 0.05)
    negative_count = sum(1 for score in scores if score < -0.05)
    neutral_count = len(scores) - positive_count - negative_count

    return {
        "country_code": country_code,
        "country_name": country_name,
        "region": region_for_country(country_code),
        "overall_score": overall_score,
        "overall_label": sentiment_label_from_score(overall_score),
        "positive_count": positive_count,
        "neutral_count": neutral_count,
        "negative_count": negative_count,
        "analyzed_at": analyzed_at,
    }


def build_country_details(items: List[Dict], analyzed_at: str) -> Dict[str, object]:
    grouped: Dict[str, List[Dict]] = {}
    for item in items:
        grouped.setdefault(item.get("country_code", ""), []).append(item)

    details: Dict[str, object] = {}
    for country_code, country_items in grouped.items():
        country_name = country_items[0].get("country_name", country_code)
        overall = build_country_summary(country_code, country_name, country_items, analyzed_at)
        details[country_code] = {
            "success": True,
            "country": {
                "code": country_code,
                "name": country_name,
                "region": region_for_country(country_code),
            },
            "overall": {
                "score": overall["overall_score"],
                "label": overall["overall_label"],
                "positive_count": overall["positive_count"],
                "neutral_count": overall["neutral_count"],
                "negative_count": overall["negative_count"],
                "analyzed_at": analyzed_at,
            },
            "metrics": format_metrics_for_result(country_items),
        }
    return details


def build_mock_style_result(items: List[Dict]) -> Dict[str, object]:
    analyzed_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    grouped: Dict[str, List[Dict]] = {}
    for item in items:
        grouped.setdefault(item.get("country_code", ""), []).append(item)

    country_rows = []
    country_scores = []
    for country_code, country_items in sorted(grouped.items()):
        country_name = country_items[0].get("country_name", country_code)
        summary = build_country_summary(country_code, country_name, country_items, analyzed_at)
        country_rows.append(summary)
        country_scores.append(summary["overall_score"])

    global_score = round(sum(country_scores) / len(country_scores), 4) if country_scores else 0.0

    return {
        "global_sentiment": {
            "success": True,
            "global_score": global_score,
            "global_label": sentiment_label_from_score(global_score),
            "countries_count": len(country_rows),
            "analyzed_at": analyzed_at,
        },
        "countries": {
            "success": True,
            "count": len(country_rows),
            "countries": country_rows,
        },
        "country_details": build_country_details(items, analyzed_at),
    }


def save_result_json(result: Dict[str, object], output_path: str = OUTPUT_JSON_PATH) -> str:
    normalized_path = os.path.normpath(output_path)
    parent = os.path.dirname(normalized_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(normalized_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return normalized_path


# =========================
# 10. PIPELINE
# =========================
def run_pipeline() -> Dict[str, object]:
    print("Fetching news...")
    with requests.Session() as session:
        articles = fetch_articles(session)

    print("Fetched:", len(articles))
    print("After cleaning:", len(articles))
    return build_mock_style_result(articles)


def run() -> Dict[str, object]:
    return run_pipeline()


# =========================
# 11. MAIN
# =========================
if __name__ == "__main__":
    result = run_pipeline()
    output_path = save_result_json(result)
    print(f"Saved JSON: {os.path.abspath(output_path)}")
