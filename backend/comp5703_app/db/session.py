from __future__ import annotations

import os
from typing import Any, Dict

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .models import Base as DBBase

try:
    # Preferred when repo root is on sys.path (current dataCollection scripts do this).
    from comp5703_dataCollection.models import Base as DataCollectionBase
except ModuleNotFoundError:  # pragma: no cover - optional module in this repo snapshot.
    DataCollectionBase = None

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is required. Configure it in the environment before starting the backend.")

engine_kwargs: Dict[str, Any] = {"future": True}
if DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    engine_kwargs["pool_size"] = 10
    engine_kwargs["max_overflow"] = 20
    engine_kwargs["pool_pre_ping"] = True

# 创建引擎 (PostgreSQL / SQLite for tests)
engine = create_engine(DATABASE_URL, **engine_kwargs)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def init_db() -> None:
    """创建所有数据库表"""
    DBBase.metadata.create_all(bind=engine)
    if DataCollectionBase is not None:
        DataCollectionBase.metadata.create_all(bind=engine)
