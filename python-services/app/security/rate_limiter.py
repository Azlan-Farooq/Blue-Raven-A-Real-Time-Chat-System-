import logging
from functools import lru_cache

from redis import Redis
from redis.exceptions import RedisError

from app.config import settings
from app.core.exceptions import ApiError, unavailable

SCRIPT = """local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return {n,redis.call('TTL',KEYS[1])}"""


@lru_cache
def redis_client():
    return Redis.from_url(settings().redis_url.get_secret_value(), socket_timeout=2, socket_connect_timeout=2)


def limit(subject, category):
    cfg = settings()
    maximum = {
        "read": cfg.read_limit,
        "search": cfg.search_limit,
        "export": cfg.export_limit,
        "mutation": cfg.mutation_limit,
    }[category]
    try:
        n, ttl = redis_client().eval(SCRIPT, 1, f"br:rate:{category}:{subject}")
    except RedisError as exc:
        raise unavailable() from exc
    if n > maximum:
        logging.getLogger(__name__).warning("rate_limit category=%s", category)
        raise ApiError(429, "rate_limited", "Too many requests", {"Retry-After": str(max(1, ttl))})
