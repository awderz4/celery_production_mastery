# Module 2: Worker Internals & Concurrency

## 🎯 Learning Objective
Deeply understand how Celery workers execute tasks using concurrency pools (prefork), how `prefetch_multiplier` causes starvation, and how task acknowledgment timing (`acks_late`) determines reliability.

## 📊 Theory Slides Content
- **Prefork Pool**: The default concurrency model. A master process forks `N` child processes (usually `N = CPU cores`). Each child handles one task at a time.
- **Prefetch Multiplier**: Controls how many tasks a worker pulls from Redis into memory *in advance*. Default is 4.
- **Task Starvation**: If a worker prefetches 4 tasks, and task 1 takes an hour, tasks 2, 3, and 4 are invisible to other idle workers and are stuck waiting.
- **Acknowledgment (ACK)**: When does the worker tell Redis "I am done"? Default (`acks_early`) is when the task is *received*. Safe mode (`acks_late`) is when the task *finishes*.
- **Visibility Timeout**: If a task takes longer than this timeout to be ACK'd, Redis assumes the worker crashed and re-queues the task, potentially causing duplicate executions.

## 🧠 Deep Dive Instructor Notes
The most dangerous default in Celery is `CELERYD_PREFETCH_MULTIPLIER = 4` combined with `acks_early`. 
If you have 1 worker with 1 concurrency, it takes 1 task to run and stores 3 in memory. If that worker crashes, the 3 pre-fetched tasks are immediately wiped from memory. Because of `acks_early`, Redis already deleted them from the queue. You just silently lost 3 tasks.
If you use `acks_late=True` and `prefetch_multiplier=1`, tasks stay in Redis until they are successfully executed. If the worker crashes, the `visibility_timeout` will ensure another worker eventually picks them up. 

## 💻 Code Implementation
**Path:** `demo/tasks.py`
```python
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
```

**Path:** `scripts/kill_worker.sh`
```bash
#!/bin/bash
echo "Finding the worker container ID..."
CONTAINER_ID=$(docker compose ps -q worker)

if [ -z "$CONTAINER_ID" ]; then
    echo "Worker is not running!"
    exit 1
fi

echo "Killing worker container (SIGKILL)..."
docker kill $CONTAINER_ID
echo "Worker killed. Check the queue using Flower or Redis monitor to see task recovery."
```

## 🐳 Docker Commands to Run
```bash
# Start Celery with specific prefetch settings
# By default, we use prefetch=4 (the dangerous default) to show the bug.
docker compose run -e CELERYD_PREFETCH_MULTIPLIER=4 worker uv run celery -A core worker -c 1 --loglevel=info

# To fix the starvation issue:
docker compose run -e CELERYD_PREFETCH_MULTIPLIER=1 worker uv run celery -A core worker -c 1 --loglevel=info
```

## 🔬 Hands-On Lab Steps
1. Stop any currently running workers: `make down` then `docker compose up -d redis web flower`
2. Open a worker terminal using the default (bad) settings:
   `docker compose run -e CELERYD_PREFETCH_MULTIPLIER=4 worker uv run celery -A core worker -c 1 --loglevel=info`
3. In a Django shell, queue 1 long task and 5 short tasks:
   ```python
   from demo.tasks import long_task, short_task
   long_task.delay(1)
   for i in range(5): short_task.delay(i)
   ```
4. Look at Flower (`localhost:5555`) or the Redis queue. Notice that the short tasks are missing from the queue but aren't executing! They are starved, sitting in the worker's memory.
5. Exit the worker terminal. Start a NEW worker terminal with `PREFETCH_MULTIPLIER=1`.
6. Repeat the job submission. Now, open a second worker terminal. Notice how the second worker instantly picks up the short tasks!
7. Now change concurrency to 2 and prefetch to 1 and observe the behavior.

## 🧪 At Least 3 Test Cases
1. **Prefetch Starvation**: Submitting a 60s task followed by a 1s task to a single worker with `prefetch=4`. The 1s task should wait 60s.
2. **Prefetch Fair Balancing**: Submitting the same workload with `prefetch=1` and two workers. The second worker should instantly execute the 1s task.
3. **Acknowledgment Testing**: Killing a worker mid-execution when `acks_late=True`. The task should return to the queue and be re-executed by a restarted worker.

## 💥 1 Failure Simulation Scenario
**Kill Worker Mid-Task**
1. Ensure your worker is running with `PREFETCH_MULTIPLIER=1`.
2. Enqueue `long_task.delay(99)`.
3. Wait 10 seconds, then run `bash scripts/kill_worker.sh` in a separate terminal.
4. Restart the worker.
5. Observe the worker instantly picking up `LONG task 99` again from the beginning, because it was never ACK'd.

## 📝 Expected Logs / Terminal Output
**Worker Killed Mid-Task**
```text
[INFO/ForkPoolWorker-1] 🔴 Starting LONG task 99 (will take 60s)
[INFO/ForkPoolWorker-1] 🔴 LONG task 99 running... 0s
[INFO/ForkPoolWorker-1] 🔴 LONG task 99 running... 10s
Killed
```
*(Worker restarts)*
```text
[INFO/MainProcess] celery@worker ready.
[INFO/ForkPoolWorker-1] 🔴 Starting LONG task 99 (will take 60s)
```

## 🔍 Explanation of WHY behavior happens
When `acks_late` is enabled, the worker does not send an acknowledgment to Redis until the python function `return`s successfully. Redis tracks the task in an "unacked" state. If the TCP connection to the worker drops abruptly (e.g., OOMKilled or `SIGKILL`), Redis notices the disconnect and moves the task back to the `celery` list. When the worker process boots back up, it receives the task again. 

## ⚠️ Production Risk Explanation
If you do not use `acks_late=True` and your Kubernetes pod gets `OOMKilled` or evicted, any task currently executing is gone forever. If you use `prefetch=4` (the default) on a mixed workload queue, one low-priority long background task will pull 4 high-priority fast tasks into its local memory and block them from running for hours.

## 🛠️ Production-Grade Fix
Add these to `settings.py` for all Celery instances:
```python
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERYD_PREFETCH_MULTIPLIER = 1
```

## ✅ Real-World Checklist
- [x] Global prefetch multiplier is set to 1.
- [x] All tasks inherently use `acks_late=True`.
- [x] Tasks are designed to safely run a second time if the worker crashes mid-execution (Idempotency).
