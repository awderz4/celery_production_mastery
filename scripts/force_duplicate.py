import time

def force_duplicate_execution():
    from demo.tasks import process_invoice
    
    # Send the task legitimately
    print("Enqueuing invoice processing tasks...")
    task1 = process_invoice.delay("INV-9999")
    
    # We cheat and explicitly call the worker function again,
    # simulating a visibility_timeout re-queue or network partition
    print("Simulating a duplicate delivery event starting while task 1 is running...")
    task2 = process_invoice.delay("INV-9999")
    
    print("Both tasks fired. Check worker logs. Only one will actually process the logic.")

if __name__ == "__main__":
    force_duplicate_execution()
