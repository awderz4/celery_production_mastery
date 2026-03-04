def simulate_stuck_worker():
    from demo.tasks import stuck_task
    print("Enqueuing a task that will hang forever...")
    task = stuck_task.delay()
    print(f"Task ID: {task.id}")
    print("\nGo to Flower (http://localhost:5555) -> Tasks.")
    print("Wait 30+ seconds. Notice the task is stuck in 'STARTED' state and the worker is doing nothing.")
    print("If we don't configure CELERYD_TASK_TIME_LIMIT, the worker is lost forever.")

if __name__ == "__main__":
    simulate_stuck_worker()
