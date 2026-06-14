from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from html import escape
from math import cos, floor, pi, sin

from .schemas import ReportHistoryPoint, ReportScore, SimilarCompanyRadar

SVG_WIDTH = 980
SVG_HEIGHT = 360
CHART_PADDING_LEFT = 64
CHART_PADDING_RIGHT = 28
CHART_PADDING_TOP = 24
CHART_PADDING_BOTTOM = 42

SERIES_META = (
    ("fragility_score", "Composite", "#154b75"),
    ("liquidity_score", "Liquidity", "#2f7d4b"),
    ("debt_score", "Debt", "#a45f16"),
    ("refinancing_score", "Refinancing", "#7a3cb0"),
)

SIMILAR_SCORE_AXES = (
    ("liquidity_score", "Liquidity"),
    ("debt_score", "Debt"),
    ("refinancing_score", "Refinancing"),
)
RADAR_AXES = SIMILAR_SCORE_AXES

RADAR_COLORS = ("#154b75", "#2f7d4b", "#a45f16", "#7a3cb0", "#a33b3b", "#52606d")
PEER_CHART_LIMIT = 6


@dataclass(frozen=True)
class ScoreCardView:
    key: str
    label: str
    display_value: str
    tone: str
    supporting_value: str
    label_text: str


def format_score(value: float | int | None) -> str:
    if value is None:
        return "--"
    number = float(value)
    rounded = round(number, 1)
    if rounded.is_integer():
        return str(int(rounded))
    return f"{rounded:.1f}"


def score_tone(value: float | int | None) -> str:
    if value is None:
        return "unknown"
    score = float(value)
    if score < 30:
        return "stable"
    if score < 60:
        return "guarded"
    if score < 80:
        return "pressured"
    return "fragile"


def build_score_cards(scores: list[ReportScore]) -> list[ScoreCardView]:
    return [
        ScoreCardView(
            key=item.key,
            label=item.label,
            display_value=format_score(item.score),
            tone=score_tone(item.score),
            supporting_value=item.supporting_value,
            label_text=item.label_text,
        )
        for item in scores
    ]


def render_trend_chart_svg(history: list[ReportHistoryPoint]) -> str:
    if len(history) < 3:
        return ""

    plot_width = SVG_WIDTH - CHART_PADDING_LEFT - CHART_PADDING_RIGHT
    plot_height = SVG_HEIGHT - CHART_PADDING_TOP - CHART_PADDING_BOTTOM

    def x_at(index: int) -> float:
        if len(history) == 1:
            return CHART_PADDING_LEFT
        return CHART_PADDING_LEFT + (plot_width * index / (len(history) - 1))

    def y_at(score: float | int | None) -> float:
        safe_score = 0.0 if score is None else max(0.0, min(100.0, float(score)))
        return CHART_PADDING_TOP + (1 - safe_score / 100.0) * plot_height

    grid_lines = []
    for tick in (0, 20, 40, 60, 80, 100):
        y = y_at(tick)
        grid_lines.append(
            f'<line x1="{CHART_PADDING_LEFT}" y1="{y:.2f}" x2="{SVG_WIDTH - CHART_PADDING_RIGHT}" y2="{y:.2f}" class="trend-grid" />'
        )
        grid_lines.append(
            f'<text x="{CHART_PADDING_LEFT - 12}" y="{y + 4:.2f}" text-anchor="end" class="trend-axis-label">{tick}</text>'
        )

    x_axis = (
        f'<line x1="{CHART_PADDING_LEFT}" y1="{SVG_HEIGHT - CHART_PADDING_BOTTOM}" '
        f'x2="{SVG_WIDTH - CHART_PADDING_RIGHT}" y2="{SVG_HEIGHT - CHART_PADDING_BOTTOM}" class="trend-axis" />'
    )
    y_axis = (
        f'<line x1="{CHART_PADDING_LEFT}" y1="{CHART_PADDING_TOP}" '
        f'x2="{CHART_PADDING_LEFT}" y2="{SVG_HEIGHT - CHART_PADDING_BOTTOM}" class="trend-axis" />'
    )

    series_markup = []
    point_markup = []
    for key, _, color in SERIES_META:
        points = []
        for index, item in enumerate(history):
            value = getattr(item, key)
            if value is None:
                continue
            points.append(f"{x_at(index):.2f},{y_at(value):.2f}")
            point_markup.append(
                f'<circle cx="{x_at(index):.2f}" cy="{y_at(value):.2f}" r="3.4" fill="{color}" />'
            )
        if len(points) >= 2:
            series_markup.append(
                f'<polyline points="{" ".join(points)}" fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />'
            )

    year_labels = [
        f'<text x="{x_at(index):.2f}" y="{SVG_HEIGHT - 12:.2f}" text-anchor="middle" class="trend-axis-label">{escape(str(item.year))}</text>'
        for index, item in enumerate(history)
    ]

    return "\n".join(
        [
            f'<svg viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" class="trend-svg" aria-label="Historical fragility trend chart">',
            *grid_lines,
            x_axis,
            y_axis,
            *series_markup,
            *point_markup,
            *year_labels,
            "</svg>",
        ]
    )


