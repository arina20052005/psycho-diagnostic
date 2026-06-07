

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ("testing", "0005_alter_scale_code_alter_scaleresult_interpretation"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="test",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, verbose_name="Дата создания"),
        ),
        migrations.AlterField(
            model_name="test",
            name="created_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="created_tests",
                to=settings.AUTH_USER_MODEL,
                verbose_name="Создал",
            ),
        ),
        migrations.AlterField(
            model_name="test",
            name="description",
            field=models.TextField(blank=True, verbose_name="Описание"),
        ),
        migrations.AlterField(
            model_name="test",
            name="is_active",
            field=models.BooleanField(default=False, verbose_name="Активен"),
        ),
        migrations.AlterField(
            model_name="test",
            name="questions_to_show",
            field=models.PositiveIntegerField(
                default=10, verbose_name="Кол-во вопросов"
            ),
        ),
        migrations.AlterField(
            model_name="test",
            name="rejection_reason",
            field=models.TextField(blank=True, verbose_name="Причина отклонения"),
        ),
        migrations.AlterField(
            model_name="test",
            name="reviewed_at",
            field=models.DateTimeField(
                blank=True, null=True, verbose_name="Дата проверки"
            ),
        ),
        migrations.AlterField(
            model_name="test",
            name="reviewed_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="reviewed_tests",
                to=settings.AUTH_USER_MODEL,
                verbose_name="Проверил",
            ),
        ),
        migrations.AlterField(
            model_name="test",
            name="status",
            field=models.CharField(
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
        migrations.AlterField(
            model_name="test",
            name="time_limit",
            field=models.IntegerField(default=0, verbose_name="Лимит времени (сек)"),
        ),
        migrations.AlterField(
            model_name="test",
            name="title",
            field=models.CharField(max_length=200, verbose_name="Название теста"),
        ),
        migrations.AlterField(
            model_name="test",
            name="updated_at",
            field=models.DateTimeField(auto_now=True, verbose_name="Дата обновления"),
        ),
    ]
