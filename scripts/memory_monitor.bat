@echo off
echo Monitoring Celery Worker Memory Usage (RSS)...
echo Press Ctrl+C to stop.

:loop
:: Run ps inside the worker container, extract memory, sort, and display top 3 processes
docker compose exec -T worker bash -c "ps -eo pid,rss,cmd --sort=-rss | grep celery | head -n 3"
echo ----------------------------------------
timeout /t 2 /nobreak >nul
goto loop
