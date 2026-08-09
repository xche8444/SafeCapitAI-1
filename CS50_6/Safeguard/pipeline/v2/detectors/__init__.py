"""V2 detector implementations isolated from the V1 registry."""

from .head_shoulders import (
    detect_head_and_shoulders_v2,
    detect_inverse_head_and_shoulders_v2,
)
from .multiple_extrema import (
    detect_double_bottom_v2,
    detect_double_top_v2,
    detect_triple_bottom_v2,
    detect_triple_top_v2,
)
from .candlesticks import (
    InteractionZone,
    detect_all_core_candlesticks_v2,
    detect_bearish_engulfing_v2,
    detect_bearish_harami_v2,
    detect_bullish_engulfing_v2,
    detect_bullish_harami_v2,
    detect_doji_v2,
    detect_evening_star_v2,
    detect_hammer_v2,
    detect_inverted_hammer_v2,
    detect_morning_star_v2,
    detect_rejection_candles_v2,
    detect_shooting_star_v2,
    detect_spinning_top_v2,
)
from .consolidations import (
    detect_ascending_triangle_v2,
    detect_descending_triangle_v2,
    detect_rectangle_v2,
    detect_symmetrical_triangle_v2,
)
from .cup_handle import detect_cup_and_handle_v2
from .flags_pennants import detect_flag_v2, detect_pennant_v2
from .diamonds_megaphone import (
    detect_diamond_bottom_v2,
    detect_diamond_top_v2,
    detect_megaphone_v2,
)
from .wedges import detect_falling_wedge_v2, detect_rising_wedge_v2
from .channels import detect_ascending_channel_v2, detect_descending_channel_v2
from .harmonics import (
    detect_bat_v2,
    detect_butterfly_v2,
    detect_crab_v2,
    detect_cypher_v2,
    detect_gartley_v2,
    detect_shark_v2,
)

__all__ = [
    "detect_head_and_shoulders_v2",
    "detect_inverse_head_and_shoulders_v2",
    "detect_double_bottom_v2",
    "detect_double_top_v2",
    "detect_triple_bottom_v2",
    "detect_triple_top_v2",
    "InteractionZone",
    "detect_all_core_candlesticks_v2",
    "detect_bearish_engulfing_v2",
    "detect_bearish_harami_v2",
    "detect_bullish_engulfing_v2",
    "detect_bullish_harami_v2",
    "detect_doji_v2",
    "detect_evening_star_v2",
    "detect_hammer_v2",
    "detect_inverted_hammer_v2",
    "detect_morning_star_v2",
    "detect_rejection_candles_v2",
    "detect_shooting_star_v2",
    "detect_spinning_top_v2",
    "detect_ascending_triangle_v2",
    "detect_descending_triangle_v2",
    "detect_rectangle_v2",
    "detect_symmetrical_triangle_v2",
    "detect_cup_and_handle_v2",
    "detect_flag_v2",
    "detect_pennant_v2",
    "detect_diamond_bottom_v2",
    "detect_diamond_top_v2",
    "detect_megaphone_v2",
    "detect_falling_wedge_v2",
    "detect_rising_wedge_v2",
    "detect_ascending_channel_v2",
    "detect_descending_channel_v2",
    "detect_bat_v2",
    "detect_butterfly_v2",
    "detect_crab_v2",
    "detect_cypher_v2",
    "detect_gartley_v2",
    "detect_shark_v2",
]
