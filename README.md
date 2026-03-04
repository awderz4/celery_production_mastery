# Module 9: Failure Engineering

## 🎯 Learning Objective
Master the art of Chaos Engineering in Celery. Understand exactly how the system reacts when critical infrastructure components fail, and verify that no tasks are permanently lost.

## 📊 Theory Slides Content
- **Broker Crash (Redis goes down)**: Workers enter an infinite reconnect loop. In-flight tasks continue executing, but the worker cannot `SET` the result back to Redis, resulting in result-loss (though the side-effect work is done).
- **Producer Impact**: When Redis is down, Django's `.delay()` throws a `ConnectionError` synchronously during the web request. This causes HTTP 500s unless wrapped in a circuit breaker.
- **Worker Crash (OOMKilled)**: The OS sends `SIGKILL`. Pre-fetched tasks in memory are destroyed. If `acks_late=False`, those tasks are gone globally. If `acks_late=True`, Redis re-queues them after `visibility_timeout`.
- **Beat Crash**: If the Beat scheduler dies, periodic tasks stop firing immediately. When Beat restarts, it **does not** automatically backfill missed runs.
- **Network Partitions**: If the TCP connection drops, workers eventually timeout. Kombu (Celery's networking library) automatically tries to re-establish the connection.

## 🧠 Deep Dive Instructor Notes
You cannot claim a distributed system is production-ready until you have purposefully destroyed its components while under load. 
A common misconception is that if the broker drops, Celery will cache the `.delay()` calls. It does not. If Redis is down, Django views fail. You must catch `redis.exceptions.ConnectionError` inside your Django views and decide whether to drop the task, alert the user, or route to a fallback system.
Furthermore, testing a Worker Crash proves why `acks_late` is the single most important setting in `settings.py`. Without it, node rotation in Kubernetes causes data loss.

## 💻 Code Implementation

**Path:** `scripts/chaos_monkey.sh`
```bash
#!/bin/bash
echo "🔥 CELERY CHAOS MONKEY 🔥"
echo "1) Kill Redis (Broker Crash)"
echo "2) Kill Worker (OOM / Node Death)"
echo "3) Pause Network (Simulate network partition)"
read -p "Enter choice [1-3]: " choice

if [ "$choice" == "1" ]; then
    docker-compose stop redis
elif [ "$choice" == "2" ]; then
    docker kill $(docker-compose ps -q worker)
elif [ "$choice" == "3" ]; then
    docker pause $(docker-compose ps -q worker)
    sleep 10
    docker unpause $(docker-compose ps -q worker)
fi
```

## 🐳 Docker Commands to Run
```bash
# Ensure everything is running
make up

# Run the Chaos Monkey!
bash scripts/chaos_monkey.sh
```

## 🔬 Hands-On Lab Steps
1. Bring the environment up: `make up`
2. Start tailing the worker logs: `make logs`
3. Enqueue a 60-second task (from Module 2):
   `docker-compose run web uv run python manage.py shell -c "from demo.tasks import long_task; long_task.delay(999)"`
4. Run the Chaos Monkey: `bash scripts/chaos_monkey.sh`
5. **Select Option 1 (Kill Redis)** while the task is sleeping.
6. Watch the worker logs. The worker will finish the `long_task`, but at the very end when it tries to write the result, it will throw a giant stack trace: `redis.exceptions.ConnectionError: Error 111 connecting to redis:6379`.
7. **Select Option 2 (Kill Worker)**. Note how the task never finishes. Restart the worker. Because we set `acks_late=True`, watch the worker instantly resume the task that was interrupted!

## 🧪 At Least 3 Test Cases
1. **Producer Resilience**: Stop Redis, call `.delay()`. Assert that a synchronous Exception is thrown.
2. **Result Isolation**: Stop Redis while a task is running. Assert the task finishes its work (e.g., changes a DB row) even if it fails to store the Celery Result.
3. **Partition Recovery**: Use `docker pause` to freeze the worker. Unpause it 15 seconds later. Assert the worker automatically re-connects to Redis and resumes consuming tasks.

## 💥 1 Failure Simulation Scenario
**Redis Hard Crash (OOM)**
If Redis runs out of memory and the Linux kernel OOMKills it, the socket closes instantly. Every single worker process listening to `BRPOP` gets an `EOFError` or `ConnectionResetError`. They all immediately drop what they are doing (message-consumption wise) and enter a blocking reconnect loop (`Trying to reconnect...`). Task throughput drops to 0 instantly, protecting the downstream database from further load until Redis restarts.

## 📝 Expected Logs / Terminal Output
**Redis Killed Mid-Task**
```text
[INFO/ForkPoolWorker-1] 🔴 Completed LONG task 999
[ERROR/MainProcess] consumer: Cannot connect to redis://redis:6379/0: Error 111 connecting to redis:6379. Connection refused..
Trying again in 2.00 seconds... (1/100)
```

## 🔍 Explanation of WHY behavior happens
Celery uses a library called `Kombu` to negotiate messaging. Kombu maintains a persistent TCP connection to Redis. When you `docker stop redis`, the Docker daemon sends a TCP `FIN` packet. Kombu catches that the socket is closed and triggers its internal retry loop. Because we configured `retry_on_timeout: True` in `settings.py`, Kombu will faithfully wait and try to reconnect indefinitely, rather than crashing the worker container aggressively.

## ⚠️ Production Risk Explanation
If you fail to understand failure modes, you will write weak Django code. If you assume `send_email.delay()` always succeeds, and your password-reset view does not wrap `.delay()` in a `try/except`, a 5-second Redis reboot during a server patch will cause 500 Server Errors for random users trying to reset their passwords. 

## 🛠️ Production-Grade Fix
1. Ensure your Django views fail gracefully when the queue is down:
   ```python
   try:
       send_email.delay(user.email)
   except Exception as e:
       logger.critical(f"Redis is DOWN! Dropping email task: {e}")
       return HttpResponse("Background systems currently offline", status=503)
   ```
2. Monitor `celery_worker_up` metrics in Prometheus to detect the reconnect loops.

## ✅ Real-World Checklist
- [x] Django API gracefully handles Broker outages without throwing 500s.
- [x] Worker nodes automatically reconnect after a network partition.
- [x] Result loss due to a Broker outage does not corrupt business logic.
