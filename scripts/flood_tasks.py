import time

def flood_tasks():
    from demo.tasks import leaky_task
    print("Flooding the queue with 1,000 leaky tasks...")
    
    for i in range(1, 1001):
        leaky_task.delay(i)
        
    print("All tasks queued! Watch the memory monitor to see the worker consume RAM.")

if __name__ == "__main__":
    flood_tasks()
