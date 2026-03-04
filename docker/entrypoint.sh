#!/bin/bash
set -e

# Wait for redis
echo "Waiting for Redis..."
while ! nc -z redis 6379; do
  sleep 0.1
done
echo "Redis started"

# Exec command passed to docker
exec uv run "$@"
