"""Unit tests for DataSourceConnector V2 (market-cap partitioning).

这些测试不依赖网络：我们通过子类化 DataSourceConnector 覆盖 `_run_screen`，
用脚本化响应驱动 Phase 1 / Phase 2 / Phase 3 逻辑，同时也单测若干纯函数。
"""

from __future__ import annotations

import math
import sys
import time
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dataCollection.services import dataSourceConnector as dsc_module  # noqa: E402
from dataCollection.services.dataSourceConnector import (  # noqa: E402
    DataSourceConnector,
    SATURATION_THRESHOLD,
    PAGE_SIZE,
)

# 屏蔽生产代码里的 time.sleep，测试无需等待节流。
# 这里覆盖 dataSourceConnector 模块内名字绑定，不污染全局 `time` 模块。
dsc_module.time = type("FakeTime", (), {"sleep": staticmethod(lambda _s: None)})()


# --------------------------------------------------------------------------- #
# 1. 纯函数单测
# --------------------------------------------------------------------------- #

def _query_to_dict(query) -> dict:
    """Serialize real or fallback Yahoo query objects into the shape these tests inspect."""
    if isinstance(query, dict):
        raw = query
    elif hasattr(query, "to_dict"):
        raw = query.to_dict()
    else:
        raw = {
            "operator": getattr(query, "operator"),
            "operands": getattr(query, "operands"),
        }

    return {
        "operator": str(raw["operator"]).upper(),
        "operands": [
            _query_to_dict(item)
            if isinstance(item, dict) or (
                hasattr(item, "operator") and hasattr(item, "operands")
            )
            else item
            for item in raw["operands"]
        ],
    }


class PureHelpersTests(unittest.TestCase):

    def test_build_marketcap_query_with_upper_bound(self):
        q = DataSourceConnector._build_marketcap_query("us", 1e7, 5e7)
        d = _query_to_dict(q)
        self.assertEqual(d["operator"], "AND")
        ops = d["operands"]
        # 第一项是 region=us
        self.assertEqual(ops[0]["operator"], "EQ")
        self.assertEqual(ops[0]["operands"], ["region", "us"])
        # 第二项是 btwn [intradaymarketcap, 1e7, 5e7]
        self.assertEqual(ops[1]["operator"], "BTWN")
        self.assertEqual(ops[1]["operands"][0], "intradaymarketcap")
        self.assertAlmostEqual(ops[1]["operands"][1], 1e7)
        self.assertAlmostEqual(ops[1]["operands"][2], 5e7)

    def test_build_marketcap_query_open_upper(self):
        q = DataSourceConnector._build_marketcap_query("us", 1e12, None)
        d = _query_to_dict(q)
        self.assertEqual(d["operator"], "AND")
        cap = d["operands"][1]
        self.assertEqual(cap["operator"], "GTE")
        self.assertEqual(cap["operands"][0], "intradaymarketcap")
        self.assertAlmostEqual(cap["operands"][1], 1e12)

    def test_split_midpoint_geometric(self):
        # 1e7 ~ 1e11 的几何中点应该是 1e9
        mid = DataSourceConnector._split_midpoint(1e7, 1e11)
        self.assertAlmostEqual(math.log10(mid), 9.0, places=6)

    def test_split_midpoint_open_right(self):
        # high=None 时指数扩展
        self.assertAlmostEqual(
            DataSourceConnector._split_midpoint(1e9, None), 1e10,
        )
        # low=0 时取 1e9 作为兜底
        self.assertEqual(DataSourceConnector._split_midpoint(0, None), 1e9)

    def test_split_midpoint_low_zero(self):
        # low=0, high=1e6 → sqrt(1 * 1e6) = 1000
        self.assertAlmostEqual(
            DataSourceConnector._split_midpoint(0, 1e6), 1000.0,
        )

    def test_can_split(self):
        self.assertTrue(DataSourceConnector._can_split(0, None))
        self.assertTrue(DataSourceConnector._can_split(1e7, 5e7))
        self.assertFalse(DataSourceConnector._can_split(100.0, 100.5))

    def test_merge_quotes_dedup(self):
        rows: List[dict] = []
        seen: set = set()
        q1 = [{"symbol": "AAPL"}, {"symbol": "MSFT"}]
        q2 = [{"symbol": "MSFT"}, {"symbol": "GOOG"}, {"symbol": None}]

        a1 = DataSourceConnector._merge_quotes(rows, seen, q1)
        a2 = DataSourceConnector._merge_quotes(rows, seen, q2)

        self.assertEqual(a1, 2)
        self.assertEqual(a2, 1)  # 只有 GOOG 新增（MSFT 去重，None 忽略）
        self.assertEqual([r["symbol"] for r in rows], ["AAPL", "MSFT", "GOOG"])

    def test_finalize_builds_expected_frame(self):
        quotes = [
            {"symbol": "A", "shortName": "A Inc", "exchange": "NMS",
             "quoteType": "EQUITY", "currency": "USD"},
            {"symbol": "B", "longname": "B Corp"},
            {"symbol": None},
        ]
        df = DataSourceConnector._finalize(quotes, "United States", "us")
        self.assertEqual(len(df), 2)
        self.assertEqual(sorted(df["symbol"].tolist()), ["A", "B"])
        self.assertEqual(df.loc[0, "country"], "United States")
        self.assertEqual(df.loc[0, "region_code"], "us")


