import time
import random
import logging
from celery import shared_task

logger = logging.getLogger(__name__)

# Simulated external API that fails 80% of the time
def call_flaky_api():
    if random.random() < 0.8:
        raise ConnectionError("503 Service Unavailable")
    return {"status": "success"}

@shared_task(bind=True, default_retry_delay=0, max_retries=None)
def flaky_task_no_limits(self):
    """
    BAD PRACTICE: No max_retries, no backoff.
    Will hammer the API infinitely as fast as the worker can run it.
    """
    logger.info(f"Task {self.request.id} attempting API call...")
    try:
        call_flaky_api()
        logger.info(f"Task {self.request.id} succeeded!")
    except Exception as exc:
        logger.warning(f"Task {self.request.id} failed, retrying immediately!")
        # Retries with countdown=0 by default
        raise self.retry(exc=exc)

@shared_task(
    bind=True,
    max_retries=5,
    acks_late=True
)
def flaky_task_with_jitter(self):
    """
    GOOD PRACTICE: Exponential backoff + Jitter
    """
    logger.info(f"Task {self.request.id} attempting API call (Retry {self.request.retries})...")
    try:
        call_flaky_api()
        logger.info(f"Task {self.request.id} succeeded!")
    except Exception as exc:
        # Exponential backoff: 2s, 4s, 8s, 16s...
        base_delay = 2 ** self.request.retries
        # Jitter: Add up to 30% randomness to prevent thundering herd
        jitter = random.uniform(0, base_delay * 0.3)
        delay = int(base_delay + jitter)
        
        logger.warning(f"Task {self.request.id} failed. Retrying in {delay}s...")
        raise self.retry(exc=exc, countdown=delay)
