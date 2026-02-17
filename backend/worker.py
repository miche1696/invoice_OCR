from __future__ import annotations

from rq import Worker

from app.queue import QUEUE_NAME, get_redis


def run_worker() -> None:
    redis_conn = get_redis()
    worker = Worker([QUEUE_NAME], connection=redis_conn)
    worker.work(with_scheduler=False)


if __name__ == "__main__":
    run_worker()
