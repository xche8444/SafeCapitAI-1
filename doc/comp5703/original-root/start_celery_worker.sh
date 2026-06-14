#!/bin/bash
# Celery Worker启动脚本

# 激活虚拟环境
source .venv/Scripts/activate

# 启动Celery worker
# -A: 指定Celery应用
# -l: 日志级别
# -c: 并发进程数（根据CPU调整）
# -Q: 队列名称（可指定特定队列）

cd backend

echo "🚀 启动Celery Worker..."
celery -A app.celery_config worker -l info -c 4

# 可选：中断处理，优雅关闭
# Ctrl+C 触发 SIGTERM，Celery会等待当前任务完成
