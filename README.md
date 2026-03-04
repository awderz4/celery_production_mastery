# Module 11: Production Blueprint

## 🎯 Learning Objective
Synthesize everything learned in this workshop into a final, copy-pasteable best-practice Kubernetes manifest and Django configuration file for a production-grade Celery deployment.

## 📊 Theory Slides Content
- **The Workshop Summary**:
  1. `acks_late=True` guarantees At-Least-Once delivery.
  2. Database unique constraints provide Idempotency to survive duplicate deliveries.
  3. `prefetch_multiplier=1` prevents long tasks from hoarding worker memory.
  4. Exponential Backoff with Jitter prevents retry storms.
  5. `max_tasks_per_child` prevents Python memory leaks from crashing the OS.
  6. Dedicated queues isolate high-priority workloads from bulk imports.
  7. `Recreate` deployment strategy prevents Beat from double-booking schedules.
  8. JSON logging enables observability and tracing.
- **Kubernetes specifics**: Health checks are mandatory (`inspect ping`). Node resource limits must be double the worker memory limits.

## 🧠 Deep Dive Instructor Notes
This is the capstone. Tell the students: "Don't memorize this. Book-mark this repository and copy these 2 YAML files and the `settings.py` block into every Django project you build for the rest of your career. It will save you from 95% of the distributed systems incidents you would have otherwise faced."

## 💻 Code Implementation

**Path:** `k8s/celery-worker.yaml`
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: celery-worker-default
spec:
  replicas: 3
  template:
    spec:
      containers:
      - name: worker
        command: ["celery", "-A", "core", "worker", "-Q", "default", "-c", "4"]
        args:
          - "--max-tasks-per-child=200"
          - "--max-memory-per-child=400000"
        livenessProbe:
          exec:
            command: ["celery", "-A", "core", "inspect", "ping", "-d", "celery@${HOSTNAME}"]
        resources:
          limits:
            memory: "1024Mi"
```

**Path:** `k8s/celery-beat.yaml`
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: celery-beat
spec:
  replicas: 1
  strategy:
    type: Recreate
  template:
    spec:
      containers:
      - name: beat
        command: ["celery", "-A", "core", "beat"]
```

## 🐳 Docker Commands to Run
```bash
# Final check of the local stack
make up

# Simulate a Kubernetes Liveness probe failure
docker compose exec worker uv run celery -A core inspect ping -d celery@worker
```

## 🔬 Hands-On Lab Steps
1. Review the generated `k8s/*.yaml` manifests.
2. Note the strict memory limit hierarchy: Docker `limits.memory: 1024Mi` > Celery `--max-memory-per-child: 400000` (400MB x 2 concurrency = 800MB peak).
3. Note the explicit `-Q default` flags in the Kubernetes manifests. Real projects will duplicate that file 3 times (default, imports, critical).
4. Run `make up`. Ensure the entire stack boots up flawlessly without manual intervention.

## 🧪 At Least 3 Test Cases
1. **Health Check Probes**: Verify that running `celery -A core inspect ping` inside the worker container returns a JSON `{"pong": "ok"}` locally.
2. **K8s Validation**: Run `kubectl apply --dry-run=client -f k8s/`. Verify the manifests contain no syntax errors.
3. **Queue Independence**: Boot three separate worker terminals mapped to the three queues we defined locally. Ensure they boot smoothly.

## 💥 1 Failure Simulation Scenario
**HPA Thrashing**
In Kubernetes, if you set the Horizontal Pod Autoscaler (HPA) to scale on CPU, Celery will thrash. Prefork workers block on I/O. Meaning 100 workers waiting for a database response will consume 0% CPU. K8s will downscale them. The queue will explode. Never scale Celery on CPU. Always scale on Queue Length (via Prometheus/KEDA).

## 📝 Expected Logs / Terminal Output
(Final pristine startup log for the master worker)
```text
[INFO/MainProcess] celery@worker-default ready.
[INFO/MainProcess] Task demo.tasks.send_email[xyz-123] received
[INFO/ForkPoolWorker-1] 📧 Email sent to user@company.com!
```

## 🔍 Explanation of WHY behavior happens
When we combine all 10 modules: Celery receives a task, Prefork grabs it immediately because Prefetch is 1, it acknowledges it only after success (`acks_late`), limits the memory it can leak, logs its progress uniquely in JSON, routes to a secondary queue if it's heavy, backs off exponentially if the API is down, and survives Redis crashes securely.

## ⚠️ Production Risk Explanation
If you implement merely 5 out of the 10 modules we taught, your system is still fragile. Implementing Idempotency but not Backoff means a retry storm will hammer your Database until it crashes. Implementing Queues but not strict Memory Limits means your pods will eventually OOMKill. Resiliency is a holistic posture, not a feature.

## 🛠️ Production-Grade Fix
Adopt the `celery_production_mastery` repository as your organization's official baseline template for all asynchronous workloads.

## ✅ Real-World Checklist
- [x] All 10 principles are applied to every single task in the codebase.
- [x] Dashboards exist to monitor queue depth and latency.
- [x] The team is confident that yanking the power cord on the worker node will not result in data loss.
