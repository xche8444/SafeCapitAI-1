# API Integration Guide / API 对接说明

This document explains how the current API layer should be used by frontend developers and by backend developers working on the delivery module.
本文说明当前 API 层应如何被前端开发和负责 delivery 模块的后端开发使用。

## Scope / 适用范围

This guide is intentionally limited to the API layer.
这份说明刻意只覆盖 API 层。

It focuses on:
重点覆盖：

- the frontend-facing endpoint contract  
  面向前端的接口合同
- how the delivery API is wired  
  delivery API 当前如何连接
- what belongs to the API owner  
  哪些属于 API owner 的范围
- how to test and use the API  
  如何测试和使用 API

It does not attempt to take ownership of:
它不试图覆盖或接管：

- database migration planning  
  数据库 migration 规划
- seed/data bootstrap ownership  
  seed / 数据初始化归属
- deployment / CI ownership  
  部署 / CI 归属

## Current Delivery API Structure / 当前 delivery API 结构

Current API read path:
当前 API 读取路径：

```txt
frontend -> routes -> dashboard_service -> cache -> db_repository
```

This is the important current change:
当前最重要的变化是：

- the API layer is no longer wired to `mock_repository.py`
- the API layer now reads through `db_repository.py`

也就是说：

- API 层已经不再走 `mock_repository.py`
- API 层现在已经切到 `db_repository.py`

## What Frontend Should Assume / 前端应该如何理解

Frontend should treat the following as stable:
前端应该把这些视为稳定合同：

- route paths  
  路由路径
- query parameter names  
  查询参数名
- response field names  
  响应字段名
- error response structure  
  错误响应结构

Recommended frontend usage:
推荐的前端使用方式：

- first page load -> `GET /api/dashboard/overview`
- filter change -> `GET /api/companies`
- market drawer -> `GET /api/markets/{market_id}` and `GET /api/markets/{market_id}/companies`
- detail card -> `GET /api/companies/{company_id}`
- AI explanation -> `GET /api/companies/{company_id}/insight`
- trend chart -> `GET /api/companies/{company_id}/history`
- balance sheet section -> `GET /api/companies/{company_id}/balance-sheet`

## What Backend API Owner Should Own / API 负责人应负责什么

The API owner should own:
API 负责人应负责：

- keeping `routes.py` stable  
  保持 `routes.py` 稳定
- keeping `schemas.py` aligned with frontend usage  
  保持 `schemas.py` 与前端使用一致
- keeping `dashboard_service.py` aligned with the chosen repository  
  保持 `dashboard_service.py` 与当前 repository 一致
- maintaining `db_repository.py` as the delivery read adapter  
  维护 `db_repository.py` 作为 delivery 读取适配层
- documenting request and response expectations  
  记录请求与响应约定
- validating API behaviour with API-layer tests  
  用 API 层测试验证接口行为

The API owner does not necessarily need to own:
API 负责人不一定需要负责：

- DB engine configuration  
  DB engine 配置
- table migration strategy  
  表结构 migration 策略
- seed script design  
  seed 脚本设计
- repository-wide CI ownership  
  仓库级 CI 归属

## Current Limitations / 当前限制

- the repository contract is now DB-backed, but the underlying data source is still a backend/data-layer concern  
  repository 合同现在已经是 DB-backed，但底层数据源仍然属于 backend/data 层问题
- M4 artifact persistence code exists, but the corresponding POST route is not enabled  
  M4 artifact 持久化代码已经存在，但对应 POST 路由还没启用
- cache is still an in-memory TTL cache  
  当前缓存仍然是内存 TTL cache

## Runtime Exposure Controls / 运行时暴露控制

The backend now supports basic environment-based exposure control for development versus broader-access environments.
后端现在支持基于环境的基础暴露控制，用来区分开发环境和更广泛访问环境。

Supported environment flags:
支持的环境变量：

- `APP_ENV`
  - defaults to `development`
  - default value 为 `development`
- `ENABLE_API_DOCS`
  - optional override for `/docs`, `/openapi.json`, and `/redoc`
  - 可选覆盖 `/docs`、`/openapi.json`、`/redoc` 的开启状态
- `EXPOSE_STARTUP_STATUS_DETAIL`
  - optional override for detailed `/api/startup-status` output
  - 可选覆盖 `/api/startup-status` 的详细输出

Current behaviour:
当前行为：

- in development-like environments, docs stay enabled and `/api/startup-status` returns the full warmup payload  
  在开发环境中，文档接口保持开启，`/api/startup-status` 返回完整 warmup 信息
- in production-like environments, docs are hidden and `/api/startup-status` only returns `state` and `ready`  
  在生产环境中，文档接口会隐藏，`/api/startup-status` 只返回 `state` 和 `ready`

Example:
示例：

```bash
APP_ENV=production
ENABLE_API_DOCS=false
EXPOSE_STARTUP_STATUS_DETAIL=false
```

## How To Test / 如何测试

Run API-layer tests:
运行 API 层测试：

```bash
python3 -m unittest backend.tests.test_api
```

These tests validate:
这些测试验证：

- health check
- market list
- overview contract
- company list
- company detail
- insight
- history
- balance sheet
- filters
- 404 error payload
- 422 validation payload

The tests are intentionally written at the API contract level and use patching, so they do not claim ownership of the database bootstrap path.
这些测试刻意只验证 API 合同，并通过 patch 方式运行，因此不越界去接管数据库初始化路径。

## Recommended Working Rule / 推荐工作原则

When coordinating with other backend owners, use this rule:
和其他后端负责人协作时，建议遵循这个原则：

```txt
API owner owns contract and read wiring; DB/data owner owns infrastructure and source-of-truth data setup.
```

中文可以理解为：

```txt
API 负责人负责接口合同和读取接线；数据库/数据负责人负责基础设施和真实数据来源。
```
