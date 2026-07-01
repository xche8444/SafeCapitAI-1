"""
Safeguard backend — Flask application entry point.
Registers route blueprints and serves API only.

Run with `python app.py`.
"""
import os
import sys

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

_SAFEGUARD_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _SAFEGUARD_DIR not in sys.path:
    sys.path.insert(0, _SAFEGUARD_DIR)

from flask import Flask  # noqa: E402
from flask import jsonify  # noqa: E402
from flask_cors import CORS  # noqa: E402

from routes.patterns import patterns_bp      # noqa: E402
from routes.market import market_bp          # noqa: E402
from routes.social import social_bp          # noqa: E402
from routes.commentary import commentary_bp  # noqa: E402
from routes.deep_report import deep_report_bp  # noqa: E402
from routes.fundamentals import fundamentals_bp  # noqa: E402
from routes.billing import billing_bp  # noqa: E402
from routes.auth import auth_bp  # noqa: E402
from routes.ensemble import ensemble_bp  # noqa: E402
from routes.agent import agent_bp  # noqa: E402
from job_schema import ensure_analysis_jobs_table, cleanup_stale_jobs  # noqa: E402
from db.migrate_multitimeframe_trend_dependencies import run as ensure_multitimeframe_trend_schema  # noqa: E402

ensure_multitimeframe_trend_schema()
ensure_analysis_jobs_table()
try:
    _cleared = cleanup_stale_jobs()
    if _cleared:
        import logging
        logging.getLogger("startup.cleanup").info("cleared %s stale pending jobs", _cleared)
except Exception:
    import logging
    logging.getLogger("startup.cleanup").exception("stale job cleanup failed")


def _kick_off_bulk_refresh() -> None:
    """Trigger data refresh on app boot, controlled by SAFEGUARD_BULK_REFRESH_MODE.

    Modes:
      async — daemon thread, non-blocking (default; preserves prior behavior)
      off   — skip entirely (fast cold start; the scheduler still refreshes news every 3h)
      sync  — run inline before serving (CI / cold-start verification)

    Pulls last ~3 days of news + reddit + stocktwits for all tickers; all
    sources dedup on insert, so re-running is safe.

    Skipped when SAFEGUARD_DISABLE_STARTUP_REFRESH is truthy (tests/CI, kept for
    backward compat) or under the werkzeug reloader's watcher parent.
    """
    import logging
    import os
    import threading

    log = logging.getLogger("startup.bulk_refresh")

    if os.getenv("SAFEGUARD_DISABLE_STARTUP_REFRESH", "").lower() in ("1", "true", "yes"):
        log.info("startup bulk_refresh skipped (SAFEGUARD_DISABLE_STARTUP_REFRESH set)")
        return

    # Flask debug reloader runs this file twice: once in the watcher parent,
    # once in the child that actually serves requests. Only run in the child.
    if os.getenv("WERKZEUG_RUN_MAIN") == "false":
        return

    mode = os.getenv("SAFEGUARD_BULK_REFRESH_MODE", "async").strip().lower()
    if mode == "off":
        log.info("startup bulk_refresh skipped (mode=off)")
        return

    def _run() -> None:
        try:
            from news_analysis.bulk_refresh import bulk_refresh
            log.info("startup bulk_refresh dispatched (mode=%s)", mode)
            summary = bulk_refresh(days_back=3)
            log.info("startup bulk_refresh finished in %ss", summary.get("elapsed_seconds"))
        except Exception as exc:
            log.exception("startup bulk_refresh failed: %s", exc)

    if mode == "sync":
        _run()
    else:  # "async" (default)
        threading.Thread(target=_run, name="startup-bulk-refresh", daemon=True).start()


def _kick_off_model_preload() -> None:
    """Warm the ensemble model cache in the background so the first detection
    request isn't slowed by 1-2s of pkl parsing.

    Loads the 1h/1d/1wk ensembles (context + fundamentals + meta pkls) into the
    predict._ensembles singleton in a daemon thread; Flask starts serving
    immediately. Skipped via SAFEGUARD_DISABLE_MODEL_PRELOAD.
    """
    import logging
    import os
    import threading

    log = logging.getLogger("startup.model_preload")

    if os.getenv("SAFEGUARD_DISABLE_MODEL_PRELOAD", "").lower() in ("1", "true", "yes"):
        return
    if os.getenv("WERKZEUG_RUN_MAIN") == "false":
        return

    def _run() -> None:
        try:
            from ensemble_model.predict import _get_ensemble
            for itv in ("1h", "1d", "1wk"):
                _get_ensemble(itv)
            log.info("ensemble model preload finished")
        except Exception as exc:
            log.exception("model preload failed: %s", exc)

    threading.Thread(target=_run, name="model-preload", daemon=True).start()


