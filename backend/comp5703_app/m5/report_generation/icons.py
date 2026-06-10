from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
ICON_DIR = PACKAGE_DIR / "assets" / "streamline" / "core_duo"

_XML_DECLARATION = re.compile(r"^\s*<\?xml[^>]*>\s*")
_ID_PATTERN = re.compile(r'(\bid=")([^"]+)(")')
_URL_REF_PATTERN = re.compile(r"url\(#([^)]+)\)")
_HREF_PATTERN = re.compile(r'((?:href|xlink:href)="#)([^"]+)(")')
_ARIA_REF_PATTERN = re.compile(r'((?:aria-labelledby|aria-describedby)=")([^"]+)(")')


def _prefix_reference_list(value: str, prefix: str) -> str:
    return " ".join(f"{prefix}-{token}" for token in value.split())


def _prefix_svg_ids(svg: str, prefix: str) -> str:
    if not prefix:
        return svg
    svg = _ID_PATTERN.sub(lambda match: f'{match.group(1)}{prefix}-{match.group(2)}{match.group(3)}', svg)
    svg = _URL_REF_PATTERN.sub(lambda match: f"url(#{prefix}-{match.group(1)})", svg)
    svg = _HREF_PATTERN.sub(lambda match: f'{match.group(1)}{prefix}-{match.group(2)}{match.group(3)}', svg)
    return _ARIA_REF_PATTERN.sub(
        lambda match: f'{match.group(1)}{_prefix_reference_list(match.group(2), prefix)}{match.group(3)}',
        svg,
    )


@lru_cache(maxsize=None)
def _load_raw_svg(icon_name: str) -> str:
    icon_path = ICON_DIR / f"{icon_name}.svg"
    if not icon_path.exists():
        raise FileNotFoundError(f"Icon asset not found: {icon_path}")
    svg = _XML_DECLARATION.sub("", icon_path.read_text(encoding="utf-8").strip())
    if "<svg" not in svg:
        raise ValueError(f"Icon asset is not a valid SVG: {icon_path}")
    return svg


def render_icon_markup(icon_name: str, *, instance_id: str | None = None) -> str:
    return _prefix_svg_ids(_load_raw_svg(icon_name), instance_id or icon_name)
