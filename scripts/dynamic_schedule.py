import json
import time

def setup_dynamic_schedules():
    from django_celery_beat.models import PeriodicTask, IntervalSchedule, CrontabSchedule
    
    print("Setting up dynamic schedules...")
    
    # 1. Interval Schedule (Every 10 seconds)
    interval, _ = IntervalSchedule.objects.get_or_create(
        every=10,
        period=IntervalSchedule.SECONDS,
    )
    
    PeriodicTask.objects.update_or_create(
        name='Fast Heartbeat',
        defaults={
            'interval': interval,
            'task': 'demo.tasks.heartbeat_task',
        }
    )
    print("✅ Created 10-second heartbeat task")
    
    # 2. Crontab Schedule (Daily at 8am)
    crontab, _ = CrontabSchedule.objects.get_or_create(
        minute='0',
        hour='8',
        day_of_week='*',
        day_of_month='*',
        month_of_year='*',
    )
    
    PeriodicTask.objects.update_or_create(
        name='Daily User Report (User 42)',
        defaults={
            'crontab': crontab,
            'task': 'demo.tasks.hourly_report_generator',
            'kwargs': json.dumps({'user_id': 42}),
        }
    )
    print("✅ Created daily crontab task for User 42")
    print("\nGo check the logs of your `beat` container. It should pick these up within 30 seconds!")

if __name__ == "__main__":
    setup_dynamic_schedules()
