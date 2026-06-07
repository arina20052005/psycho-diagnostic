

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ("testing", "0007_alter_answerscaleweight_scale"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Schedule",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("shift_date", models.DateField(verbose_name="Дата смены")),
                ("start_time", models.TimeField(verbose_name="Начало смены")),
                ("end_time", models.TimeField(verbose_name="Конец смены")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("scheduled", "Запланирована"),
                            ("completed", "Смена завершена"),
                            ("cancelled", "Отменена"),
                        ],
                        default="scheduled",
                        max_length=20,
                        verbose_name="Статус",
                    ),
                ),
                (
                    "test_required",
                    models.BooleanField(
                        default=True, verbose_name="Требуется тестирование"
                    ),
                ),
                (
                    "test_completed",
                    models.BooleanField(default=False, verbose_name="Тест пройден"),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "employee",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="schedules",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Сотрудник",
                    ),
                ),
            ],
            options={
                "verbose_name": "График смены",
                "verbose_name_plural": "Графики смен",
                "ordering": ["shift_date", "start_time"],
                "unique_together": {("employee", "shift_date", "start_time")},
            },
        ),
    ]
