# Module 4: Retry Engineering & Storm Prevention

## 🎯 Learning Objective
Understand how blindly retrying tasks can destroy your infrastructure, and learn how to implement exponential backoff with jitter to safely handle failures.

## 📊 Theory Slides Content
- **The Retry Storm**: When an external API goes down, 10,000 tasks might fail at once. If they all retry instantly, your workers spend 100% of their CPU hammering a broken API, preventing any other work from happening.
- **Exponential Backoff**: Increasing the delay between retries exponentially (e.g., 2s, 4s, 8s, 16s) to give the failing service time to recover.
- **The Thundering Herd**: If 10,000 tasks fail at exactly `T=0` and have a 10s backoff, they will ALL retry at exactly `T=10`. This creates massive spikes in load that bring down recovering services.
- **Jitter**: Adding randomness (e.g., ±20%) to the backoff delay so tasks retry at slightly different times, smoothing out the load curve.
- **Dead Letters**: When `max_retries` is exhausted, the task throws an exception and enters the `FAILURE` state. Production systems should catch this and route the payload to a separate queue for manual inspection.

## 🧠 Deep Dive Instructor Notes
It's tempting for developers to write `except Exception: raise self.retry()`. This is a catastrophic anti-pattern. If the database crashes, every single task in the queue will instantly fail, instantly retry, and enter an infinite loop of zero-second retries that pins the CPU and floods Redis.
Always set `max_retries` in the task decorator. Always calculate a `countdown` dynamically using the task's current retry attempt count (`self.request.retries`). Adding `random.uniform()` to that delay is the hallmark of a resilient, senior-level distributed system.

## 💻 Code Implementation
**Path:** `demo/tasks.py`
```python
import time
import random
import logging
from celery import shared_task

logger = logging.getLogger(__name__)

def call_flaky_api():
    if random.random() < 0.8:
        raise ConnectionError("503 Service Unavailable")
    return {"status": "success"}

# BAD EXAMPLE
@shared_task(bind=True)
def flaky_task_no_limits(self):
    try:
        call_flaky_api()
    except Exception as exc:
        raise self.retry(exc=exc) # Infinite immediate retries

# GOOD EXAMPLE
@shared_task(bind=True, max_retries=5, acks_late=True)
def flaky_task_with_jitter(self):
    try:
        call_flaky_api()
    except Exception as exc:
        base_delay = 2 ** self.request.retries
        jitter = random.uniform(0, base_delay * 0.3)
        delay = int(base_delay + jitter)
        raise self.retry(exc=exc, countdown=delay)
```

**Path:** `scripts/simulate_storm.py`
```python
import sys

def simulate_retry_storm():
    from demo.tasks import flaky_task_no_limits, flaky_task_with_jitter
    mode = sys.argv[1] if len(sys.argv) > 1 else 'bad'
    if mode == 'bad':
        for _ in range(100): flaky_task_no_limits.delay()
    else:
        for _ in range(100): flaky_task_with_jitter.delay()

if __name__ == "__main__":
    simulate_retry_storm()
```

## 🐳 Docker Commands to Run
```bash
# Start Docker
make up && make migrate

# Run BAD simulation
docker compose run web uv run python manage.py shell -c "from scripts.simulate_storm import simulate_retry_storm; import sys; sys.argv=['', 'bad']; simulate_retry_storm()"

# Run GOOD simulation
docker compose run web uv run python manage.py shell -c "from scripts.simulate_storm import simulate_retry_storm; import sys; sys.argv=['', 'good']; simulate_retry_storm()"
```

## 🔬 Hands-On Lab Steps
1. Make sure your environment is running and tail the worker logs (`make logs`).
2. Notice the `flaky_task_no_limits` has no `max_retries` and no `countdown`.
3. Run the bad simulation: `sys.argv=['', 'bad']; simulate_retry_storm()`
4. Watch the terminal explode. 100 tasks instantly enter an incredibly fast, noisy retry loop. You have successfully created a self-inflicted DDoS attack.
5. Stop the worker (`make down`), flush Redis (`docker compose exec redis redis-cli FLUSHALL`) to clear the infinite loop.
6. Start the environment again.
7. Run the good simulation: `sys.argv=['', 'good']; simulate_retry_storm()`
8. Observe the logs. It's calm. Tasks fail, but instead of immediately retrying, they sleep for 1s, then 2.1s, then 4.5s... giving the API time to recover. The load is spread out.

## 🧪 At Least 3 Test Cases
1. **Random Failure Test**: Using `flaky_task_with_jitter`, verify that it occasionally succeeds by reading the `[INFO]` log success message.
2. **Backoff Math Validation**: Observe the logged retry delays (e.g., `Retrying in 2s...`, `Retrying in 4s...`). Ensure they increase.
3. **Max Retries Threshold**: Submit a task to an API that *never* recovers (e.g. 100% failure rate). Ensure the task transitions to `FAILURE` after exactly 5 retries.

## 💥 1 Failure Simulation Scenario
**1000 Failing Tasks**
If we simulate a full external API outage and submit 1000 tasks using `flaky_task_no_limits`, the queue length in Redis will spike immediately. But worse, the worker's CPU utilization will spike to 100%, and the networking layer will be saturated making outbound requests that just instantly fail. Other queues sharing the worker infrastructure will completely stall out.

## 📝 Expected Logs / Terminal Output
**Bad Pattern (Storm)**
```text
[WARNING/ForkPoolWorker-1] Task flaky_task_no_limits[abc] failed, retrying immediately!
[WARNING/ForkPoolWorker-2] Task flaky_task_no_limits[xyz] failed, retrying immediately!
[WARNING/ForkPoolWorker-1] Task flaky_task_no_limits[abc] failed, retrying immediately!
... (1000s of lines per second)
```

**Good Pattern (Jitter)**
```text
[WARNING/ForkPoolWorker-1] Task flaky_task_with_jitter[abc] failed. Retrying in 1s...
[WARNING/ForkPoolWorker-2] Task flaky_task_with_jitter[xyz] failed. Retrying in 1s...
... (Silence for a second) ...
[WARNING/ForkPoolWorker-1] Task flaky_task_with_jitter[abc] failed. Retrying in 2s...
[WARNING/ForkPoolWorker-2] Task flaky_task_with_jitter[xyz] failed. Retrying in 3s... (Jitter spread them apart)
```

## 🔍 Explanation of WHY behavior happens
A `raise self.retry()` without a `countdown` puts the task immediately back at the head of the queue (technically, it just schedules it for `now`). If 100 tasks are failing, the worker will dequeue them, fail them, and enqueue them as fast as Python can execute, creating an infinite loop that pushes CPU up to 100% and crashes the broker due to log volume and network interrupts.

## ⚠️ Production Risk Explanation
Retries can destroy your system. An external API being slow is manageable. Your own Celery cluster spinning out of control and DDOS-ing your internal network because of zero-delay infinite retries is a catastrophic, self-inflicted, business-halting incident.

## 🛠️ Production-Grade Fix
Never omit `max_retries`. Never rely on the default retry delay. Always calculate an exponential backoff, and explicitly add random jitter to it.

## ✅ Real-World Checklist
- [x] Every task uses `max_retries=X` (typically 3 to 5).
- [x] Every task calculates a `countdown` before raising `self.retry`.
- [x] Every `countdown` incorporates `random.uniform()` jitter.
- [x] The `on_failure` handler or dead-letter queue catches exhausted retries.
