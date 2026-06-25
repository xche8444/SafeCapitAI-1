"""
test_live.py — Test Layer3 with real database data (no mocks)

Usage:
    cd SafeCapitAI-1\CS50_6\Safeguard
    python -m Layer3_model.test_live AAPL
"""
import os, sys, json

_safeguard_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, _safeguard_dir)

from dotenv import load_dotenv
load_dotenv(os.path.join(_safeguard_dir, ".env"))

from openai import OpenAI
from Layer3_model.prompt import SYSTEM_PROMPT, build_user_prompt

# ── Import real data sources ──────────────────────────────────────────────────────────
from backend.service import get_cached_detection_result

def get_news(ticker):
    try:
        from news_analysis.db.repository import get_latest_aggregate
        row = get_latest_aggregate(ticker)
        if not row:
            return None
        total_score, verdict, article_count, summary_text = row
        return {"verdict": verdict or "Neutral", "score": float(total_score or 0.5),
                "article_count": int(article_count or 0), "summary": summary_text or ""}
    except Exception as e:
        print(f"[news] {e}")
        return None

def main():
    ticker = sys.argv[1].upper() if len(sys.argv) > 1 else "AAPL"
    print(f"\n=== Reading real data: {ticker} ===")

    tech = get_cached_detection_result(ticker)
    news = get_news(ticker)

    if tech is None:
        print("[ERROR] No technical data found. Please run detection first.")
        sys.exit(1)

    print(f"  final          : {tech.get('final')}")
    print(f"  shortTerm      : {tech.get('shortTerm')}")
    print(f"  midTerm        : {tech.get('midTerm')}")
    print(f"  longTerm       : {tech.get('longTerm')}")
    print(f"  interpretation : {tech.get('interpretation')}")
    print(f"  news           : {news}")

    prompt = build_user_prompt(ticker, tech, news)
    print(f"\n=== Actual prompt ===\n{prompt}")

    api_key = os.getenv("GROQ_API_KEY", "")
    client = OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1", timeout=20.0)

    print("\n=== Calling API ... ===")
    resp = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "system", "content": SYSTEM_PROMPT},
                  {"role": "user",   "content": prompt}],
        temperature=0.2, max_tokens=600,
        response_format={"type": "json_object"},
    )
    raw = resp.choices[0].message.content.strip()
    print(f"\n=== Raw response ===\n{raw}")

    parsed = json.loads(raw)
    print(f"\n=== Parsed result ===")
    print(f"  verdict    : {parsed.get('verdict')}")
    print(f"  confidence : {parsed.get('confidence')}")
    print(f"  analysis   : {parsed.get('analysis')}")
    print(f"\n  tokens: {resp.usage.total_tokens}")

if __name__ == "__main__":
    main()
