# Module 1: Celery Architecture & Message Flow

## 🎯 Learning Objective
Understand how Celery moves messages through the system, what happens when `.delay()` is called, and how Redis manages queues and state.

## 📊 Theory Slides Content
- **Producer-Broker-Worker Flow**: Django (Producer) sends messages to Redis (Broker), which distributes them to Celery (Worker).
- **Serialization**: Data must be serialized (JSON is safest) to travel over the wire. Never use `pickle`.
- **Redis List Operations**: Queues in Redis are just Lists. Producers `LPUSH`, Workers `BRPOP`.
- **Task States**: PENDING (waiting in queue), STARTED (worker grabbed it), RETRY (failed, waiting to retry), FAILURE (crashed permanently), SUCCESS (done).
- **Result Backend**: Where the final return value or error traceback is stored (usually Redis DB 1). Stored as an expiring key (TTL).

## 🧠 Deep Dive Instructor Notes
Celery is not "async Python"—it is a distributed message queueing system. Calling `.delay()` does not run code in the background of the Django process; it serializes a message containing the function path, arguments, and a unique UUID, then pushes that string to a Redis List via a socket. The worker is a separate process listening to that socket. If the worker isn't running, messages just accumulate in Redis. 
Redis uses `BRPOPLPUSH` (or similar atomic moves) to fetch tasks safely, ensuring that if a worker crashes mid-task, the visibility timeout can re-queue it. 

## 💻 Code Implementation
**Path:** `demo/tasks.py`
```python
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
```

**Path:** `scripts/trace_redis.sh`
```bash
#!/bin/bash
echo "Monitoring Redis commands..."
echo "Run this in one terminal while submitting tasks in another."
docker-compose exec redis redis-cli MONITOR | grep -E "celery|task|BRPOP|LPUSH|SET"
```

## 🐳 Docker Commands to Run
```bash
# Start the infrastructure
make up

# Tail the worker logs
make logs
```

## 🔬 Hands-On Lab Steps
1. Start the Docker environment: `make up`
2. Open a terminal and run the Redis monitor script: `bash scripts/trace_redis.sh`
3. Stop the worker container: `docker-compose stop worker`
4. Open a Django shell: `make shell` and run `python manage.py shell`
5. Enqueue 10 tasks: 
   ```python
   from demo.tasks import process_data_basic
   for i in range(10): process_data_basic.delay(i)
   ```
6. Inspect Redis manually using `docker-compose exec redis redis-cli KEYS *`
7. Restart the worker: `docker-compose start worker`
8. Observe the task execution order (FIFO) in the worker logs.

## 🧪 At Least 3 Test Cases
1. **Producer Connectivity**: Can Django connect to Redis? (Verify `LPUSH` in Redis monitor).
2. **Worker Consumption**: Does the worker consume tasks in order? (Verify logs show 0 through 9 sequentially).
3. **Serialization verification**: Does the task message appear as valid JSON in Redis? (Verify payload using `redis-cli LINDEX celery 0`).

## 💥 1 Failure Simulation Scenario
**Kill Redis Mid-Processing**
1. Enqueue 5 slow tasks.
2. While the worker is processing task 2, stop Redis: `docker-compose stop redis`
3. Observe the worker's behavior in `make logs`. It will finish the current task, then fail to `SET` the result backend, throwing connection errors.

## 📝 Expected Logs / Terminal Output
**Redis Monitor**
```text
1678901234.123 [0 172.18.0.3:54321] "LPUSH" "celery" "{\"body\": \"W1sxXSwge30sIHsi...\"..."
1678901234.456 [0 172.18.0.4:12345] "BRPOP" "celery" "1"
1678901236.460 [1 172.18.0.4:12345] "SET" "celery-task-meta-abc-123" "{\"status\": \"SUCCESS\"..." "EX" "3600"
```

**Worker Logs**
```text
[INFO/MainProcess] Task demo.tasks.process_data_basic[abc-123] received
[INFO/ForkPoolWorker-1] Starting task abc-123 for data_id 1
[INFO/ForkPoolWorker-1] Completed task abc-123 for data_id 1
[INFO/ForkPoolWorker-1] Task demo.tasks.process_data_basic[abc-123] succeeded in 2.01s
```

## 🔍 Explanation of WHY behavior happens
When the worker is stopped, Django's `.delay()` succeeds immediately because it only has to talk to Redis (which is extremely fast). Redis stores the messages in memory queue `celery`. When the worker comes back up, its pre-fork pool aggressively calls `BRPOP` and drains the queue. If Redis dies mid-task, the worker's connection drops, causing `redis.exceptions.ConnectionError` when it attempts to store the result, meaning the result is lost even though the work was done.

## ⚠️ Production Risk Explanation
The default serialization format used to be `pickle`. If unvalidated data is unpickled by the worker, it allows remote code execution (RCE). A compromised Redis instance could send malicious payloads to workers, taking over your entire infrastructure. Also, storing results indefinitely without a TTL causes Redis memory to fill up, eventually bringing the broker down.

## 🛠️ Production-Grade Fix
Ensure `CELERY_TASK_SERIALIZER = 'json'` and `CELERY_ACCEPT_CONTENT = ['json']` are explicitly set. Always configure `CELERY_RESULT_EXPIRES = 3600` (or similar) so Redis automatically deletes old result keys before they cause an Out-Of-Memory (OOM) crash.

## ✅ Real-World Checklist
- [x] Result backend has a TTL (expiration) configured.
- [x] Result backend uses a separate database index (`/1`) from the broker (`/0`).
- [x] Application only accepts JSON payloads.
- [x] Infrastructure monitoring alerts if Redis connection is lost.
