#!/usr/bin/env python
"""
M3事件监听器启动脚本
在后台持续监听Redis事件并触发M4分析

用法:
    python start_event_listener.py
    
从项目根目录运行:
    python backend/app/orchestration/start_event_listener.py
"""

import sys
import logging
from pathlib import Path

# 添加backend目录到Python路径
current_dir = Path(__file__).parent
backend_path = current_dir.parent.parent.parent / "backend"
if backend_path.exists():
    sys.path.insert(0, str(backend_path))
else:
    # 如果从根目录运行
    sys.path.insert(0, str(Path(__file__).parent.parent.parent / "backend"))

from comp5703_app.orchestration.events import EventConsumer

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger(__name__)


def main():
    """启动事件监听器"""
    logger.info("=" * 60)
    logger.info("M3 Event Listener Started")
    logger.info("=" * 60)
    logger.info("Listening for M2 data update events from Redis...")
    logger.info("Press Ctrl+C to stop")
    logger.info("=" * 60)
    
    try:
        consumer = EventConsumer()
        consumer.start_listening()
    except KeyboardInterrupt:
        logger.info("\nEvent listener stopped by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Fatal error in event listener: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
