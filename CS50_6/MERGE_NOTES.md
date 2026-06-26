# CS50_6 (Safeguard AI) — merged into SafeCapitAI-1

This folder is the former `week7/CS50_6` project, merged into the SafeCapitAI-1
repository as a **self-contained module**. It keeps its own Flask backend, React
frontend, and its own (Neon) database — it does **not** share code, framework, or
database with the surrounding SafeCapitAI-1 app (which is FastAPI + TimescaleDB).

Nothing in SafeCapitAI-1's existing code was modified. The only changes made
during the merge live entirely inside this `CS50_6/` folder.

## What changed during the merge

- The whole project was copied to `SafeCapitAI-1/CS50_6/`.
- **Frontend dev port moved 3000 → 3100** (`frontend/vite.config.ts`) so it does
  not clash with the SafeCapitAI-1 frontend, which already uses port 3000.
- The original project's nested `.git/` was not copied (these files are now
  tracked by the SafeCapitAI-1 repo).
- Generated/sample artifacts that are recreated at runtime were not copied:
  `Safeguard/data/charts/` (chart PNGs the backend regenerates) and
  `pattern_test_output/` (sample images). `frontend/node_modules/` was also not
  copied — run `npm install` to recreate it (see below).
- All source code, the trained ML models (`Safeguard/models/`), data snapshots,
  and the `Safeguard/.env` (DB + API keys) were copied intact.

## Ports — no conflicts with SafeCapitAI-1

| Service | SafeCapitAI-1 | CS50_6 (this module) |
|---|---|---|
| Backend | 8000 (FastAPI) | **5001** (Flask) |
| Frontend | 3000 (Vite) | **3100** (Vite) |
| DB | local TimescaleDB :5433 | Neon cloud (in `Safeguard/.env`) |

The CS50_6 frontend proxies `/api` → `http://localhost:5001`, so it talks only to
its own backend.

## How to run (locally, from inside this folder)

Backend (Terminal 1):

```bash
cd CS50_6/Safeguard
pip install -r requirements.txt
python backend/app.py        # serves http://localhost:5001
```

Faster cold start (skips the background scheduler / bulk refresh):

```bash
SAFEGUARD_DISABLE_SCHEDULER=1 SAFEGUARD_BULK_REFRESH_MODE=off python backend/app.py
```

Frontend (Terminal 2):

```bash
cd CS50_6/frontend
npm install
npm run dev                  # serves http://localhost:3100
```

Open http://localhost:3100 — the dashboard is at `/app`.

## Verification performed at merge time

- All 186 backend Python files byte-compile with no errors.
- `backend/app.py` resolves all paths from `__file__` and loads `../.env`, so the
  deeper location does not break anything.
- Frontend `npm install` + `npm run build` (`tsc -b && vite build`) completes
  successfully on the new port config.
