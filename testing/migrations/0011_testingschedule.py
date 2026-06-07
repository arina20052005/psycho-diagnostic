

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ("testing", "0010_delete_schedule"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TestingSchedule",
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
                (
                    "scheduled_start",
                    models.DateTimeField(verbose_name="Запланированное начало"),
                ),
                (
                    "scheduled_end",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="Запланированное окончание"
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("scheduled", "Запланировано"),
                            ("in_progress", "В процессе"),
                            ("completed", "Завершено"),
                            ("overdue", "Просрочено"),
                            ("cancelled", "Отменено"),
                        ],
                        default="scheduled",
                        max_length=20,
                        verbose_name="Статус",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("notes", models.TextField(blank=True, verbose_name="Заметки")),
                (
                    "actual_session",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to="testing.testsession",
                        verbose_name="Фактическая сессия",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="created_schedules",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Создал",
                    ),
                ),
                (
                    "employee",
                    models.ForeignKey(
                        limit_choices_to={
                            "userrole__role__name__in": ["employee", "applicant"]
                        },
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="testing_schedules",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Сотрудник",
                    ),
                ),
                (
                    "test",
                    models.ForeignKey(
                        limit_choices_to={"is_active": True, "status": "active"},
                        on_delete=django.db.models.deletion.CASCADE,
                        to="testing.test",
                        verbose_name="Тест",
                    ),
                ),
            ],
            options={
                "verbose_name": "Расписание тестирования",
                "verbose_name_plural": "Расписание тестирования",
                "db_table": "testing_schedules",
                "ordering": ["scheduled_start"],
                "indexes": [
                    models.Index(
                        fields=["employee", "scheduled_start"],
                        name="testing_sch_employe_c9b444_idx",
                    ),
                    models.Index(
                        fields=["status", "scheduled_start"],
                        name="testing_sch_status_5836f8_idx",
                    ),
                ],
            },
        ),
    ]
