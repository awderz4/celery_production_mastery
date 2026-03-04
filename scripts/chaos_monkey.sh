#!/bin/bash
echo "🔥 CELERY CHAOS MONKEY 🔥"
echo "Select a failure to inject into the running system:"
echo "1) Kill Redis (Broker Crash)"
echo "2) Kill Worker (OOM / Node Death)"
echo "3) Pause Network (Simulate 10s Network Partition between Worker and Redis)"
read -p "Enter choice [1-3]: " choice

if [ "$choice" == "1" ]; then
    echo "Stopping Redis..."
    docker compose stop redis
    echo "Redis is down. Watch the worker logs to see ConnectionErrors."
    echo "Tasks submitted now will fail immediately at the Django layer."
    echo "Run 'docker compose start redis' to recover."

elif [ "$choice" == "2" ]; then
    echo "Finding worker container..."
    WORKER=$(docker compose ps -q worker)
    if [ -z "$WORKER" ]; then echo "Worker not running"; exit 1; fi
    echo "SIGKILLing worker $WORKER..."
    docker kill $WORKER
    echo "Worker killed abruptly."
    echo "If tasks were executing and acks_late=True, they will be recovered by visibility_timeout."

elif [ "$choice" == "3" ]; then
    echo "Finding worker container..."
    WORKER=$(docker compose ps -q worker | head -n 1)
    if [ -z "$WORKER" ]; then echo "Worker not running"; exit 1; fi
    echo "Pausing worker container network for 10 seconds..."
    docker pause $WORKER
    sleep 10
    docker unpause $WORKER
    echo "Network restored. The worker will attempt to re-establish the AMQP/Redis socket."

else
    echo "Invalid choice."
fi
