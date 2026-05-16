# 2026-03-30 docker rebuild + image reuse

## Summary

- Added a one-command Docker rebuild script for prod/dev flows.
- Changed `db-init` to reuse the backend image instead of building its own image.
- Kept `data` separate because it carries the heavy AI + browser toolchain.

## Commands

```powershell
.\scripts\docker-rebuild.ps1
.\scripts\docker-rebuild.ps1 -Mode dev
.\scripts\docker-rebuild.ps1 -PruneDangling
.\scripts\docker-rebuild.ps1 -PruneUnused
```

## Space notes

- `protfolio2-db-init` is now obsolete and can be removed once unused images are pruned.
- Old `cs48-1_capstone-*` images are not used by the current stack and are removable if you no longer need them.
