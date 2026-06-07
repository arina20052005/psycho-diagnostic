
from django.utils import timezone
from testing.models import TestingSchedule

def check_and_mark_overdue_schedules():
    """
    Проверяет все активные расписания и помечает просроченные.
    Вызывать периодически (например, через celery или management command).
    """
    now = timezone.now()
    overdue_count = 0

    for schedule in TestingSchedule.objects.filter(
            status='scheduled',
            scheduled_start__lt=now - timezone.timedelta(hours=1)
    ).select_related('employee', 'test'):

        from testing.models import TestSession
        actual_session = TestSession.objects.filter(
            user=schedule.employee,
            test=schedule.test,
            started_at__gte=schedule.scheduled_start - timezone.timedelta(hours=2),
            started_at__lte=schedule.scheduled_start + timezone.timedelta(hours=2)
        ).first()

        if actual_session:
            schedule.actual_session = actual_session
            schedule.status = 'in_progress' if actual_session.status == 'in_progress' else 'completed'
        else:
            schedule.status = 'overdue'
            overdue_count += 1

        schedule.save(update_fields=['actual_session', 'status'])

    return overdue_count