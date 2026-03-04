import time
import threading
import sys

def enqueue_csvs():
    from demo.tasks import process_csv
    for i in range(10):
        process_csv.delay(i)

def enqueue_emails():
    from demo.tasks import send_email
    for i in range(5):
        send_email.delay(f"user{i}@example.com")
        time.sleep(1)

def simulate_starvation():
    print("Flooding the system with heavy CSV imports...")
    enqueue_csvs()
    
    print("Wait 5 seconds, then a user triggers a password reset email...")
    time.sleep(5)
    enqueue_emails()
    print("Check worker logs! If no separate queues, the email waits forever.")

if __name__ == "__main__":
    simulate_starvation()