def spark_bar(value: float | int | None) -> str:
    if value is None:
        return '<span class="table-score-empty">--</span>'
    score = max(0, min(100, int(floor(float(value)))))
    tone = score_tone(score)
    return (
        f'<span class="table-score table-score-{tone}">'
        f'<span class="table-score-fill" style="width: {score}%"></span>'
        f'<span class="table-score-value">{escape(format_score(value))}</span>'
        "</span>"
    )


def similar_company_axes(company: SimilarCompanyRadar | None) -> tuple[tuple[str, str], ...]:
    if company is None:
        return ()
    return tuple(axis for axis in SIMILAR_SCORE_AXES if getattr(company, axis[0]) is not None)


def render_similar_company_chart_svg(
    companies: Sequence[SimilarCompanyRadar],
    axes: Sequence[tuple[str, str]],
) -> str:
    visible_companies = list(companies[:PEER_CHART_LIMIT])
    visible_axes = tuple(axes)
    if not visible_companies or not visible_axes:
        return ""
    if len(visible_axes) >= 3:
        return render_similar_company_radar_svg(visible_companies, axes=visible_axes[:3])
    if len(visible_axes) == 2:
        return _render_similar_company_scatter_svg(visible_companies, visible_axes)
    return _render_similar_company_bar_svg(visible_companies, visible_axes[0])


def _clip_score(value: float | int | None) -> float:
    return 0.0 if value is None else max(0.0, min(100.0, float(value)))


def _visual_extent(value: float | int | None) -> float:
    return 100.0 - _clip_score(value)


def _legend_label(company: SimilarCompanyRadar, index: int) -> str:
    if index == 0:
        return f"{company.ticker_name} (current)"
    return company.ticker_name


def _chart_legend(companies: Sequence[SimilarCompanyRadar], *, x: int = 336, start_y: int = 52) -> list[str]:
    legend: list[str] = []
    for index, company in enumerate(companies[:PEER_CHART_LIMIT]):
        color = RADAR_COLORS[index % len(RADAR_COLORS)]
        legend_y = start_y + index * 24
        legend.append(
            f'<g><rect x="{x}" y="{legend_y - 10}" width="12" height="12" rx="2" fill="{color}" />'
            f'<text x="{x + 20}" y="{legend_y:.2f}" class="peer-legend">{escape(_legend_label(company, index))}</text></g>'
        )
    return legend


def render_similar_company_radar_svg(
    companies: Sequence[SimilarCompanyRadar],
    axes: Sequence[tuple[str, str]] = RADAR_AXES,
) -> str:
    visible_axes = tuple(axes)
    if not companies or len(visible_axes) < 3:
        return ""

    width = 460
    height = 330
    cx = 200
    cy = 158
    radius = 108

    def axis_point(axis_index: int, extent: float | int | None, scale: float = 1.0) -> tuple[float, float]:
        safe_extent = _clip_score(extent)
        angle = -pi / 2 + (2 * pi * axis_index / len(visible_axes))
        distance = radius * scale * safe_extent / 100.0
        return cx + cos(angle) * distance, cy + sin(angle) * distance

    rings: list[str] = []
    for ring_value in (25, 50, 75, 100):
        points = []
        for axis_index, _ in enumerate(visible_axes):
            x, y = axis_point(axis_index, ring_value)
            points.append(f"{x:.2f},{y:.2f}")
        rings.append(f'<polygon points="{" ".join(points)}" class="radar-ring" />')

    axes: list[str] = []
    labels: list[str] = []
    for axis_index, (_, label) in enumerate(visible_axes):
        end_x, end_y = axis_point(axis_index, 100)
        label_x, label_y = axis_point(axis_index, 100, scale=1.18)
        axes.append(f'<line x1="{cx}" y1="{cy}" x2="{end_x:.2f}" y2="{end_y:.2f}" class="radar-axis" />')
        labels.append(
            f'<text x="{label_x:.2f}" y="{label_y + 4:.2f}" text-anchor="middle" class="radar-label">{escape(label)}</text>'
        )

    polygons: list[str] = []
    for index, company in enumerate(companies[:PEER_CHART_LIMIT]):
        color = RADAR_COLORS[index % len(RADAR_COLORS)]
        points = []
        for axis_index, (key, _) in enumerate(visible_axes):
            x, y = axis_point(axis_index, _visual_extent(getattr(company, key)))
            points.append(f"{x:.2f},{y:.2f}")
        polygons.append(
            f'<polygon points="{" ".join(points)}" fill="{color}" fill-opacity="0.12" stroke="{color}" stroke-width="2.4" />'
        )

    return "\n".join(
        [
            f'<svg viewBox="0 0 {width} {height}" class="similar-chart-svg radar-svg" aria-label="Liquidity debt refinancing radar">',
            *rings,
            *axes,
            *polygons,
            *labels,
            *_chart_legend(companies),
            "</svg>",
        ]
    )