def _kick_off_pipeline_scheduler() -> None:
    """Start the background pipeline scheduler (restored from commit a9cb599).

    Periodically runs the full fetch→detect→score→write pipeline for all
    tickers, on three timeframes:
      - 1h  : every hour at :05
      - 1d  : daily 21:15 UTC (after US market close)
      - 1wk : Fridays 22:00 UTC
    Also refreshes news/reddit/stocktwits every 3 hours.

    Skipped when SAFEGUARD_DISABLE_SCHEDULER is truthy (tests/CI). The original
    inline scheduler was removed by an unrelated merge (f4b2825); this restores
    it and adds the 1d/1wk timeframes that did not exist back then.
    """
    import logging
    import os

    log = logging.getLogger("startup.scheduler")

    if os.getenv("SAFEGUARD_DISABLE_SCHEDULER", "").lower() in ("1", "true", "yes"):
        log.info("pipeline scheduler skipped (SAFEGUARD_DISABLE_SCHEDULER set)")
        return

    # Under the werkzeug reloader's watcher parent, skip (only run in the child
    # that serves requests). With use_reloader=False this var is unset → runs.
    if os.getenv("WERKZEUG_RUN_MAIN") == "false":
        return

    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from pipeline.scheduler import run_30m, run_1h, run_1d, run_1wk

        def _refresh_news() -> None:
            try:
                from news_analysis.bulk_refresh import bulk_refresh
                bulk_refresh(days_back=3)
            except Exception as exc:
                log.exception("scheduled bulk_refresh failed: %s", exc)

        def _cleanup_charts() -> None:
            try:
                from detection_tasks import cleanup_old_charts
                removed = cleanup_old_charts(max_age_days=30)
                log.info("daily chart cleanup removed %s PNGs older than 30d", removed)
            except Exception as exc:
                log.exception("scheduled chart cleanup failed: %s", exc)

        sched = BackgroundScheduler(daemon=True, timezone="UTC")
        sched.add_job(run_30m, "date", id="pipeline_30m_startup", max_instances=1)
        sched.add_job(run_30m, "cron", minute="*/30", id="pipeline_30m", max_instances=1, coalesce=True)
        sched.add_job(run_1h, "cron", minute=5, id="pipeline_1h", max_instances=1, coalesce=True)
        sched.add_job(run_1d, "cron", hour=21, minute=15, id="pipeline_1d", max_instances=1, coalesce=True)
        sched.add_job(run_1wk, "cron", day_of_week="fri", hour=22, minute=0, id="pipeline_1wk", max_instances=1, coalesce=True)
        sched.add_job(_refresh_news, "interval", hours=3, id="news_refresh", max_instances=1, coalesce=True)
        sched.add_job(_cleanup_charts, "cron", hour=3, minute=30, id="charts_cleanup", max_instances=1, coalesce=True)
        sched.start()
        log.info("pipeline scheduler started (30m@*/30, 1h@:05, 1d@21:15, 1wk@Fri22:00, news@3h, charts_cleanup@03:30)")
    except Exception as exc:
        log.exception("failed to start pipeline scheduler: %s", exc)


_kick_off_bulk_refresh()
_kick_off_pipeline_scheduler()
_kick_off_model_preload()

app = Flask(__name__)
CORS(app)

app.register_blueprint(auth_bp)
app.register_blueprint(patterns_bp)
app.register_blueprint(market_bp)
app.register_blueprint(social_bp)
app.register_blueprint(commentary_bp)
app.register_blueprint(deep_report_bp)
app.register_blueprint(fundamentals_bp)
app.register_blueprint(billing_bp)
app.register_blueprint(ensemble_bp)
app.register_blueprint(agent_bp)


@app.route("/")
def home():
    return "HOME OK"


@app.errorhandler(PermissionError)
def auth_error(error):
    return jsonify({"error": "auth_required", "message": str(error)}), 401


if __name__ == "__main__":
    app.run(host="0.0.0.0", debug=True, port=5001, use_reloader=False)
