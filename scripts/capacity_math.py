import sys

def calculate_capacity():
    print("🧠 CELERY CAPACITY PLANNING CALCULATOR 🧠\n")
    
    try:
        task_duration = float(input("1. Average task duration (in seconds): "))
        target_throughput = float(input("2. Target throughput (tasks per minute): "))
        concurrency_per_worker = int(input("3. Worker concurrency (e.g., 4 for prefork): "))
    except ValueError:
        print("Please enter valid numbers.")
        sys.exit(1)

    # Math
    # If a task takes D seconds, 1 concurrency slot finishes (60 / D) tasks per minute.
    # Total worker throughput = (60 / D) * concurrency
    throughput_per_slot_bpm = 60.0 / task_duration
    throughput_per_worker_bpm = throughput_per_slot_bpm * concurrency_per_worker
    
    required_workers = target_throughput / throughput_per_worker_bpm
    
    print("\n--- RESULTS ---")
    print(f"Each concurrency slot can process: {throughput_per_slot_bpm:.2f} tasks/min")
    print(f"One worker node can process:     {throughput_per_worker_bpm:.2f} tasks/min")
    print(f"To achieve {target_throughput} tasks/min, you need: {required_workers:.2f} Worker Nodes")
    import math
    print(f"Recommended Deployment: {math.ceil(required_workers) + 1} Worker Nodes (+1 for redundancy)")
    print("----------------\n")

if __name__ == "__main__":
    calculate_capacity()
