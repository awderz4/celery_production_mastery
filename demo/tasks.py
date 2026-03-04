import time
import logging
from celery import shared_task

logger = logging.getLogger(__name__)

# ARTIFICIAL MEMORY LEAK
# In production, this happens when using global variables, caching ORM objects
# without clearing them, or using libraries that leak C-level memory (like some image processors).
_leaked_memory = []

@shared_task(bind=True)
def leaky_task(self, iteration: int):
    """
    Simulates a task that leaks ~1MB of memory per execution.
    """
    global _leaked_memory
    
    # Append 1MB of string data to the global list
    _leaked_memory.append("A" * 1024 * 1024)
    
    if iteration % 50 == 0:
        logger.info(f"Task {iteration} executed. Leaked memory size: {len(_leaked_memory)} MB")
        
    return {"iteration": iteration, "leaked_mb": len(_leaked_memory)}
