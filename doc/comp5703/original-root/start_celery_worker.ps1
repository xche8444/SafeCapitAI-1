# Celery Worker启动脚本 (Windows PowerShell)

# 激活虚拟环境
& "$PSScriptRoot\.venv\Scripts\Activate.ps1"

cd backend

Write-Host "🚀 启动Celery Worker..." -ForegroundColor Green

# 启动Celery worker
# -A: 指定Celery应用
# -l: 日志级别 (info/debug/warning)
# -c: 并发进程数（CPU数量）
# -Q: 队列名称（可选）

celery -A app.celery_config worker -l info -c 4

Write-Host "❌ Celery Worker已停止" -ForegroundColor Yellow
