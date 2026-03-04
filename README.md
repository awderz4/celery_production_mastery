# Module 10: Capacity Planning & Throughput Math

## 🎯 Learning Objective
Stop guessing how many pods you need. Learn the mathematical formulas to calculate exactly how many Celery workers are required to meet your service-level agreements (SLAs).

## 📊 Theory Slides Content
- **The Core Equation**: `Worker Throughput = (60 / Task_Duration_Seconds) * Concurrency` tasks per minute.
- **Duration is King**: The easiest way to scale Celery is to make the Python function faster. Shaving 1 second off a 2-second task instantly doubles your cluster's capacity.
- **Queue Backlog Estimation**: `Backlog Burn Down Time = Queue_Depth / (Total_Cluster_Throughput - Incoming_Task_Rate)`
- **Concurrency Math**: CPU-bound tasks use `prefork` with `Cores`. IO-bound tasks use `gevent` with `100 - 500` concurrency. Setting `prefork` to 100 on a 4-core machine actually *reduces* throughput due to context switching context.
- **Over-provisioning**: Pure math assumes 100% efficiency. Always add +1 or +2 worker replicas for redundancy during rolling updates or unexpected node failures.

## 🧠 Deep Dive Instructor Notes
Engineers often write a task, deploy 2 workers, and hope for the best. When the queue backs up, they blindly increase the replica count. This is how you accidentally DDROS your own database connection pool. 
Scaling requires math. If your task takes 5 seconds, a worker with concurrency=4 processes 48 tasks per minute. If marketing sends an email blast generating 5,000 tasks, that single worker will take 104 minutes to clear the queue. If marketing wants it done in 10 minutes, you need 11 workers. Know the math before the incident happens.

## 💻 Code Implementation

**Path:** `scripts/capacity_math.py`
```python
import sys
import math

def calculate_capacity():
    print("🧠 CELERY CAPACITY PLANNING CALCULATOR 🧠\n")
    task_duration = float(input("1. Average task duration (in seconds): "))
    target_throughput = float(input("2. Target throughput (tasks per minute): "))
    concurrency_per_worker = int(input("3. Worker concurrency (e.g., 4 for prefork): "))

    throughput_per_slot = 60.0 / task_duration
    worker_throughput = throughput_per_slot * concurrency_per_worker
    required = target_throughput / worker_throughput

    print(f"\nOne worker processes: {worker_throughput:.2f} tasks/min")
    print(f"Required Workers: {required:.2f} (Deploy {math.ceil(required) + 1})")

if __name__ == "__main__":
    calculate_capacity()
```

## 🐳 Docker Commands to Run
```bash
# Run the calculator
docker-compose run web uv run python scripts/capacity_math.py

# Simulate overload
docker-compose run web uv run python manage.py shell -c "from demo.tasks import long_task; [long_task.delay(i) for i in range(50)]"
```

## 🔬 Hands-On Lab Steps
1. Bring up the environment and start Flower (`make up`).
2. Run the interactive calculator: `docker-compose run web uv run python scripts/capacity_math.py`
3. Scenario 1: You have a CSV task taking 20 seconds. You need to process 60 CSVs per minute. Concurrency is 2. Calculate the required pods (Answer: 10 + 1).
4. Simulate Overload: Look at `make logs`. We only have 1 `default` worker with concurrency 4 (let's assume).
5. Open a Django shell and blast 50 instances of the 60-second `long_task`:
   `docker-compose run web uv run python manage.py shell -c "from demo.tasks import long_task; [long_task.delay(i) for i in range(50)]"`
6. Open Flower. Observe the queue depth.
7. Do the math: 50 tasks * 60s = 3,000 seconds of compute. Our worker has 4 concurrency. `3000 / 4 = 750 seconds`.
8. The queue will take exactly 12.5 minutes to clear.

## 🧪 At Least 3 Test Cases
1. **Capacity Math Verification**: Running the script with 5s duration, 120 target, 4 concurrency. Expect output of 2.5 workers (deploy 4).
2. **Throughput Validation**: Profile a task locally, time it, do the math, and verify via Flower that `Tasks/sec` exactly matches your mathematical expectation.
3. **Queue Burn Down**: Monitor a backlog of 100 tasks. Time it. Prove the math formula holds true in reality.

## 💥 1 Failure Simulation Scenario
**Simulating the Silent Overload**
When throughput drops below incoming task rate `Throughput < Incoming`, the system is in "Silent Overload". Everything looks like it's working (No 500s, CPU is stable, logs are clean), but the Redis queue is quietly growing by 10 tasks a minute. 5 hours later, the queue hits 3,000, users complain that their reports aren't generating, and Redis OOMKills. Math prevents this.

## 📝 Expected Logs / Terminal Output
**Interactive Capacity Planning**
```text
🧠 CELERY CAPACITY PLANNING CALCULATOR 🧠

1. Average task duration (in seconds): 10
2. Target throughput (tasks per minute): 500
3. Worker concurrency (e.g., 4 for prefork): 4

--- RESULTS ---
Each concurrency slot can process: 6.00 tasks/min
One worker node can process:     24.00 tasks/min
To achieve 500.0 tasks/min, you need: 20.83 Worker Nodes
Recommended Deployment: 22 Worker Nodes (+1 for redundancy)
----------------
```

## 🔍 Explanation of WHY behavior happens
Concurrency scales linearly *if and only if* the underlying bottleneck is not shared. 50 workers executing a DB-heavy task will not yield 50x throughput if your Postgres database maxes out its CPU or connection pool at 10 workers. Capacity planning tells you what the *Broker/Worker* math requires. You must individually verify your downstream systems (DBs, APIs) can support the resulting concurrency.

## ⚠️ Production Risk Explanation
If you launch a marketing blast that requires 100 workers to clear in 1 hour, but you only deploy 2 workers, the promotion will be over before the emails finish sending, losing the company revenue. Alternatively, if you deploy 100 workers but your DB only supports 50 connections, all 100 workers crash and nothing gets sent.

## 🛠️ Production-Grade Fix
Use Kubernetes Horizontal Pod Autoscaler (HPA) or KEDA coupled with Prometheus `celery_queue_length` metrics to dynamically adjust the number of workers based on the math.
`Scale out when: Queue_Length > (Worker_Throughput_Per_Minute * Acceptable_Wait_Minutes)`

## ✅ Real-World Checklist
- [x] Every task type has a profiled average execution duration.
- [x] Minimum replica counts are calculated using the baseline mathematical throughput.
- [x] Maximum replica counts are set below the Database max connection limits.
