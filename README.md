# Module 7: Celery Beat Deep Dive

## 🎯 Learning Objective
Understand how `django-celery-beat` works internally, how to schedule tasks programmatically using the DatabaseScheduler, and how to avoid the "duplicate beat" production nightmare.

## 📊 Theory Slides Content
- **What is Beat?**: Celery Beat is a scheduler mechanism that kicks off periodic tasks automatically. It **does not** run tasks; it just sends `.delay()` messages to the broker at the right time.
- **Database Scheduler**: Using `django-celery-beat`, schedules are stored in the Django database (`PeriodicTask` model) instead of hardcoded in `celery.py`. This allows you to add or change cron jobs live via Django Admin without restarting anything.
- **Max Loop Interval**: Beat checks the database for schedule changes every `N` seconds (default 5, suggested 30).
- **The Singleton Rule**: You must **NEVER** run more than one instance of Celery Beat. If two beats run simultaneously, every periodic task will be enqueued twice.

## 🧠 Deep Dive Instructor Notes
Beat is surprisingly simple: it builds a heap in memory of when tasks are supposed to run, sleeps until the next timestamp, wakes up, sends the message to Redis, updates the `last_run_at` via the database, and repeats.
If you have `strategy: RollingUpdate` in Kubernetes, Kubernetes will spin up the "New" Beat pod, wait for it to report healthy, and *then* terminate the "Old" Beat pod. During those 30-60 seconds, you have 2 Beats running. Everything scheduled in that 60-second window gets fired twice. You must use `strategy: Recreate` for Beat deployments so the old pod dies *before* the new pod boots.

## 💻 Code Implementation

**Path:** `demo/tasks.py`
```python
import time
import logging
from celery import shared_task
logger = logging.getLogger(__name__)

@shared_task(bind=True)
def hourly_report_generator(self, user_id: int):
    logger.info(f"📊 [user={user_id}] Generating scheduled report...")
    time.sleep(1)
    logger.info(f"📊 [user={user_id}] Report generated successfully!")
    return {"status": "success", "user_id": user_id}

@shared_task(bind=True)
def heartbeat_task(self):
    logger.info("❤️  Beat heartbeat...")
    return {"status": "alive"}
```

**Path:** `scripts/dynamic_schedule.py`
```python
import json
def setup_dynamic_schedules():
    from django_celery_beat.models import PeriodicTask, IntervalSchedule, CrontabSchedule
    interval, _ = IntervalSchedule.objects.get_or_create(every=10, period=IntervalSchedule.SECONDS)
    PeriodicTask.objects.update_or_create(
        name='Fast Heartbeat', defaults={'interval': interval, 'task': 'demo.tasks.heartbeat_task'}
    )
    crontab, _ = CrontabSchedule.objects.get_or_create(minute='0', hour='8', day_of_week='*', day_of_month='*', month_of_year='*')
    PeriodicTask.objects.update_or_create(
        name='Daily User Report (User 42)', defaults={'crontab': crontab, 'task': 'demo.tasks.hourly_report_generator', 'kwargs': json.dumps({'user_id': 42})}
    )
```

## 🐳 Docker Commands to Run
```bash
# Apply any beat migrations
make migrate

# Bring the stack up (now includes a separate 'beat' container)
make up

# Watch beat logs
docker compose logs -f beat

# Run the script to inject a schedule into the DB
docker compose run web uv run python manage.py shell -c "from scripts.dynamic_schedule import setup_dynamic_schedules; setup_dynamic_schedules()"
```

## 🔬 Hands-On Lab Steps
1. Bring the environment up (`make up`) and verify `beat` is running: `docker compose ps`
2. Open a terminal and tail the worker logs: `make logs`
3. Notice that no periodic tasks are currently executing.
4. Run the seed script to programmatically create DB rows for the `PeriodicTask` model:
   `docker compose run web uv run python manage.py shell -c "from scripts.dynamic_schedule import setup_dynamic_schedules; setup_dynamic_schedules()"`
5. Watch the `beat` logs (`docker compose logs -f beat`). Within 30 seconds (due to `CELERY_BEAT_MAX_LOOP_INTERVAL`), Beat will detect the new database rows and alter its memory heap.
6. Watch the `worker` logs. You should see the `❤️  Beat heartbeat...` executing exactly every 10 seconds.

## 🧪 At Least 3 Test Cases
1. **Dynamic Addition**: Add a schedule via the ORM script and verify the worker starts executing it without restarting the Celery infrastructure.
2. **Missing Runs Check**: Stop Beat `docker compose stop beat`, wait 30 seconds, start Beat `docker compose start beat`. Verify that missing heartbeat tasks are skipped, they do not "catch up" blindly.
3. **Singleton Verification**: Force two Beat instances to run and verify duplicate execution (Simulated in the failure scenario).

## 💥 1 Failure Simulation Scenario
**Running 2 Beat Containers**
1. Ensure your single beat container is running and the worker is processing heartbeats every 10 seconds.
2. Force a second beat container to run bypassing Compose scales:
   `docker compose run -d beat`
3. Watch the `worker` logs closely. Instead of one heartbeat every 10 seconds, you will see two heartbeats trigger on the exact same second.
4. If this were a "Bill Customer" cron job, you just double-billed every customer.

## 📝 Expected Logs / Terminal Output
**Beat Service Logs**
```text
[INFO/MainProcess] DatabaseScheduler: Schedule changed.
[INFO/MainProcess] Scheduler: Sending due task Fast Heartbeat (demo.tasks.heartbeat_task)
```
**Worker Logs (Normal)**
```text
[INFO/ForkPoolWorker-1] ❤️  Beat heartbeat...
```
**Worker Logs (Duplicate Beat Failure)**
```text
[INFO/ForkPoolWorker-1] ❤️  Beat heartbeat...
[INFO/ForkPoolWorker-2] ❤️  Beat heartbeat...
```

## 🔍 Explanation of WHY behavior happens
Beat stores the "next run time" in memory and updates `last_run_at` in the DB when it wakes up to enqueue a task. If two beats are running, they both wake up at `T+10s`, both calculate "this task is due", both send an AMQP/Redis message to the worker, and both update the DB. By the time they lock the DB row, the message is already sent.

## ⚠️ Production Risk Explanation
The "Duplicate Beat Problem" has caused massive real-world outages. Some companies have mistakenly scheduled Beat as a standard Kubernetes Deployment with a Replica count of 3, or accidentally left a legacy VM running Beat while migrating to Kubernetes, resulting in mass double-processing.

## 🛠️ Production-Grade Fix
1. In Kubernetes, the Deployment manifest for Beat MUST have `strategy: {type: Recreate}` and `replicas: 1`. 
2. If multi-region High Availability is required for scheduling, you cannot use the standard `django-celery-beat`. You must use `celery-redbeat`, which implements Redis-backed distributed locking to elect a single leader.

## ✅ Real-World Checklist
- [x] Beat runs independently of Workers (do not use `celery worker -B`).
- [x] `CELERY_BEAT_MAX_LOOP_INTERVAL` is increased from the default 5s to 30s to save database CPU.
- [x] Cloud deployments (K8s, ECS) guarantee exactly 1 Beat container runs at all times.
