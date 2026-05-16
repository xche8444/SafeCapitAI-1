import asyncio
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from backend.application.services.stock_snapshots import refresh_stock_snapshots


async def main() -> None:
    result = await refresh_stock_snapshots(force=False)
    refresh = result.get("refresh") or {}
    print(
        "Stock snapshot refresh finished:",
        {
            "success": result.get("success"),
            "count": result.get("count"),
            "status": refresh.get("status"),
            "reason": refresh.get("reason"),
            "latest_time": (result.get("snapshot_state") or {}).get("latest_time"),
        },
    )


if __name__ == "__main__":
    asyncio.run(main())
