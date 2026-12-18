"""Optional local infrastructure. No prompts, API keys, manuals or device IDs in audit records."""

import hashlib
import os
import logging

import pymysql
import redis

log = logging.getLogger("uvicorn.error")
cache = (
    redis.from_url(os.environ["REDIS_URL"], socket_timeout=0.4, socket_connect_timeout=0.4)
    if os.getenv("REDIS_URL")
    else None
)


def retrieve(manual, question):
    if cache is None:
        return manual.search(question)
    key = "cabin:v1:" + manual.version + ":" + hashlib.sha256(question.encode()).hexdigest()
    # Store only document offsets. Always reconstruct citations from the local corpus.
    try:
        raw = cache.get(key)
        if raw is not None:
            offsets = [int(x) for x in raw.split()]
            if len(offsets) <= 3 and all(0 <= i < len(manual.docs) for i in offsets):
                return [
                    {
                        "source": manual.docs[i].metadata["source"],
                        "text": manual.docs[i].page_content,
                    }
                    for i in offsets
                ]
    except (redis.RedisError, ValueError):
        log.warning("Redis unavailable, using local retrieval")
    hits = manual.search(question)
    offsets = {d.metadata["source"]: i for i, d in enumerate(manual.docs)}
    try:
        cache.setex(key, 600, " ".join(str(offsets[h["source"]]) for h in hits))
    except redis.RedisError:
        pass
    return hits


def audit(route, mode, count):
    if not os.getenv("MYSQL_HOST"):
        return
    try:
        with pymysql.connect(
            host=os.environ["MYSQL_HOST"],
            user="cabin",
            database="cabin",
            password=os.environ["MYSQL_PASSWORD"],
            connect_timeout=2,
            read_timeout=2,
            write_timeout=2,
            autocommit=True,
        ) as db:
            with db.cursor() as c:
                c.execute(
                    """CREATE TABLE IF NOT EXISTS events (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT, created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    route VARCHAR(32), mode VARCHAR(24), item_count INT)"""
                )
                c.execute(
                    "INSERT INTO events(route,mode,item_count) VALUES (%s,%s,%s)",
                    (route, mode, count),
                )
    except (pymysql.MySQLError, KeyError, RuntimeError):
        log.warning("MySQL audit unavailable")
