from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "dermahub",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="America/Sao_Paulo",
    enable_utc=True,
    # Auto-discover tasks
    imports=["app.workers.message_worker"],
)

# Beat schedule — runs every 5 minutes between 8h-21h (horario comercial)
celery_app.conf.beat_schedule = {
    "send-due-messages-every-5min": {
        "task": "workers.send_due_messages",
        "schedule": 300.0,  # 5 minutes
    },
}
