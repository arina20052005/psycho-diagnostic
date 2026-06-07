

from django.db import migrations

class Migration(migrations.Migration):

    dependencies = [
        ("testing", "0003_question_scoring_method"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="question",
            name="scoring_method",
        ),
    ]
