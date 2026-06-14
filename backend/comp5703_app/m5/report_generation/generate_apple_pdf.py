from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv


def _find_project_root() -> Path:
    current = Path(__file__).resolve()
    for path in current.parents:
        if (path / "backend" / "app" / "m5" / "report_generation" / "service.py").exists():
            return path
        if (path / "app" / "m5" / "report_generation" / "service.py").exists() and path.name == "backend":
            return path.parent
    raise RuntimeError("Could not locate the project root from generate_apple_pdf.py")


PROJECT_ROOT = _find_project_root()
BACKEND_DIR = PROJECT_ROOT / "backend"
OUTPUT_DIR = BACKEND_DIR / "app" / "m5" / "report_generation" / "output"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env")

from comp5703_app.m5.report_generation import export_report_pdf, generate_company_report_html


def main() -> int:
    result = generate_company_report_html("AAPL", output_dir=OUTPUT_DIR)
    html_path = Path(result["output_path"]).resolve()
    pdf_result = export_report_pdf(html_path=html_path)
    context = result["context"]

    print(f"Ticker: {context.company.ticker_name}")
    print(f"Display name: {context.company.display_name}")
    print(f"Resolved ID: {context.company.company_id}")
    print(f"Fiscal year: {context.company.fiscal_year}")
    print(f"HTML report: {html_path}")
    print(f"PDF report: {pdf_result['pdfPath']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
