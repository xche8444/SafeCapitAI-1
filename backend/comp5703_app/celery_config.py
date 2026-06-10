"""Celery配置和初始化"""
import os
from celery import Celery
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# 获取Redis连接字符串（默认本地Redis）
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# 创建Celery应用
celery_app = Celery(
    "safeguard",
    broker=REDIS_URL,
    backend=REDIS_URL,
)

# 配置
celery_app.conf.update(
    # 任务配置
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    
    # 任务超时（30分钟）
    task_soft_time_limit=1800,
    task_time_limit=1900,
    
    # 重试配置
    task_autoretry_for=(Exception,),
    task_max_retries=3,
    
    # 结果存储
    result_expires=3600,  # 1小时后删除结果
    
    # Worker配置
    worker_prefetch_multiplier=4,
    worker_max_tasks_per_child=1000,
)

# 任务路由（可选）
celery_app.conf.task_routes = {
    "app.orchestration.tasks.analyze_company_year": {"queue": "analysis"},
    "app.orchestration.tasks.batch_analyze_country": {"queue": "batch"},
}

if __name__ == "__main__":
    celery_app.start()
