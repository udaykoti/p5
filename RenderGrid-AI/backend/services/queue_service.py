"""Redis task queue storing only integer task IDs with deduplication & rebuild helpers.

The SQLite database remains the single source of truth for all task metadata.
"""

from collections.abc import Iterable

from backend.config import get_settings
from backend.services.redis_client import get_redis_client


def _queue_key() -> str:
    return get_settings().redis_task_queue_key


def list_queue_task_ids(redis_client=None) -> list[int]:
    """Return current task IDs in the Redis queue in FIFO order."""
    client = redis_client or get_redis_client()
    raw_items = client.lrange(_queue_key(), 0, -1)
    result: list[int] = []
    for item in raw_items:
        try:
            result.append(int(item))
        except (TypeError, ValueError):
            continue
    return result


def enqueue_task_ids(task_ids: Iterable[int], redis_client=None) -> int:
    """Push task IDs onto the tail of the FCFS Redis queue."""
    values = [str(int(tid)) for tid in task_ids]
    if not values:
        return 0
    client = redis_client or get_redis_client()
    client.rpush(_queue_key(), *values)
    return len(values)


def enqueue_task_ids_unique(task_ids: Iterable[int], redis_client=None) -> int:
    """Idempotently enqueue task IDs, skipping any already present in Redis."""
    client = redis_client or get_redis_client()
    key = _queue_key()
    existing = set(str(tid) for tid in list_queue_task_ids(redis_client=client))
    to_push: list[str] = []
    seen_batch: set[str] = set()
    for tid in task_ids:
        token = str(int(tid))
        if token in existing or token in seen_batch:
            continue
        seen_batch.add(token)
        to_push.append(token)
    if not to_push:
        return 0
    client.rpush(key, *to_push)
    return len(to_push)


def remove_task_ids(task_ids: Iterable[int], redis_client=None) -> int:
    """Remove all occurrences of the given task IDs from the Redis queue."""
    client = redis_client or get_redis_client()
    key = _queue_key()
    removed = 0
    for tid in task_ids:
        removed += int(client.lrem(key, 0, str(int(tid))) or 0)
    return removed


def replace_queue_task_ids(task_ids: Iterable[int], redis_client=None) -> int:
    """Atomically replace the Redis queue with a deduplicated ordered list of task IDs."""
    client = redis_client or get_redis_client()
    key = _queue_key()
    unique_values: list[str] = []
    seen: set[str] = set()
    for tid in task_ids:
        token = str(int(tid))
        if token in seen:
            continue
        seen.add(token)
        unique_values.append(token)

    pipe = client.pipeline(transaction=True)
    pipe.delete(key)
    if unique_values:
        pipe.rpush(key, *unique_values)
    pipe.execute()
    return len(unique_values)


def pop_next_task_id(redis_client=None) -> int | None:
    """Atomically pop the oldest task ID from the head of the Redis queue."""
    client = redis_client or get_redis_client()
    raw = client.lpop(_queue_key())
    if raw is None:
        return None
    return int(raw)


def queue_length(redis_client=None) -> int:
    client = redis_client or get_redis_client()
    return int(client.llen(_queue_key()))
