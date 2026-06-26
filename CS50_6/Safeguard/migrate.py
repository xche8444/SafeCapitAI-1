import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()
url = os.environ.get("DATABASE_URL")
conn = psycopg2.connect(url)
conn.autocommit = True
cur = conn.cursor()
cur.execute("""
ALTER TABLE detected_patterns
  ADD COLUMN IF NOT EXISTS base_score        FLOAT,
  ADD COLUMN IF NOT EXISTS model_confidence  FLOAT,
  ADD COLUMN IF NOT EXISTS boost_model       VARCHAR(50);
""")
print("Migration done!")
