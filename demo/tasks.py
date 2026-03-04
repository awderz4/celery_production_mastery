import time
import logging
from celery import shared_task
from django.db import IntegrityError
from .models import ProcessedInvoice
from celery_once import QueueOnce

logger = logging.getLogger(__name__)

@shared_task(bind=True, acks_late=True, reject_on_worker_lost=True)
def process_invoice(self, invoice_id: str):
    logger.info(f"Processing invoice {invoice_id}")
    # Using get_or_create provides atomic UPSERT-like behavior
    obj, created = ProcessedInvoice.objects.get_or_create(
        invoice_id=invoice_id,
        defaults={'status': 'processing'}
    )
    if not created:
        logger.warning(f'Invoice {invoice_id} already processed. Skipping duplicate execution.')
        return {'status': 'skipped', 'reason': 'already_processed'}
    
    try:
        time.sleep(5)  # Simulate DB-heavy or API work
        obj.status = 'done'
        obj.save(update_fields=['status'])
        logger.info(f"Invoice {invoice_id} finished")
        return {"invoice_id": invoice_id, "status": "done"}
    except Exception:
        # If we failed mid-processing, remove the lock row so it can be retried safely
        obj.delete()
        raise

@shared_task(base=QueueOnce, once={'graceful': True, 'timeout': 3600})
def sync_user_data(user_id: int):
    """
    Guaranteed: only 1 instance per user_id runs at a time.
    If queued multiple times, duplicates are safely discarded without error if graceful=True
    """
    logger.info(f"Syncing user {user_id}")
    time.sleep(10)
    logger.info(f"Done syncing user {user_id}")
    return {"user_id": user_id, "status": "synced"}
