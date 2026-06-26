import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

def get_news_connection():
    database_url = os.getenv("DATABASE_URL_NEWS")
    if not database_url:
        raise ValueError("DATABASE_URL_NEWS is not set")
    return psycopg2.connect(database_url)