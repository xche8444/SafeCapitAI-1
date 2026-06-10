#!/usr/bin/env sh
set -eu

if [ -n "${DATABASE_URL:-}" ]; then
  echo "Waiting for database..."
  python - <<'PY'
import os
import sys
import time

from sqlalchemy import create_engine, text

database_url = os.environ["DATABASE_URL"]
deadline = time.time() + int(os.getenv("DB_WAIT_TIMEOUT", "60"))
last_error = None

while time.time() < deadline:
    try:
        engine = create_engine(database_url, pool_pre_ping=True)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        engine.dispose()
        print("Database is reachable.")
        break
    except Exception as exc:
        last_error = exc
        time.sleep(2)
else:
    print(f"Database did not become reachable: {last_error}", file=sys.stderr)
    sys.exit(1)
PY

  echo "Initializing database schema..."
  python - <<'PY'
from app.db.session import init_db

init_db()
print("Database schema initialization complete.")
PY
fi

exec "$@"
