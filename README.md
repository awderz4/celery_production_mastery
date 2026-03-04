# Module 3: Idempotency & At-Least-Once Delivery

## 🎯 Learning Objective
Understand the myth of "exactly-once" delivery, accept the reality of "at-least-once" delivery, and implement patterns that make safe duplicate execution via Idempotency.

## 📊 Theory Slides Content
- **Exactly-Once vs At-Least-Once**: Network partitions mean you can never reliably prove a worker both finished a task *and* told the broker it finished. Systems guarantee "at-least-once" delivery.
- **Why Duplicate Executions Happen**: Redis visibility timeout expiring on long tasks, worker OOMKilled before ACK, network blips, or manual retry storms.
- **Idempotency**: A property of operations where applying it once has the exact same effect as applying it multiple times.
- **Database Unique Constraints**: The most reliable way to enforce idempotency is at the storage layer via Unique Constraints (`get_or_create`).
- **Distributed Locks**: For operations without a database (like third-party APIs), we use distributed locks like `celery-once` to prevent concurrent execution duplicates.

## 🧠 Deep Dive Instructor Notes
If you are processing payments, sending emails, or provisioning infrastructure, duplicate execution is disastrous. Because Celery guarantees at-least-once delivery (when using `acks_late=True`), tasks *will* be executed more than once eventually.
The standard pattern is to decouple the "lock" from the Celery system. Do not rely on Celery to remember it ran a task. Instead, assert uniqueness in the Database using atomic `UPDATE` or `INSERT` commands (`get_or_create` handles this smoothly because it relies on the DB engine's unique index locks). Alternatively, `celery-once` implements a Redis lock before running the function, rejecting the queue attempt if the lock key already exists.

## 💻 Code Implementation
**Path:** `demo/models.py`
```python
from django.db import models

class ProcessedInvoice(models.Model):
    invoice_id = models.CharField(max_length=64, unique=True)
    processed_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, default='pending')
```

**Path:** `demo/tasks.py`
```python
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
        obj.delete()
        raise
```

**Path:** `scripts/force_duplicate.py`
```python
import time

def force_duplicate_execution():
    from demo.tasks import process_invoice
    print("Enqueuing invoice processing tasks...")
    process_invoice.delay("INV-9999")
    print("Simulating a duplicate delivery event starting while task 1 is running...")
    process_invoice.delay("INV-9999")
    print("Both tasks fired. Check worker logs.")

if __name__ == "__main__":
    force_duplicate_execution()
```

## 🐳 Docker Commands to Run
```bash
# Migrate the DB for our new ProcessedInvoice model
make migrate

# Run the duplication script
docker-compose run web uv run python manage.py shell -c "from scripts.force_duplicate import force_duplicate_execution; force_duplicate_execution()"
```

## 🔬 Hands-On Lab Steps
1. Stop all workers: `make down`
2. Run database migrations: `make migrate`
3. Bring everything up: `make up`
4. Tail worker logs: `make logs`
5. Note how we simulate duplicate task execution in `scripts/force_duplicate.py`. If visibility timeout failed or the network dropped, the task gets re-queued and a second worker picks it up.
6. Run the script: `docker-compose run web uv run python manage.py shell -c "from scripts.force_duplicate import force_duplicate_execution; force_duplicate_execution()"`
7. Look at the logs. Worker 1 will pick up the first task. Worker 2 will pick up the second task and immediately log **"already processed. Skipping."** safely exiting.

## 🧪 At Least 3 Test Cases
1. **Regular Processing Test**: Ensuring an invoice is marked as 'done' after processing it once.
2. **Duplication Test**: Sending 5 identical `invoice_id` tasks at the exact same millisecond. Only exactly 1 should execute; 4 should skip due to DB constraint.
3. **QueueOnce Test**: Firing `sync_user_data.delay(42)` twice using `celery-once`. The second call won't even queue; the library itself prevents insertion to Redis.

## 💥 1 Failure Simulation Scenario
**Force Duplicate Execution**
We run `.delay()` twice inside the simulator script with the exact same variables while the first is sleeping. Both workers receive the task string. The first worker locks the database row via `get_or_create`. The second worker gets `created=False` and cleanly ignores the work, averting double-charging the customer!

## 📝 Expected Logs / Terminal Output
```text
[INFO/ForkPoolWorker-1] Processing invoice INV-9999
[INFO/ForkPoolWorker-2] Processing invoice INV-9999
[WARNING/ForkPoolWorker-2] Invoice INV-9999 already processed. Skipping duplicate execution.
[INFO/ForkPoolWorker-1] Invoice INV-9999 finished
```

## 🔍 Explanation of WHY behavior happens
When the `force_duplicate.py` script rapidly sends two identical tasks, both wait in the `celery` Redis list. Two separate prefork worker processes grab them sequentially. The first one hits the Postgres database, inserting the `invoice_id`. Because `invoice_id` has a `UNIQUE` constraint, when the second process hits the database immediately after, Postgres replies that the row already exists. The ORM's `get_or_create` catches this quietly and returns `created=False`.

## ⚠️ Production Risk Explanation
Every distributed architecture will occasionally send duplicate messages. Celery relies on Redis, and network switches drop packets. If your task hits a 3rd party Stripe API to charge a credit card and you never enforce idempotency... when the duplicate message arrives, you will charge the customer's credit card twice. Always assume every task will execute twice.

## 🛠️ Production-Grade Fix
1. Bind every financial/destructive task to a database uniqueness constraint check.
2. For APIs with no DB backing, use `celery-once` to rely on Redis's SETNX lock before task execution.

## ✅ Real-World Checklist
- [x] Every task has an implicit or explicit idempotency strategy.
- [x] Primary keys, UUIDs, or hashes mapped to task arguments are used as unique DB keys.
- [x] When a task aborts mid-execution, we release locks so it can retry safely.
