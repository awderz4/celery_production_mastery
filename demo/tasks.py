import time
import logging
from celery import shared_task

logger = logging.getLogger(__name__)

@shared_task(bind=True)
def process_data_basic(self, data_id: int):
    """
    A basic task simulating work, allowing us to trace it in Redis.
    """
    logger.info(f"Starting task {self.request.id} for data_id {data_id}")
    time.sleep(2)  # Simulate some processing time
    logger.info(f"Completed task {self.request.id} for data_id {data_id}")
    return {"data_id": data_id, "status": "processed"}
