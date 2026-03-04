import time
import logging
from celery import shared_task

logger = logging.getLogger(__name__)

@shared_task(bind=True)
def send_email(self, email_address: str):
    """
    Lightweight, fast task.
    In a real app, this sends an email via an external API.
    """
    logger.info(f"📧 Sending email to {email_address}...")
    time.sleep(0.5)  # Fast task
    logger.info(f"📧 Email sent to {email_address}!")
    return {"status": "sent", "to": email_address}

@shared_task(bind=True)
def process_csv(self, file_id: int):
    """
    Heavy, CPU-bound task.
    In a real app, this parses a 100MB CSV file.
    """
    logger.info(f"💾 Abstracting 100MB CSV {file_id}...")
    for i in range(10):
        time.sleep(2)  # Takes 20 seconds total
        logger.info(f"💾 CSV {file_id} - {i*10}% parsed")
    logger.info(f"💾 CSV {file_id} parsing complete.")
    return {"status": "parsed", "file_id": file_id}
