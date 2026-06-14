from __future__ import annotations

from pathlib import Path

DENSE_PDF_VIEWPORT = {"width": 1180, "height": 1800}
PRINT_PDF_VIEWPORT = {"width": 1440, "height": 2200}


def _get_sync_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - exercised via unit test
        raise RuntimeError(
            "Playwright is required for PDF export. Install it with `pip install playwright` "
            "and then run `python -m playwright install chromium`."
        ) from exc
    return sync_playwright


def _wait_for_page_ready(page) -> None:
    page.wait_for_load_state("load")
    try:
        page.wait_for_load_state("networkidle", timeout=5_000)
    except Exception:
        pass
    try:
        page.wait_for_function(
            "() => Array.from(document.images).every((img) => img.complete)",
            timeout=5_000,
        )
    except Exception:
        pass


def _pdf_options(layout: str) -> tuple[dict[str, int], str, dict[str, object]]:
    if layout == "print":
        return (
            PRINT_PDF_VIEWPORT,
            "print",
            {
                "format": "A4",
                "print_background": True,
                "prefer_css_page_size": True,
                "display_header_footer": False,
            },
        )
    if layout == "dense":
        return (
            DENSE_PDF_VIEWPORT,
            "print",
            {
                "format": "A4",
                "print_background": True,
                "prefer_css_page_size": True,
                "display_header_footer": False,
            },
        )
    raise ValueError("PDF layout must be 'dense' or 'print'.")


def export_report_pdf(
    *,
    html_path: str | Path,
    output_path: str | Path | None = None,
    layout: str = "dense",
) -> dict[str, object]:
    html_file = Path(html_path).expanduser().resolve()
    if not html_file.exists():
        raise FileNotFoundError(f"HTML report not found: {html_file}")

    pdf_file = Path(output_path).expanduser().resolve() if output_path else html_file.with_suffix(".pdf")
    pdf_file.parent.mkdir(parents=True, exist_ok=True)
    viewport, media, pdf_options = _pdf_options(layout)

    sync_playwright = _get_sync_playwright()
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except Exception as exc:  # pragma: no cover - depends on local browser install
            raise RuntimeError(
                "Chromium is not available for Playwright PDF export. Run `python -m playwright install chromium`."
            ) from exc

        try:
            context = browser.new_context(viewport=viewport, java_script_enabled=True)
            page = context.new_page()
            page.goto(html_file.as_uri(), wait_until="load")
            page.evaluate("(layout) => { document.documentElement.dataset.pdfLayout = layout; }", layout)
            page.emulate_media(media=media)
            _wait_for_page_ready(page)
            page.pdf(path=str(pdf_file), **pdf_options)
        finally:
            browser.close()

    return {
        "status": "ok",
        "htmlPath": str(html_file),
        "pdfPath": str(pdf_file),
        "renderer": "playwright-chromium",
        "layout": layout,
        "media": media,
        "message": "PDF export completed with Playwright Chromium.",
    }


def export_report_pdf_stub(*, html_path: str | Path, output_path: str | Path | None = None) -> dict[str, object]:
    return export_report_pdf(html_path=html_path, output_path=output_path)