def _render_similar_company_scatter_svg(
    companies: Sequence[SimilarCompanyRadar],
    axes: Sequence[tuple[str, str]],
) -> str:
    width = 460
    height = 330
    left = 58
    right = 146
    top = 32
    bottom = 50
    plot_width = width - left - right
    plot_height = height - top - bottom
    x_key, x_label = axes[0]
    y_key, y_label = axes[1]

    def x_at(value: float | int | None) -> float:
        return left + (_visual_extent(value) / 100.0) * plot_width

    def y_at(value: float | int | None) -> float:
        return top + (1 - _visual_extent(value) / 100.0) * plot_height

    grid: list[str] = []
    for tick in (0, 25, 50, 75, 100):
        x = x_at(tick)
        y = y_at(tick)
        grid.append(f'<line x1="{x:.2f}" y1="{top}" x2="{x:.2f}" y2="{top + plot_height}" class="peer-grid" />')
        grid.append(f'<line x1="{left}" y1="{y:.2f}" x2="{left + plot_width}" y2="{y:.2f}" class="peer-grid" />')
        grid.append(
            f'<text x="{x:.2f}" y="{height - 20}" text-anchor="middle" class="peer-axis-label">{tick}</text>'
        )
        grid.append(
            f'<text x="{left - 12}" y="{y + 4:.2f}" text-anchor="end" class="peer-axis-label">{tick}</text>'
        )

    points: list[str] = []
    for index, company in enumerate(companies[:PEER_CHART_LIMIT]):
        color = RADAR_COLORS[index % len(RADAR_COLORS)]
        x = x_at(getattr(company, x_key))
        y = y_at(getattr(company, y_key))
        radius = 6.6 if index == 0 else 5.4
        stroke_width = 3 if index == 0 else 1.8
        points.append(
            f'<g><title>{escape(company.display_name or company.ticker_name)}</title>'
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" fill="{color}" stroke="#ffffff" stroke-width="{stroke_width}" />'
            f'<text x="{x + 9:.2f}" y="{y - 8:.2f}" class="peer-point-label">{escape(company.ticker_name)}</text></g>'
        )

    return "\n".join(
        [
            f'<svg viewBox="0 0 {width} {height}" class="similar-chart-svg scatter-svg" aria-label="{escape(x_label)} versus {escape(y_label)} peer scatter">',
            *grid,
            f'<line x1="{left}" y1="{top + plot_height}" x2="{left + plot_width}" y2="{top + plot_height}" class="peer-axis" />',
            f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_height}" class="peer-axis" />',
            f'<text x="{left + plot_width / 2:.2f}" y="{height - 4}" text-anchor="middle" class="peer-axis-title">{escape(x_label)}</text>',
            f'<text x="14" y="{top + plot_height / 2:.2f}" text-anchor="middle" transform="rotate(-90 14 {top + plot_height / 2:.2f})" class="peer-axis-title">{escape(y_label)}</text>',
            *points,
            *_chart_legend(companies),
            "</svg>",
        ]
    )


def _render_similar_company_bar_svg(
    companies: Sequence[SimilarCompanyRadar],
    axis: tuple[str, str],
) -> str:
    key, label = axis
    width = 460
    row_height = 38
    top = 38
    left = 118
    right = 48
    plot_width = width - left - right
    height = max(170, top + len(companies[:PEER_CHART_LIMIT]) * row_height + 38)

    grid: list[str] = []
    for tick in (0, 25, 50, 75, 100):
        x = left + (_visual_extent(tick) / 100.0) * plot_width
        grid.append(f'<line x1="{x:.2f}" y1="24" x2="{x:.2f}" y2="{height - 26}" class="peer-grid" />')
        grid.append(f'<text x="{x:.2f}" y="{height - 8}" text-anchor="middle" class="peer-axis-label">{tick}</text>')

    bars: list[str] = []
    for index, company in enumerate(companies[:PEER_CHART_LIMIT]):
        color = RADAR_COLORS[index % len(RADAR_COLORS)]
        score = _clip_score(getattr(company, key))
        y = top + index * row_height
        bar_width = plot_width * _visual_extent(score) / 100.0
        bars.append(
            f'<g><title>{escape(company.display_name or company.ticker_name)}</title>'
            f'<text x="18" y="{y + 15:.2f}" class="peer-bar-label">{escape(_legend_label(company, index))}</text>'
            f'<rect x="{left}" y="{y}" width="{plot_width}" height="18" rx="4" class="peer-bar-track" />'
            f'<rect x="{left}" y="{y}" width="{bar_width:.2f}" height="18" rx="4" fill="{color}" class="peer-bar" />'
            f'<text x="{left + plot_width + 10}" y="{y + 14:.2f}" class="peer-bar-value">{escape(format_score(score))}</text></g>'
        )

    return "\n".join(
        [
            f'<svg viewBox="0 0 {width} {height}" class="similar-chart-svg bar-svg" aria-label="{escape(label)} peer bar chart">',
            f'<text x="{left + plot_width / 2:.2f}" y="14" text-anchor="middle" class="peer-axis-title">{escape(label)}</text>',
            *grid,
            *bars,
            "</svg>",
        ]
    )
