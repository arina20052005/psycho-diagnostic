

from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ("testing", "0013_alter_testresult_decision"),
    ]

    operations = [
        migrations.AlterField(
            model_name="testresult",
            name="decision",
            field=models.CharField(
                choices=[
                    ("allowed", "Допущен"),
                    (
                        "warning",
                        "Требуется консультация с ответственным за тестирование",
                    ),
                    ("denied", "Не допущен"),
                ],
                max_length=50,
                verbose_name="Решение",
            ),
        ),
    ]
