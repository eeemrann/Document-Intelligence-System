from celery import Celery

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery("document_intelligence", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_default_queue="document-processing",
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    result_expires=86400,
    broker_transport_options={"visibility_timeout": 3600},
)
