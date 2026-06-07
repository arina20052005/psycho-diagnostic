

from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ("testing", "0002_add_test_type_field"),
    ]

    operations = [
        migrations.AddField(
            model_name="question",
            name="scoring_method",
            field=models.CharField(
                choices=[
                    ("fixed", "Фиксированный балл (по полю Score)"),
                    ("penalty", "Формула со штрафом (по чекбоксам is_correct)"),
                ],
                default="fixed",
                max_length=20,
                verbose_name="Метод оценки",
            ),
        ),
    ]
