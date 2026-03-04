#!/bin/bash
echo "Finding the worker container ID..."
CONTAINER_ID=$(docker compose ps -q worker)

if [ -z "$CONTAINER_ID" ]; then
    echo "Worker is not running!"
    exit 1
fi

echo "Killing worker container (SIGKILL)..."
docker kill $CONTAINER_ID
echo "Worker killed. Check the queue using Flower or Redis monitor to see task recovery."
