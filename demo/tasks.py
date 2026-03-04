import time
import logging
from celery import shared_task

logger = logging.getLogger(__name__)

@shared_task(bind=True)
def stuck_task(self):
    """
    Simulates a task that hangs indefinitely.
    In production, this happens if you call a 3rd party API without a `timeout=` argument.
    """
    logger.info("Executing 3rd party API call... (Oops, didn't specify a timeout!)")
    
    # We sleep for an hour to simulate a hanging socket
    for i in range(3600):
        time.sleep(1)
        if i % 10 == 0:
            logger.info("...still waiting on the API...")
            
    return {"status": "done"}
