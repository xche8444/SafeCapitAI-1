"""
pipeline/boost/storage.py — model I/O (joblib pkl + in-process cache).
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "../.."))  # pipeline/boost/ → Safeguard/
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# ── Model directory setup ─────────────────────────────────────────
MODELS_DIR = os.path.join(_ROOT, "models")
os.makedirs(MODELS_DIR, exist_ok=True)

for _iv in ("1h", "1d", "1wk"):
    os.makedirs(os.path.join(MODELS_DIR, _iv), exist_ok=True)


def get_models_dir(interval: str = "1h") -> str:
    """Return models/{interval}/ directory, creating it if needed."""
    path = os.path.join(MODELS_DIR, interval)
    os.makedirs(path, exist_ok=True)
    return path


# ── In-process cache ──────────────────────────────────────────────
_entry_cache: dict = {}   # "{interval}/{key}" → {model, scaler, model_name, feature_cols, f1}


def _save_entry(
    key: str,
    model,
    scaler,
    model_name: str,
    feature_cols: list,
    f1: float = 0.0,
    interval: str = "1h",
) -> str:
    """Persist model + metadata to models/{interval}/{key}.pkl."""
    import joblib
    path = os.path.join(get_models_dir(interval), f"{key}.pkl")
    joblib.dump(
        {"model": model, "scaler": scaler, "model_name": model_name,
         "feature_cols": feature_cols, "f1": f1},
        path,
    )
    _entry_cache[f"{interval}/{key}"] = {
        "model": model, "scaler": scaler, "model_name": model_name,
        "feature_cols": feature_cols, "f1": f1,
    }
    return path


def _load_entry(key: str, interval: str = "1h") -> dict | None:
    """Load and cache a model entry; returns None if not found."""
    cache_key = f"{interval}/{key}"
    if cache_key in _entry_cache:
        return _entry_cache[cache_key]
    path = os.path.join(get_models_dir(interval), f"{key}.pkl")
    if not os.path.exists(path):
        return None
    try:
        import joblib
        entry = joblib.load(path)
        _entry_cache[cache_key] = entry
        return entry
    except Exception as e:
        print(f"[boost/storage] load failed {path}: {e}")
        return None


def get_model_f1(key: str, interval: str = "1h") -> float:
    """Return stored training F1 for key; 0.0 if model not found."""
    entry = _load_entry(key, interval)
    return float(entry.get("f1", 0.0)) if entry else 0.0


def model_key_exists(key: str, interval: str = "1h") -> bool:
    return os.path.exists(os.path.join(get_models_dir(interval), f"{key}.pkl"))
