import time
import logging
import os
import psycopg2
import schedule
from dotenv import load_dotenv

from news_pipeline import run_news_job

# ===== Load environment variables =====
load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

# ===== Log Configuration =====
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

# ===== Delete Old News =====
def delete_old_news():
    sql = """
        DELETE FROM news_cache
        WHERE published_at < NOW() - INTERVAL '60 days';
    """
    try:
        with psycopg2.connect(DATABASE_URL) as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                deleted = cur.rowcount
                conn.commit()
        logging.info(f"Deleted {deleted} old news")
    except Exception as e:
        logging.error(f"Delete failed: {e}")

# ===== Main Job =====
def job():
    logging.info("=== Start Scheduled Job ===")
    try:
        results = run_news_job()
        logging.info(f"Fetched rows: {len(results)}")
    except Exception as e:
        logging.error(f"Pipeline failed: {e}")

    delete_old_news()
    logging.info("=== Job Finished ===\n")


# ===== Set Fixed Times =====
schedule.every().day.at("00:00").do(job)  # Midnight
schedule.every().day.at("12:00").do(job)  # Noon

logging.info("Scheduler started. Waiting for scheduled times...")

# ===== Continuous Execution =====
while True:
    try:
        schedule.run_pending()
    except Exception as e:
        logging.error(f"Scheduler error: {e}")

    time.sleep(60)  # Check once per minute