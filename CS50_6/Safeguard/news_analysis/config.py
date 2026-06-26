# Safeguard/news_analysis/config.py

import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL_NEWS = os.getenv("DATABASE_URL_NEWS")
NEWS_API_KEY = os.getenv("NEWS_API_KEY")