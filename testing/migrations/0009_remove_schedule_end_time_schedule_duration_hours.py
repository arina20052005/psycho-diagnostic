

from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ("testing", "0008_schedule"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="schedule",
            name="end_time",
        ),
        migrations.AddField(
            model_name="schedule",
            name="duration_hours",
            field=models.DecimalField(
                decimal_places=2,
                default=8.0,
                help_text="Продолжительность смены в часах (например, 8.0 или 12.5)",
                max_digits=4,
                verbose_name="Продолжительность (часы)",
            ),
        ),
    ]
