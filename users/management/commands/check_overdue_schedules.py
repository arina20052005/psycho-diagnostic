from django.core.management.base import BaseCommand
from django.utils import timezone
from users.utils import check_and_mark_overdue_schedules

class Command(BaseCommand):
    help = 'Проверяет и помечает просроченные смены тестирования'

    def handle(self, *args, **options):
        overdue_count = check_and_mark_overdue_schedules()
        if overdue_count:
            self.stdout.write(
                self.style.WARNING(f'✅ Помечено просроченных смен: {overdue_count}')
            )
        else:
            self.stdout.write(self.style.SUCCESS('✅ Просроченных смен не найдено'))