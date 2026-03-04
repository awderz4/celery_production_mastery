# Module 8: Observability & Monitoring

## 🎯 Learning Objective
Understand why distributed systems are fundamentally un-debuggable without strict observability pipelines, how to use Flower for active monitoring, and why JSON logging is required for modern alerting.

## 📊 Theory Slides Content
- **Flower**: A real-time web UI and API for Celery. It intercepts Celery events (`task-sent`, `task-succeeded`, etc.) to build a dashboard of workers and tasks.
- **The Three Pillars**: Logging (what), Metrics (how much), Tracing (where).
- **Structured JSON Logging**: Plain text logs using `logger.info("User 5 sent")` are useless for dashboards. JSON logs `{"msg": "Email sent", "user_id": 5, "latency": 12.4}` can be queried by aggregators like ELK or Datadog.
- **Correlation IDs**: A unique ID generated at the Django HTTP request boundary, injected into the Celery task context, and logged globally so you can trace a user's web request through multiple background workers.
- **The Silent Failure**: If a task hangs forever (e.g., API call without a timeout), no exception is thrown. Active monitoring and timeouts are the only way to detect and recover from this.

## 🧠 Deep Dive Instructor Notes
Instructors should focus heavily on the difference between debugging locally and operating in production. Locally, you look at `docker-compose logs`. In production with 50 worker pods executing 30,000 tasks an hour, `kubectl logs` is impossible to read. 
Setting your Python loggers to output JSON is the single highest ROI DevOps task you can do. It allows you to build a Datadog graph of `avg(celery.task.latency) by task_name`, which is impossible with string logs.
Flower is crucial for *operational* checks (e.g., "Why did my deploy just kill the critical queue?"). Exposing it on port 5555 securely (with basic auth) is mandatory.

## 💻 Code Implementation

**Path:** `demo/tasks.py`
```python
import time
import logging
from celery import shared_task
logger = logging.getLogger(__name__)

@shared_task(bind=True)
def stuck_task(self):
    logger.info("Executing 3rd party API call... (Oops, didn't specify a timeout!)")
    for i in range(3600):
        time.sleep(1)
        if i % 10 == 0:
            logger.info("...still waiting on the API...")
    return {"status": "done"}
```

**Path:** `core/settings.py` (Appended)
```python
# Structured JSON Logging
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'json': {
            '()': 'pythonjsonlogger.jsonlogger.JsonFormatter',
            'format': '%(asctime)s %(levelname)s %(name)s %(message)s',
        }
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'json'},
    },
    'loggers': {
        'celery': {'handlers': ['console'], 'level': 'INFO', 'propagate': True},
        'demo': {'handlers': ['console'], 'level': 'INFO', 'propagate': True}
    },
}
```

**Path:** `scripts/sim_stuck.py`
```python
def simulate_stuck_worker():
    from demo.tasks import stuck_task
    print("Enqueuing a task that will hang forever...")
    task = stuck_task.delay()
    print(f"Task ID: {task.id}")
```

## 🐳 Docker Commands to Run
```bash
# Start cluster (Flower runs automatically on port 5555)
make up

# Check logs to see JSON formatted output
docker-compose logs -f worker

# Simulate stuck task
docker-compose run web uv run python manage.py shell -c "from scripts.sim_stuck import simulate_stuck_worker; simulate_stuck_worker()"
```

## 🔬 Hands-On Lab Steps
1. Bring up the environment (`make up`).
2. Go to `http://localhost:5555` in your browser. This is Flower.
3. Click on the **Workers** tab. Verify your worker is online and has available concurrency slots.
4. Go back to your terminal and watch logs: `make logs`.
5. Notice how all the Celery logs are now written perfectly as JSON dictionaries! This allows logging providers to treat every log line as a queryable database row.
6. Run the script: `docker-compose run web uv run python manage.py shell -c "from scripts.sim_stuck import simulate_stuck_worker; simulate_stuck_worker()"`
7. Go to the **Tasks** tab in Flower. Notice the task is permanently stuck in `STARTED` state.
8. Go to the **Workers** tab. Notice the `Active Tasks` metric shows `1`, forever. Your worker has been hijacked!

## 🧪 At Least 3 Test Cases
1. **JSON Log Validation**: Enqueue any task, verify `{"levelname": "INFO", "message": "..."}` appears in standard out natively.
2. **Flower API Ping**: `curl http://localhost:5555/api/workers` and ensure it returns JSON metadata about the active workers.
3. **Queue Inspection Backlog**: Force a worker offline, submit 5 tasks, use Flower to verify the Queue Length accurately reflects the backlog.

## 💥 1 Failure Simulation Scenario
**The Permanent Hang**
We submit `stuck_task.delay()`. Because `requests.get()` in Python has no default timeout, if the external server accepts the connection but never sends a TCP `FIN` or data, Python hangs infinitely. As shown in the lab, this occupies a Celery worker thread forever. If you get 4 of these, a 4-concurrency worker is 100% frozen indefinitely natively bypassing the CPU while doing 0 work. 

## 📝 Expected Logs / Terminal Output
**JSON Logs Output**
```json
{"asctime": "2026-03-04 12:00:01,123", "levelname": "INFO", "name": "celery.worker.strategy", "message": "Task demo.tasks.stuck_task[fb63-abc] received"}
{"asctime": "2026-03-04 12:00:01,150", "levelname": "INFO", "name": "demo.tasks", "message": "Executing 3rd party API call... (Oops, didn't specify a timeout!)"}
```

## 🔍 Explanation of WHY behavior happens
Celery simply runs the Python function it was given. If the Python function invokes a blocking system call (`sleep`, `socket.recv`) that never returns, the OS blocks the process. Celery doesn't inherently interrupt tasks unless configured with explicit Hard Time Limits.

## ⚠️ Production Risk Explanation
The "Infinite Hang" is how companies lose entire clusters. A third-party API goes slow for 10 minutes. 1,000 background tasks accumulate waiting on that API. All 1,000 worker processes hang forever. Deploying new code doesn't fix it. The only fix is a manual restart of the entire Celery infrastructure while users scream.

## 🛠️ Production-Grade Fix
1. *Always* use `timeout=` on every `requests`, `urllib`, or DB call.
2. Set a global fail-safe limit in `settings.py`:
   ```python
   CELERYD_TASK_TIME_LIMIT = 600       # SIGKILLs worker after 10m
   CELERYD_TASK_SOFT_TIME_LIMIT = 500  # Raises SoftTimeLimitExceeded after 8.3m
   ```

## ✅ Real-World Checklist
- [x] Every print/log statement is exported as JSON in production.
- [x] Flower (or similar) is deployed for active observability.
- [x] The `CELERYD_TASK_TIME_LIMIT` variable is explicitly set so no task can ever execute infinitely.
