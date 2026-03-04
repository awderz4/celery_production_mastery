# Module 6: Queue Isolation & Routing

## 🎯 Learning Objective
Understand how to define multiple Celery queues, route different tasks to dedicated queues, and boot specialized workers to prevent "Queue Starvation."

## 📊 Theory Slides Content
- **The Single Queue Problem**: By default, Celery uses one queue named `celery`. If you have long CSV imports and fast password-reset emails in the same queue, an influx of CSVs will stall password resets for hours.
- **Queue Starvation**: When low-priority, high-duration tasks consume all worker connection pools, starving high-priority, low-duration tasks.
- **Queue Isolation Strategy**: Separate workloads by profile: CPU-bound (`imports`), IO-bound (`notifications`), and critical SLAs (`critical`).
- **Task Overrides**: When calling `.delay()`, you can force a queue: `task.apply_async(queue='critical')`.
- **Worker Segregation**: You must start separate worker processes passing the `-Q` flag to tell them which queue(s) to listen to.

## 🧠 Deep Dive Instructor Notes
Routing is done using the `CELERY_TASK_ROUTES` dict in Django settings. Do not rely on developers manually calling `.apply_async(queue='name')`. Set it transparently in the config so `send_email.delay()` always goes to the right place.
Also, the worker listening to `imports` needs different resource limits (e.g., lower concurrency due to high memory) compared to the worker listening to `notifications` (high concurrency, fast execution). Always tune the worker to the queue it serves.

## 💻 Code Implementation

**Path:** `core/settings.py` (Appended)
```python
from kombu import Queue, Exchange

CELERY_TASK_QUEUES = (
    Queue('default',       Exchange('direct'), routing_key='default'),
    Queue('notifications', Exchange('direct'), routing_key='notifications'),
    Queue('imports',       Exchange('direct'), routing_key='imports'),
)
CELERY_TASK_DEFAULT_QUEUE = 'default'

CELERY_TASK_ROUTES = {
    'demo.tasks.send_email':  {'queue': 'notifications'},
    'demo.tasks.process_csv': {'queue': 'imports'},
}
```

**Path:** `demo/tasks.py`
```python
import time
import logging
from celery import shared_task
logger = logging.getLogger(__name__)

@shared_task(bind=True)
def send_email(self, email_address: str):
    logger.info(f"📧 Sending email to {email_address}...")
    time.sleep(0.5) 
    logger.info(f"📧 Email sent to {email_address}!")
    return

@shared_task(bind=True)
def process_csv(self, file_id: int):
    logger.info(f"💾 Parsing 100MB CSV {file_id}...")
    time.sleep(20)
    logger.info(f"💾 CSV {file_id} parsing complete.")
    return
```

**Path:** `scripts/queue_flood.py`
```python
import time
def simulate_starvation():
    from demo.tasks import process_csv, send_email
    for i in range(10): process_csv.delay(i)
    time.sleep(5)
    for i in range(5): send_email.delay(f"user{i}@example.com")
```

## 🐳 Docker Commands to Run
```bash
# Bad System (1 Worker, listening to ALL queues)
docker compose run worker uv run celery -A core worker -c 2 -Q default,notifications,imports --loglevel=info

# Good System (Dedicated Workers)
# Terminal 1 (Imports)
docker compose run worker uv run celery -A core worker -c 1 -Q imports --loglevel=info

# Terminal 2 (Emails)
docker compose run worker uv run celery -A core worker -c 2 -Q notifications --loglevel=info
```

## 🔬 Hands-On Lab Steps
1. Bring the system up, but stop the default worker: `make up; docker compose stop worker`.
2. Start the "Bad System" worker (it listens to all queues but only has concurrency 2).
   `docker compose run worker uv run celery -A core worker -c 2 -Q default,notifications,imports --loglevel=info`
3. In a Django shell, run the flood script:
   `docker compose run web uv run python manage.py shell -c "from scripts.queue_flood import simulate_starvation; simulate_starvation()"`
4. **Observe Starvation:** The CSV tasks consume both worker slots. The email tasks arrive 5 seconds later but wait nearly 20+ seconds before they begin processing. A user waiting for a password reset is very unhappy!
5. Stop the bad worker.
6. Open Terminal A and start the dedicated `imports` worker (concurrency 1).
7. Open Terminal B and start the dedicated `notifications` worker (concurrency 2).
8. Re-run the flood script.
9. **Observe Isolation:** The CSV tasks queue up in Terminal A. 5 seconds later, emails hit Terminal B and process *instantly*, unaffected by the CSV load!

## 🧪 At Least 3 Test Cases
1. **Routing Verification**: Send `send_email.delay()`. Verify it lands in the `notifications` list in Redis, not `celery`.
2. **Bad Performance Baseline**: Trigger 5 CSVs and 1 Email on a unified worker. Ensure Email latency > CSV duration.
3. **Queue Isolation Proof**: Trigger same load on separated workers. Ensure Email latency < 1 second.

## 💥 1 Failure Simulation Scenario
**Starving the Monolith**
When teams combine user-facing latency-sensitive tasks (OTP SMS) with background cron jobs (weekly reports) on a single `-Q default` worker pool, launching the Sunday reports guarantees that no users can log in via OTP SMS for 3 hours. We simulate this exact spike in `scripts/queue_flood.py`.

## 📝 Expected Logs / Terminal Output
**Separated Workers (Notifications Terminal)**
```text
[INFO/MainProcess] celery@worker ready.
... (5 seconds pass, no CSV logs here) ...
[INFO/ForkPoolWorker-1] 📧 Sending email to user0@example.com...
[INFO/ForkPoolWorker-1] 📧 Email sent to user0@example.com!
```

**Separated Workers (Imports Terminal)**
```text
[INFO/ForkPoolWorker-1] 💾 Parsing 100MB CSV 1...
[INFO/ForkPoolWorker-1] ... (Blocked doing heavy work while emails fly by cleanly on the other worker) ...
```

## 🔍 Explanation of WHY behavior happens
A Celery worker is just `N` python processes pulling items off a list. If `N=2`, and 2 long items are pulled first, the worker is "full". It mathematically cannot pull the 3rd item until one process finishes. By dividing them into separate Redis Lists (`imports` and `notifications`) and assigning separate worker containers to watch those different lists, we physically isolate the compute pools.

## ⚠️ Production Risk Explanation
Single-queue architecture is dangerous. A bad actor uploading 5,000 profile pictures at once can bring your entire background processing system to a halt, delaying critical infrastructure tasks like payment processing or fraud checks.

## 🛠️ Production-Grade Fix
Configure at least three generic queue profiles in `settings.py`:
1. `critical` (Dedicated workers, SLA < 1s)
2. `notifications` (High concurrency workers, gevent pool, SLA < 5s)
3. `default`/`batch` (Prefork workers, long-running tasks, SLA: unbounded)

## ✅ Real-World Checklist
- [x] Background tasks are profiled by expected latency (Heavy CPU vs Fast IO).
- [x] Heavy/Slow tasks are explicitly routed to an isolated queue.
- [x] Deployments provision separate worker pods per queue group.
