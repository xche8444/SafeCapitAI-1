"""
M3 Event System - Redis-based event publishing and handling
用于M1/M2数据更新后自动触发M4分析
"""

import json
import logging
import os
from pathlib import Path
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=True)

from comp5703_app.celery_config import celery_app
from redis import Redis

logger = logging.getLogger(__name__)

# Redis connection for event pub/sub
redis_client = Redis.from_url(
    os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    decode_responses=True,
)


class EventType(str, Enum):
    """定义M3事件类型"""
    
    # M2数据更新事件
    M2_DATA_UPDATED = "m2_data_updated"  # 某个国家的M2数据已更新
    M2_BATCH_COMPLETED = "m2_batch_completed"  # 全部M2数据更新完成
    
    # M1数据更新事件（可选）
    M1_DATA_COLLECTED = "m1_data_collected"  # M1完成某国数据收集


class DataUpdateEvent:
    """数据更新事件对象"""
    
    def __init__(
        self,
        event_type: EventType,
        country: Optional[str] = None,
        countries: Optional[list] = None,
        timestamp: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """
        初始化事件
        
        Args:
            event_type: 事件类型
            country: 单个国家代码 (e.g., "australia")
            countries: 多个国家列表
            timestamp: 事件时间戳（默认为当前时间）
            metadata: 额外元数据
        """
        self.event_type = event_type
        self.country = country
        self.countries = countries or []
        self.timestamp = timestamp or datetime.utcnow().isoformat()
        self.metadata = metadata or {}
        
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典用于序列化"""
        return {
            "event_type": self.event_type.value,
            "country": self.country,
            "countries": self.countries,
            "timestamp": self.timestamp,
            "metadata": self.metadata,
        }
    
    def to_json(self) -> str:
        """转换为JSON字符串"""
        return json.dumps(self.to_dict())
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DataUpdateEvent":
        """从字典创建事件对象"""
        return cls(
            event_type=EventType(data["event_type"]),
            country=data.get("country"),
            countries=data.get("countries", []),
            timestamp=data.get("timestamp"),
            metadata=data.get("metadata", {}),
        )


class EventPublisher:
    """事件发布者 - 由M1/M2服务调用"""
    
    REDIS_CHANNEL = "m3_events"  # Redis Pub/Sub频道
    REDIS_STREAM = "m3_event_stream"  # Redis Stream（用于持久化）
    
    @staticmethod
    def publish_m2_update(country: str, metadata: Optional[Dict] = None) -> None:
        """
        发布M2数据更新事件
        
        Args:
            country: 国家代码 (e.g., "australia")
            metadata: 额外信息（如更新的公司数、新增行数等）
        """
        event = DataUpdateEvent(
            event_type=EventType.M2_DATA_UPDATED,
            country=country,
            metadata=metadata or {},
        )
        EventPublisher._publish_event(event)
        logger.info(f"Published M2 update event for {country}")
    
    @staticmethod
    def publish_m2_batch_completed(countries: list, metadata: Optional[Dict] = None) -> None:
        """
        发布M2批量更新完成事件
        
        Args:
            countries: 更新的国家列表
            metadata: 额外信息
        """
        event = DataUpdateEvent(
            event_type=EventType.M2_BATCH_COMPLETED,
            countries=countries,
            metadata=metadata or {},
        )
        EventPublisher._publish_event(event)
        logger.info(f"Published M2 batch completed event for {len(countries)} countries")
    
    @staticmethod
    def _publish_event(event: DataUpdateEvent) -> None:
        """
        内部方法：发布事件到Redis
        同时发布到Pub/Sub（实时）和Stream（持久化）
        
        Args:
            event: 要发布的事件对象
        """
        try:
            event_json = event.to_json()
            
            # 1. 发布到Pub/Sub频道（实时，消费者应立即处理）
            redis_client.publish(EventPublisher.REDIS_CHANNEL, event_json)
            
            # 2. 添加到Stream中（持久化，便于重放）
            redis_client.xadd(
                EventPublisher.REDIS_STREAM,
                {"data": event_json},
                maxlen=1000,  # 保留最近1000条事件
            )
            
            logger.debug(f"Event published: {event.event_type.value} at {event.timestamp}")
        except Exception as e:
            logger.error(f"Failed to publish event: {e}")
            raise


class EventConsumer:
    """事件消费者 - M3服务的核心"""
    
    def __init__(self):
        self.pubsub = redis_client.pubsub()
    
    def start_listening(self) -> None:
        """
        启动事件监听循环（阻塞）
        通常在后台Celery任务或独立线程中运行
        """
        self.pubsub.subscribe(EventPublisher.REDIS_CHANNEL)
        logger.info("Event consumer started, listening to M3 events...")
        
        try:
            for message in self.pubsub.listen():
                if message["type"] == "message":
                    self._handle_event(message["data"])
        except KeyboardInterrupt:
            logger.info("Event consumer stopped")
        finally:
            self.pubsub.close()
    
    @staticmethod
    def _handle_event(event_json: str) -> None:
        """
        处理接收到的事件
        
        Args:
            event_json: 事件JSON字符串
        """
        try:
            event_data = json.loads(event_json)
            event = DataUpdateEvent.from_dict(event_data)
            
            logger.info(f"Handling event: {event.event_type.value}")
            
            if event.event_type == EventType.M2_DATA_UPDATED:
                # 某国M2数据更新 → 触发该国的M4分析
                EventConsumer._trigger_country_analysis(event.country, metadata=event.metadata)
            
            elif event.event_type == EventType.M2_BATCH_COMPLETED:
                # 全部M2数据更新完成 → 并行分析所有国家
                EventConsumer._trigger_all_countries_analysis(event.countries, metadata=event.metadata)
        
        except json.JSONDecodeError:
            logger.error(f"Failed to decode event JSON: {event_json}")
        except Exception as e:
            logger.error(f"Error handling event: {e}")
    
    @staticmethod
    def _trigger_country_analysis(country: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """
        触发单个国家的M4分析
        
        Args:
            country: 国家代码
        """
        try:
            # 导入后避免循环导入
            from comp5703_app.orchestration import batch_analyze_country
            
            # 分发Celery任务
            metadata = metadata or {}
            task = batch_analyze_country.delay(
                country,
                metadata.get("fiscal_years"),
            )
            logger.info(
                f"Triggered M4 analysis for {country}, task_id: {task.id}"
            )
        except Exception as e:
            logger.error(f"Failed to trigger analysis for {country}: {e}")
    
    @staticmethod
    def _trigger_all_countries_analysis(countries: list, metadata: Optional[Dict[str, Any]] = None) -> None:
        """
        触发所有国家的并行M4分析
        
        Args:
            countries: 国家列表
        """
        try:
            # 导入后避免循环导入
            from comp5703_app.orchestration import trigger_all_countries_analysis
            
            # 分发Celery任务
            metadata = metadata or {}
            task = trigger_all_countries_analysis.delay(
                countries,
                metadata.get("fiscal_years"),
            )
            logger.info(
                f"Triggered M4 analysis for {len(countries)} countries, task_id: {task.id}"
            )
        except Exception as e:
            logger.error(f"Failed to trigger all countries analysis: {e}")


# Celery任务：启动事件监听（在后台持续运行）
@celery_app.task(name="m3.start_event_listener")
def start_event_listener() -> None:
    """
    在Celery Worker中启动事件监听器
    这个任务会长期运行，监听Redis事件
    """
    consumer = EventConsumer()
    consumer.start_listening()
