from uuid import UUID

from celery import Celery
from celery.signals import worker_process_init

from app.config import settings
from app.db.session import engine
from app.notifications.dispatcher import dispatch, due_ids, fanout_once
from app.security.go_client import go

celery = Celery("blueraven", broker=settings().redis_url.get_secret_value())
celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_soft_time_limit=25,
    task_time_limit=30,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 120},
    beat_schedule={"dispatch-scan": {"task": "br.scan", "schedule": 5.0}},
    worker_hijack_root_logger=False,
)


@worker_process_init.connect
def reset_connections(**kwargs):
    # Do not inherit a parent process DB or network connection pool.
    engine.cache_clear()
    go.cache_clear()


@celery.task(name="br.deliver")
def deliver(job_id):
    return dispatch(UUID(job_id))


@celery.task(name="br.scan")
def scan():
    # Fanout survives broker outages because its state is persisted in PostgreSQL.
    for _ in range(5):
        if not fanout_once():
            break
    for job_id in due_ids():
        deliver.delay(str(job_id))
