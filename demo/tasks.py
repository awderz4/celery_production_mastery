import time
import logging
from celery import shared_task

logger = logging.getLogger(__name__)

@shared_task(bind=True, acks_late=True)
def short_task(self, task_id: int):
    logger.info(f"🟢 Starting SHORT task {task_id}")
    time.sleep(1)
    logger.info(f"🟢 Completed SHORT task {task_id}")
    return task_id

@shared_task(bind=True, acks_late=True)
def long_task(self, task_id: int):
    logger.info(f"🔴 Starting LONG task {task_id} (will take 60s)")
    for i in range(60):
        time.sleep(1)
        if i % 10 == 0:
            logger.info(f"🔴 LONG task {task_id} running... {i}s")
    logger.info(f"🔴 Completed LONG task {task_id}")
    return task_id
