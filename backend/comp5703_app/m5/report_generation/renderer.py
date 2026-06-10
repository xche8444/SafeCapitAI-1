from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .icons import render_icon_markup
from .schemas import ReportContext
from .visuals import (
    build_score_cards,
    render_similar_company_chart_svg,
    render_trend_chart_svg,
    similar_company_axes,
    spark_bar,
)

PACKAGE_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = PACKAGE_DIR / "templates"
STYLE_DIR = PACKAGE_DIR / "styles"
ASSET_DIR = PACKAGE_DIR / "assets"

SECTION_ICON_KEYS = (
    "summary",
    "scores",
    "snapshot",
    "trend",
    "signals",
    "domains",
    "regulatory",
    "peers",
    "timeline",
    "sources",
    "credits",
)
SCORE_ICON_ASSETS = {
    "fragility": "summary",
    "liquidity": "snapshot",
    "debt": "scores",
    "refinancing": "trend",
    "confidence": "regulatory",
}


def _template_environment() -> Environment:
    env = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["spark_bar"] = spark_bar
    return env


def _chart_title(axes: list[dict[str, str]]) -> str:
    labels = [axis["label"] for axis in axes]
    if len(labels) >= 3:
        return "Liquidity, debt, and refinancing radar"
    if len(labels) == 2:
        return f"{labels[0]} vs {labels[1]} peer scatter"
    if len(labels) == 1:
        return f"{labels[0]} peer bar chart"
    return ""


def render_report_html(context: ReportContext) -> str:
    report_css = (STYLE_DIR / "report.css").read_text(encoding="utf-8")
    print_css = (STYLE_DIR / "print.css").read_text(encoding="utf-8")
    shield_svg = (ASSET_DIR / "safeguard_mark.svg").read_text(encoding="utf-8")
    template = _template_environment().get_template("report.html.j2")
    section_icons = {key: render_icon_markup(key, instance_id=f"section-{key}") for key in SECTION_ICON_KEYS}
    score_icons = {
        key: render_icon_markup(asset_name, instance_id=f"score-{key}")
        for key, asset_name in SCORE_ICON_ASSETS.items()
    }
    axes = similar_company_axes(context.current_company_radar)
    similar_companies = [
        item
        for item in context.similar_companies
        if all(getattr(item, key) is not None for key, _ in axes)
    ]
    radar_companies = (
        [context.current_company_radar, *similar_companies]
        if context.current_company_radar is not None and axes and similar_companies
        else []
    )
    similar_axes = [{"key": key, "label": label} for key, label in axes]
    similar_chart_mode = {3: "radar", 2: "scatter", 1: "bar"}.get(len(axes), "")
    return template.render(
        context=asdict(context),
        report_css=report_css,
        print_css=print_css,
        shield_svg=shield_svg,
        section_icons=section_icons,
        score_icons=score_icons,
        trend_svg=render_trend_chart_svg(context.history),
        similar_chart_svg=render_similar_company_chart_svg(radar_companies, axes),
        similar_chart_mode=similar_chart_mode,
        similar_chart_title=_chart_title(similar_axes),
        similar_axes=similar_axes,
        radar_companies=[asdict(item) for item in radar_companies],
        score_cards=[asdict(item) for item in build_score_cards(context.scores)],
        streamline_credit_url="https://www.streamlinehq.com",
        streamline_credit_label="Free icons from Streamline",
        streamline_set_name="Streamline Core Duo Free",
    )
