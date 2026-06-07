

import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Question",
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
                ("text", models.TextField(verbose_name="Текст вопроса")),
                (
                    "question_type",
                    models.CharField(
                        choices=[
                            ("single", "Один вариант"),
                            ("multiple", "Несколько вариантов"),
                            ("reaction", "На реакцию"),
                        ],
                        max_length=20,
                        verbose_name="Тип вопроса",
                    ),
                ),
                (
                    "category",
                    models.CharField(
                        choices=[
                            ("psychology", "Психологический тест"),
                            ("decision", "Ситуационный (решения)"),
                            ("reaction", "Тест на реакцию"),
                        ],
                        default="decision",
                        max_length=20,
                        verbose_name="Категория вопроса",
                    ),
                ),
            ],
            options={
                "verbose_name": "Вопрос",
                "verbose_name_plural": "Вопросы",
                "db_table": "questions",
            },
        ),
        migrations.CreateModel(
            name="Scale",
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
                    "name",
                    models.CharField(max_length=100, verbose_name="Название шкалы"),
                ),
                (
                    "code",
                    models.CharField(
                        help_text="Краткий код для расчетов",
                        max_length=20,
                        verbose_name="Код шкалы (напр. E, N, S)",
                    ),
                ),
                (
                    "description",
                    models.TextField(blank=True, verbose_name="Описание шкалы"),
                ),
                (
                    "low_threshold",
                    models.IntegerField(default=0, verbose_name="Нижний порог (Норма)"),
                ),
                (
                    "high_threshold",
                    models.IntegerField(
                        default=100, verbose_name="Верхний порог (Высокий)"
                    ),
                ),
            ],
            options={
                "verbose_name": "Шкала",
                "verbose_name_plural": "Шкалы",
                "db_table": "scales",
            },
        ),
        migrations.CreateModel(
            name="TestResult",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "total_score",
                    models.DecimalField(
                        decimal_places=2, max_digits=5, verbose_name="Итоговый балл"
                    ),
                ),
                (
                    "decision",
                    models.CharField(
                        choices=[
                            ("allowed", "Допущен"),
                            ("warning", "Допущен с предупреждением"),
                            ("denied", "Не допущен"),
                        ],
                        max_length=50,
                        verbose_name="Решение",
                    ),
                ),
                (
                    "calculated_at",
                    models.DateTimeField(
                        auto_now_add=True, verbose_name="Дата расчета"
                    ),
                ),
            ],
            options={
                "verbose_name": "Результат теста",
                "verbose_name_plural": "Результаты тестов",
                "db_table": "test_results",
            },
        ),
        migrations.CreateModel(
            name="AgeNorm",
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
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "В рассмотрении"),
                            ("active", "Активен"),
                            ("rejected", "Отклонён"),
                        ],
                        default="draft",
                        max_length=20,
                        verbose_name="Статус",
                    ),
                ),
                ("age_from", models.IntegerField(verbose_name="Возраст от")),
                ("age_to", models.IntegerField(verbose_name="Возраст до")),
                ("norm_ms", models.IntegerField(verbose_name="Норматив реакции (мс)")),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("rejection_reason", models.TextField(blank=True)),
                (
                    "created_at",
                    models.DateTimeField(
                        auto_now_add=True, null=True, verbose_name="Дата создания"
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="created_age_norms",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reviewed_age_norms",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Возрастной норматив",
                "verbose_name_plural": "Возрастные нормативы",
                "db_table": "age_norms",
            },
        ),
        migrations.CreateModel(
            name="Answer",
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
                ("text", models.CharField(max_length=500, verbose_name="Текст ответа")),
                (
                    "is_correct",
                    models.BooleanField(default=False, verbose_name="Верный ответ"),
                ),
                ("score", models.IntegerField(default=0, verbose_name="Балл за ответ")),
                (
                    "question",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="answers",
                        to="testing.question",
                    ),
                ),
            ],
            options={
                "verbose_name": "Вариант ответа",
                "verbose_name_plural": "Варианты ответов",
                "db_table": "answers",
            },
        ),
        migrations.CreateModel(
            name="SystemConfig",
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
                    "key",
                    models.CharField(
                        max_length=100, unique=True, verbose_name="Ключ настройки"
                    ),
                ),
                ("value", models.CharField(max_length=500, verbose_name="Значение")),
                ("description", models.TextField(blank=True, verbose_name="Описание")),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="Дата обновления"),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="updated_configs",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Обновил",
                    ),
                ),
            ],
            options={
                "verbose_name": "Системная настройка",
                "verbose_name_plural": "Системные настройки",
                "db_table": "system_config",
            },
        ),
        migrations.CreateModel(
            name="Test",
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
                    "test_type",
                    models.CharField(
                        choices=[
                            ("weighted", "Взвешенная оценка (Допуск)"),
                            ("scale", "Шкальное тестирование (Личность)"),
                        ],
                        default="weighted",
                        max_length=20,
                        verbose_name="Тип теста",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "В рассмотрении"),
                            ("active", "Активен"),
                            ("rejected", "Отклонён"),
                        ],
                        default="draft",
                        max_length=20,
                    ),
                ),
                ("title", models.CharField(max_length=200)),
                ("description", models.TextField(blank=True)),
                ("time_limit", models.IntegerField(default=0)),
                ("is_active", models.BooleanField(default=False)),
                ("questions_to_show", models.PositiveIntegerField(default=10)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("rejection_reason", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="created_tests",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reviewed_tests",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Тест",
                "verbose_name_plural": "Тесты",
                "db_table": "tests",
            },
        ),
        migrations.AddField(
            model_name="question",
            name="test",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="questions",
                to="testing.test",
            ),
        ),
        migrations.CreateModel(
            name="ScaleResult",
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
                ("score", models.FloatField(verbose_name="Набранный балл")),
                (
                    "interpretation",
                    models.CharField(
                        blank=True,
                        max_length=100,
                        verbose_name="Интерпретация (напр. 'Высокий уровень')",
                    ),
                ),
                (
                    "scale",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, to="testing.scale"
                    ),
                ),
                (
                    "test_result",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="scale_results",
                        to="testing.testresult",
                    ),
                ),
            ],
            options={
                "verbose_name": "Результат шкалы",
                "verbose_name_plural": "Результаты шкал",
                "db_table": "scale_results",
            },
        ),
        migrations.CreateModel(
            name="TestSession",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "started_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="Начало"),
                ),
                (
                    "finished_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="Конец"),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("in_progress", "В процессе"),
                            ("completed", "Завершен"),
                            ("interrupted", "Прерван"),
                        ],
                        default="in_progress",
                        max_length=20,
                        verbose_name="Статус",
                    ),
                ),
                (
                    "test",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, to="testing.test"
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Сессия тестирования",
                "verbose_name_plural": "Сессии тестирования",
                "db_table": "test_sessions",
            },
        ),
        migrations.AddField(
            model_name="testresult",
            name="session",
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.CASCADE, to="testing.testsession"
            ),
        ),
        migrations.CreateModel(
            name="SessionAnswer",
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
                    "response_time_ms",
                    models.BigIntegerField(
                        default=0, verbose_name="Время реакции (мс)"
                    ),
                ),
                (
                    "question",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        to="testing.question",
                    ),
                ),
                (
                    "selected_answer",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to="testing.answer",
                    ),
                ),
                (
                    "session",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="answers",
                        to="testing.testsession",
                    ),
                ),
            ],
            options={
                "verbose_name": "Ответ в сессии",
                "verbose_name_plural": "Ответы в сессии",
                "db_table": "session_answers",
            },
        ),
        migrations.CreateModel(
            name="Threshold",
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
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "В рассмотрении"),
                            ("active", "Активен"),
                            ("rejected", "Отклонён"),
                        ],
                        default="draft",
                        max_length=20,
                        verbose_name="Статус",
                    ),
                ),
                (
                    "name",
                    models.CharField(max_length=50, verbose_name="Название параметра"),
                ),
                ("value", models.IntegerField(verbose_name="Значение (баллы)")),
                ("created_at", models.DateTimeField(auto_now_add=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True, null=True)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("rejection_reason", models.TextField(blank=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="created_thresholds",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reviewed_thresholds",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Пороговое значение",
                "verbose_name_plural": "Пороговые значения",
                "db_table": "thresholds",
            },
        ),
        migrations.CreateModel(
            name="WeightCoef",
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
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "В рассмотрении"),
                            ("active", "Активен"),
                            ("rejected", "Отклонён"),
                        ],
                        default="draft",
                        max_length=20,
                        verbose_name="Статус",
                    ),
                ),
                (
                    "name",
                    models.CharField(
                        max_length=100, verbose_name="Название коэффициента"
                    ),
                ),
                (
                    "value",
                    models.DecimalField(
                        decimal_places=2, max_digits=5, verbose_name="Значение"
                    ),
                ),
                ("valid_from", models.DateField(verbose_name="Действует с")),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("rejection_reason", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True, null=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="created_weight_coefs",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reviewed_weight_coefs",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Весовой коэффициент",
                "verbose_name_plural": "Весовые коэффициенты",
                "db_table": "weight_coef",
            },
        ),
        migrations.CreateModel(
            name="AnswerScaleWeight",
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
                    "weight",
                    models.IntegerField(
                        verbose_name="Вес балла (может быть отрицательным)"
                    ),
                ),
                (
                    "answer",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="scale_weights",
                        to="testing.answer",
                    ),
                ),
                (
                    "scale",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, to="testing.scale"
                    ),
                ),
            ],
            options={
                "verbose_name": "Вес ответа для шкалы",
                "verbose_name_plural": "Веса ответов для шкал",
                "db_table": "answer_scale_weights",
                "unique_together": {("answer", "scale")},
            },
        ),
    ]