# --------------------------------------------------------------------------- #
# 2. 端到端流程测试：通过 subclass 覆盖 _run_screen
# --------------------------------------------------------------------------- #

class ScriptedConnector(DataSourceConnector):
    """Runtime-patched connector: scripts a sequence of (quotes, total) responses
    by inspecting the query and offset, so we can exercise Phase 1/2/3 logic
    without touching the network.
    """

    def __init__(self, scripted_handler, **kwargs):
        super().__init__(**kwargs)
        self._handler = scripted_handler
        self.call_log: List[Tuple[dict, int, bool]] = []

    def _run_screen(self, query, offset, size=PAGE_SIZE, sort_asc=True):  # type: ignore[override]
        q_dict = _query_to_dict(query)
        self.call_log.append((q_dict, offset, sort_asc))
        return self._handler(q_dict, offset, sort_asc)


def _make_quotes(n: int, prefix: str = "S") -> List[dict]:
    """生成 n 个虚拟 quote。"""
    return [
        {
            "symbol": f"{prefix}{i:05d}",
            "shortName": f"{prefix} Inc {i}",
            "exchange": "NMS",
            "quoteType": "EQUITY",
            "currency": "USD",
        }
        for i in range(n)
    ]


def _extract_region(q_dict: dict) -> Optional[str]:
    if q_dict.get("operator") == "EQ" and q_dict["operands"][0] == "region":
        return q_dict["operands"][1]
    if q_dict.get("operator") == "AND":
        for op in q_dict["operands"]:
            r = _extract_region(op)
            if r:
                return r
    return None


def _extract_marketcap_range(q_dict: dict) -> Optional[Tuple[float, Optional[float]]]:
    if q_dict.get("operator") != "AND":
        return None
    for op in q_dict["operands"]:
        if op.get("operator") == "BTWN" and op["operands"][0] == "intradaymarketcap":
            return (op["operands"][1], op["operands"][2])
        if op.get("operator") == "GTE" and op["operands"][0] == "intradaymarketcap":
            return (op["operands"][1], None)
    return None


