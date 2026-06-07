

from django.db import migrations

class Migration(migrations.Migration):

    dependencies = [
        ("testing", "0009_remove_schedule_end_time_schedule_duration_hours"),
    ]

    operations = [
        migrations.DeleteModel(
            name="Schedule",
        ),
    ]
