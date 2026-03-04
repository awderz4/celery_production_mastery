import time
import logging
from celery import shared_task

logger = logging.getLogger(__name__)

@shared_task(bind=True)
def hourly_report_generator(self, user_id: int):
    """
    Simulates a generated scheduled report for a user.
    """
    logger.info(f"📊 [user={user_id}] Generating scheduled report...")
    time.sleep(1)
    logger.info(f"📊 [user={user_id}] Report generated successfully!")
    return {"status": "success", "user_id": user_id}

@shared_task(bind=True)
def heartbeat_task(self):
    """
    Runs extremely frequently to prove Beat is working.
    """
    logger.info("❤️  Beat heartbeat...")
    return {"status": "alive"}
