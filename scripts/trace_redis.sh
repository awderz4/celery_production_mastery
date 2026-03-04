#!/bin/bash
echo "Monitoring Redis commands..."
echo "Run this in one terminal while submitting tasks in another."
docker-compose exec redis redis-cli MONITOR | grep -E "celery|task|BRPOP|LPUSH|SET"
