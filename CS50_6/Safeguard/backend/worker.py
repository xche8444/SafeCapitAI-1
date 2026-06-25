import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../.env"))

from redis import Redis
from rq import Worker, Queue

redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
queue_name = os.getenv("DETECTION_QUEUE", "detection")

if __name__ == "__main__":
    conn = Redis.from_url(redis_url)
    q = Queue(queue_name, connection=conn)
    worker = Worker([q], connection=conn)
    worker.work()
