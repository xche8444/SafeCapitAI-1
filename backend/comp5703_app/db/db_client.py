from __future__ import annotations

from contextlib import contextmanager
from typing import Generator, Optional

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from .session import DATABASE_URL, SessionLocal, engine


class M4DatabaseClient:
    """Lightweight helper for DB access with a transactional context."""

    def __init__(self, *, session_factory: Optional[sessionmaker] = None) -> None:
        self._session_factory = session_factory or SessionLocal
        session_bind = getattr(self._session_factory, "bind", None)
        if session_bind is None and hasattr(self._session_factory, "kw"):
            session_bind = self._session_factory.kw.get("bind")
        self._engine = session_bind or engine

    @property
    def engine(self):
        return self._engine

    def ping(self) -> bool:
        """Return True if a simple SELECT 1 succeeds."""
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except SQLAlchemyError:
            return False

    @contextmanager
    def session_scope(self) -> Generator[Session, None, None]:
        """Yield a transactional session; rollback on error."""
        session: Session = self._session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get_session(self) -> Session:
        """Convenience getter without context manager."""
        return self._session_factory()
