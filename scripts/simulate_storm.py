import sys

def simulate_retry_storm():
    from demo.tasks import flaky_task_no_limits, flaky_task_with_jitter
    
    mode = sys.argv[1] if len(sys.argv) > 1 else 'bad'
    
    if mode == 'bad':
        print("Submitting 100 BAD tasks (No limits, no backoff)")
        for _ in range(100):
            flaky_task_no_limits.delay()
        print("Check worker logs. Prepare for a retry storm!")
    else:
        print("Submitting 100 GOOD tasks (Exponential backoff + Jitter)")
        for _ in range(100):
            flaky_task_with_jitter.delay()
        print("Check worker logs. The system gracefully handles the load over time.")

if __name__ == "__main__":
    simulate_retry_storm()
