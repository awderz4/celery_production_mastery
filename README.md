# Module 5: Memory Behavior & Large Task Volumnes

## 🎯 Learning Objective
Understand how Celery worker memory behaves during high-volume processing, why long-running Python processes leak memory, and how to configure hard safety limits to prevent Out-Of-Memory (OOM) crashes.

## 📊 Theory Slides Content
- **The Python Memory Problem**: Python's garbage collector isn't perfect. Background workers that process tens of thousands of tasks (like image resizing, large ORM querysets, or pandas dataframes) will slowly leak memory over hours or days.
- **Copy-On-Write (CoW)**: Celery's prefork pool uses CoW. When the master forks children, they share the parent's memory. As children write data, they get their own copies of memory pages, increasing total RAM usage.
- **OOMKilled**: If a Kubernetes pod or Docker container exceeds its RAM limit, the OS kernel forcefully terminates it (`SIGKILL`). Any tasks running at that exact microsecond are aborted.
- **Recycling Workers**: The only guaranteed way to fix Python memory leaks in Celery is to gracefully kill and replace worker processes *before* they crash.
- **`max_tasks_per_child`**: Tells Celery to kill a worker process and spawn a fresh one after it completes N tasks.
- **`max_memory_per_child`**: Tells Celery to kill a worker process if its Resident Set Size (RSS) exceeds X kilobytes.

## 🧠 Deep Dive Instructor Notes
Memory leaks are the #1 silent killer of Celery deployments. You might deploy on Monday, everything looks fine, but by Friday the workers are consuming 4GB of RAM and getting OOMKilled by Kubernetes. If tasks aren't using `acks_late=True` when the OOMKill happens, those tasks are lost forever.
Never assume your tasks don't leak memory. Always set `max_tasks_per_child` (e.g., 200). For unpredictable workloads (like generating giant PDF reports), combine it with `max_memory_per_child` as a hard safety net so the worker process recycles itself gracefully *after* finishing its current task, rather than letting the OS kill it mid-task.

## 💻 Code Implementation
**Path:** `demo/tasks.py`
```python
import time
import logging
from celery import shared_task

logger = logging.getLogger(__name__)

# ARTIFICIAL MEMORY LEAK
_leaked_memory = []

@shared_task(bind=True)
def leaky_task(self, iteration: int):
    global _leaked_memory
    # Append 1MB of string data to the global list
    _leaked_memory.append("A" * 1024 * 1024)
    if iteration % 50 == 0:
        logger.info(f"Task {iteration} executed. Leaked memory size: {len(_leaked_memory)} MB")
    return {"iteration": iteration, "leaked_mb": len(_leaked_memory)}
```

**Path:** `scripts/memory_monitor.sh`
```bash
#!/bin/bash
while true; do
  docker compose exec -T worker bash -c "ps -eo pid,rss,cmd --sort=-rss | grep celery | head -n 3"
  echo "----------------------------------------"
  sleep 2
done
```

## 🐳 Docker Commands to Run
```bash
# Bad configuration (No memory limits)
docker compose run worker uv run celery -A core worker -c 1 --loglevel=info

# Good configuration (Process recycles after 50 tasks)
docker compose run worker uv run celery -A core worker -c 1 --loglevel=info --max-tasks-per-child=50

# Absolute Safety (Process recycles if it hits 400MB)
docker compose run worker uv run celery -A core worker -c 1 --loglevel=info --max-memory-per-child=400000
```

## 🔬 Hands-On Lab Steps
1. Make sure your environment is running: `make up`
2. Open a terminal and start the memory monitor: `bash scripts/memory_monitor.sh`
3. Notice the base memory of the worker process (usually ~70-90MB).
4. Run the flood script to enqueue 1,000 leaky tasks:
   `docker compose run web uv run python manage.py shell -c "from scripts.flood_tasks import flood_tasks; flood_tasks()"`
5. Watch the memory monitor as the bad worker configuration consumes hundreds of megabytes of RAM.
6. Stop the worker (`make down`).
7. Start a worker configured with limits:
   `docker compose run worker uv run celery -A core worker -c 1 --loglevel=info --max-tasks-per-child=50`
8. Re-run the flood script. Watch the memory monitor. When the child process hits 50 executions, it dies, releasing all RAM, and a fresh 70MB process takes its place. The memory curve looks like a sawtooth instead of a cliff.

## 🧪 At Least 3 Test Cases
1. **Unbounded Leak**: Run 200 tasks with no limits. Verify the single worker process's RSS exceeds 200MB.
2. **Task Count Recycling**: Run 200 tasks with `--max-tasks-per-child=50`. Verify the worker PID changes exactly 4 times during the run, and memory never exceeds ~130MB.
3. **Memory Threshold Recycling**: Run `--max-memory-per-child=100000` (100MB). Watch the PID change as soon as the leaked memory pushes the process over 100MB.

## 💥 1 Failure Simulation Scenario
**Triggering an OOM-like crash**
Run the worker inside a Docker container with a hard memory limit of 150MB (`docker run --memory 150m ...`), with no Celery recycling config. Submit 500 leaky tasks. Watch Docker silently `SIGKILL` the container when it hits 150MB. If `acks_late` is off, the specific task executing at the moment of death drops into the void.

## 📝 Expected Logs / Terminal Output
**Memory Monitor (Sawtooth pattern with max_tasks_per_child)**
```text
  PID   RSS CMD
    1 70432 [celeryd: celery@worker:MainProcess]
   10 95112 [celeryd: celery@worker:ForkPoolWorker-1]
----------------------------------------
... (after 40 tasks)
  PID   RSS CMD
    1 70432 [celeryd: celery@worker:MainProcess]
   10 135400 [celeryd: celery@worker:ForkPoolWorker-1]   <-- High RAM
----------------------------------------
... (after 50 tasks, process recycles!)
  PID   RSS CMD
   42 75100 [celeryd: celery@worker:ForkPoolWorker-2]    <-- New PID, Fresh RAM!
    1 70432 [celeryd: celery@worker:MainProcess]
```

## 🔍 Explanation of WHY behavior happens
Python's memory management uses reference counting. Often, ORMs like Django stash objects in request-local caches, or variables get trapped in closure scopes. Furthermore, memory fragmentation in long-running processes means the OS doesn't always get RAM back immediately when Python `del`s an object. By telling Celery to recycle the OS-level process (`max_tasks` or `max_memory`), the Linux kernel aggressively reclaims 100% of the leaked RAM.

## ⚠️ Production Risk Explanation
Without worker recycling, every busy Celery worker will eventually run out of memory. When this happens in Kubernetes, the pod gets `OOMKilled`. If it happens frequently, Kubernetes places the pod into `CrashLoopBackOff`, effectively taking your workers completely offline and causing the queue to infinitely backlog.

## 🛠️ Production-Grade Fix
Add these directly to your `settings.py` so you never forget to pass them as CLI flags:
```python
CELERYD_MAX_TASKS_PER_CHILD = 200        # Recycle process every 200 tasks
CELERYD_MAX_MEMORY_PER_CHILD = 400000    # Hard limit of 400MB per worker process
```

## ✅ Real-World Checklist
- [x] Total Pod/Container memory limit is at least 2x the sum of all worker memory limits.
- [x] `max_tasks_per_child` is always set (adjust lower for memory-heavy tasks, higher for fast tasks).
- [x] Alerting is configured if queue length spikes, detecting silent `CrashLoopBackOff` failures.