class EndToEndFlowTests(unittest.TestCase):

    def test_small_country_skips_partitioning(self):
        """小国家（total < 阈值）只触发 Phase 1，不分桶、不反向。"""
        pool = _make_quotes(600, prefix="SG")

        def handler(q_dict, offset, sort_asc):
            # 模拟分页返回
            page = pool[offset: offset + PAGE_SIZE]
            return {"quotes": page, "total": len(pool)}

        conn = ScriptedConnector(
            scripted_handler=handler,
            country_to_region={"Singapore": "sg"},
        )

        df, got = conn.fetch_country_symbols("Singapore")

        self.assertEqual(len(df), 600)
        self.assertEqual(got, 600)
        # 只发过 region=sg 查询（Phase 1），没有 AND(region, marketcap) 桶查询
        regions_only = [
            c for c in conn.call_log
            if c[0].get("operator") == "EQ" and c[0]["operands"][0] == "region"
        ]
        partition_calls = [
            c for c in conn.call_log
            if _extract_marketcap_range(c[0]) is not None
        ]
        self.assertGreater(len(regions_only), 0)
        self.assertEqual(len(partition_calls), 0)
        # 没有 desc 反向调用（Phase 3 未触发）
        self.assertTrue(all(c[2] is True for c in conn.call_log))

    def test_large_country_triggers_partitioning_and_reverse(self):
        """大国家（total >= 阈值）触发 Phase 2（分桶）+ Phase 3（反向）。"""

        # Phase 1 asc：返回 10000 条（触顶），A 前缀
        asc_pool = _make_quotes(10000, prefix="A")
        # Phase 3 desc：返回 10000 条（也可能触顶），Z 前缀（模拟字母表后段）
        desc_pool = _make_quotes(10000, prefix="Z")
        # 每个分桶返回 1500 条，各桶互不重叠
        # 桶序号用 (low, high) 生成
        bucket_quotes: Dict[Tuple, List[dict]] = {}

        def handler(q_dict, offset, sort_asc):
            mcap_range = _extract_marketcap_range(q_dict)
            if mcap_range is None:
                # 单 region 条件 → Phase 1 或 Phase 3
                pool = asc_pool if sort_asc else desc_pool
                page = pool[offset: offset + PAGE_SIZE]
                return {"quotes": page, "total": 20000}  # total 故意大于 10000
            # 市值桶：每桶固定返回 1500 条，symbol 用 (low,high,offset) 保证唯一
            low, high = mcap_range
            key = (low, high)
            if key not in bucket_quotes:
                bucket_quotes[key] = [
                    {
                        "symbol": f"B{abs(hash(key)) % 1_000_000:06d}_{i:05d}",
                        "shortName": "bucket symbol",
                        "quoteType": "EQUITY",
                    }
                    for i in range(1500)
                ]
            pool = bucket_quotes[key]
            page = pool[offset: offset + PAGE_SIZE]
            return {"quotes": page, "total": len(pool)}  # 1500 < 9800 → 不触发二分

        conn = ScriptedConnector(
            scripted_handler=handler,
            country_to_region={"United States": "us"},
        )

        df, got = conn.fetch_country_symbols("United States")

        # 预期：Phase 1 拿到 10000（A 前缀），Phase 2 八桶 × 1500 = 12000（全新），Phase 3 10000（Z 前缀，全新）
        # 合计 32000 唯一 symbol
        self.assertEqual(got, 10000 + 8 * 1500 + 10000)
        self.assertEqual(len(df), got)

        # 确认 Phase 2 发出了至少 8 个市值桶查询
        bucket_calls = [
            c for c in conn.call_log
            if _extract_marketcap_range(c[0]) is not None
        ]
        unique_buckets = {_extract_marketcap_range(c[0]) for c in bucket_calls}
        self.assertEqual(len(unique_buckets), 8)  # 默认 8 个初始桶
        # 确认 Phase 3 发出 desc（sort_asc=False）调用
        desc_calls = [c for c in conn.call_log if c[2] is False]
        self.assertGreater(len(desc_calls), 0)

    def test_saturated_bucket_triggers_bisection(self):
        """某桶触顶时应被二分，二分后子桶不再触顶则停止。"""

        # Phase 1 asc：返回触顶响应（total=20000）
        asc_total = 20000
        asc_pool = _make_quotes(10000, prefix="A")

        # 构造：第 1 个桶 (0, 5e7) 触顶（total=9900），二分后两个子桶各 1000 条（不触顶）。
        # 其余桶均返回 500 条非触顶响应。
        SATURATED_BUCKET_KEY = (0.0, 5e7)
        bucket_state: Dict[Tuple, List[dict]] = {}

        def handler(q_dict, offset, sort_asc):
            mcap_range = _extract_marketcap_range(q_dict)
            if mcap_range is None:
                page = asc_pool[offset: offset + PAGE_SIZE]
                # Phase 3 desc 返回空，这里聚焦二分测试
                if not sort_asc:
                    return {"quotes": [], "total": 0}
                return {"quotes": page, "total": asc_total}

            low, high = mcap_range
            if (low, high) == SATURATED_BUCKET_KEY:
                # 饱和桶：分页能拉到 9900 条
                if (low, high) not in bucket_state:
                    bucket_state[(low, high)] = _make_quotes(9900, prefix="SAT")
                pool = bucket_state[(low, high)]
                page = pool[offset: offset + PAGE_SIZE]
                return {"quotes": page, "total": 9900}  # >= 9800 → 触顶
            # 其他桶：500 条非触顶
            if (low, high) not in bucket_state:
                bucket_state[(low, high)] = [
                    {"symbol": f"B{abs(hash((low, high))) % 1_000_000:06d}_{i:04d}"}
                    for i in range(500)
                ]
            pool = bucket_state[(low, high)]
            page = pool[offset: offset + PAGE_SIZE]
            return {"quotes": page, "total": 500}

        conn = ScriptedConnector(
            scripted_handler=handler,
            country_to_region={"United States": "us"},
            use_reverse_fallback=False,  # 本测试聚焦二分，关闭反向
        )

        df, got = conn.fetch_country_symbols("United States")

        # 至少有一次对 (0, mid) 的子区间查询（mid ≈ sqrt(1*5e7) ≈ 7071）
        child_calls = [
            c for c in conn.call_log
            if _extract_marketcap_range(c[0]) is not None
            and _extract_marketcap_range(c[0])[0] == 0.0
            and _extract_marketcap_range(c[0])[1] is not None
            and _extract_marketcap_range(c[0])[1] < 5e7
        ]
        self.assertGreater(
            len(child_calls), 0,
            "触顶桶应该被二分，但未检测到 (0, <5e7) 的子桶请求",
        )

    def test_use_partitioning_false_falls_back_to_legacy(self):
        """关闭分片开关时，完全走旧版单 region 查询流程。"""
        pool = _make_quotes(500, prefix="X")

        def handler(q_dict, offset, sort_asc):
            page = pool[offset: offset + PAGE_SIZE]
            return {"quotes": page, "total": len(pool)}

        conn = ScriptedConnector(
            scripted_handler=handler,
            country_to_region={"Japan": "jp"},
            use_partitioning=False,
        )

        df, got = conn.fetch_country_symbols("Japan")

        self.assertEqual(len(df), 500)
        self.assertEqual(got, 500)
        # 所有查询都是 sort_asc=True + 单 region，不应该出现任何市值桶查询
        for q_dict, _off, _asc in conn.call_log:
            self.assertIsNone(_extract_marketcap_range(q_dict))


if __name__ == "__main__":
    unittest.main(verbosity=2)
