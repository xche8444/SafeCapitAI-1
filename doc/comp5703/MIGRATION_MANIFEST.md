# COMP5703 Migration Manifest

This SafeCapitAI repository now contains the COMP5703 page, backend API code, frontend source snapshot, static demo pages, data collection package, tests, and project documentation needed to keep the migrated feature available after deleting the original `COMP5703-26S1-CS49-1-main` folder.

## Full Project Snapshot

- `third_party/COMP5703-26S1-CS49-1-main/`
  - Full COMP5703 project source snapshot copied into SafeCapitAI.
  - Contains the original top-level config files, `backend/`, `frontend/`, `dataCollection/`, `docs/`, `mock/`, `futureImprovements/`, `nginx/`, and `tests/`.
  - Excludes local or sensitive/generated files: `.env`, `.venv`, `node_modules`, Python caches, pytest caches, and `.DS_Store`.
  - Ignored by `.dockerignore` so Docker builds do not accidentally package the archived project snapshot.

## Runtime Integration

- `frontend/src/pages/Analysis/FragilityMonitorPage.tsx`
  - SafeCapitAI route: `/analysis/fragility-monitor`

- `frontend/src/components/fragility-monitor/`
  - Runtime components used by the migrated page.

- `frontend/src/services/fragilityMonitorApi.ts`
  - Calls the copied COMP backend routes mounted under `/api`.

- `backend/comp5703_app/`
  - Copied from COMP `backend/app`.
  - Mounted by `backend/application/main.py`.

- `backend/comp5703_dataCollection/`
  - Copied from COMP `dataCollection`.

- `frontend/public/land-110m.json`
  - Static globe data used by the runtime page.

## Copied Reference Source

- `frontend/src/comp5703-original/`
  - Original COMP frontend source snapshot.

- `frontend/public/comp5703/`
  - Original COMP public assets, mock page, and future-improvement demos.

- `backend/comp5703_tests/`
  - Original COMP backend tests.

- `backend/comp5703_tests_root/`
  - Original COMP top-level tests.

- `doc/comp5703/`
  - Original COMP docs and copied project config/reference files.

## Notes

- The runtime page no longer depends on files outside `SafeCapitAI-1`.
- Historical notebooks and copied documents may still mention old local paths from the original project, but these are not runtime imports or file dependencies.
- Do not copy `.env`, `.venv`, `.DS_Store`, or generated Python cache files from the old project.
