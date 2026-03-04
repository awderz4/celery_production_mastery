Write-Host "Monitoring Celery Worker Memory Usage (RSS)..."
Write-Host "Press Ctrl+C to stop."

while ($true) {
    # Run ps inside the worker container, extract memory, sort, and display top 3 processes
    docker compose exec -T worker bash -c "ps -eo pid,rss,cmd --sort=-rss | grep celery | head -n 3"
    Write-Host "----------------------------------------"
    Start-Sleep -Seconds 2
}
