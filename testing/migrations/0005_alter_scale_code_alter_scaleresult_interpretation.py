

from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ("testing", "0004_remove_question_scoring_method"),
    ]

    operations = [
        migrations.AlterField(
            model_name="scale",
            name="code",
            field=models.CharField(
                help_text="Краткий код для расчетов (E, N, S, T и т.д.)",
                max_length=20,
                verbose_name="Код шкалы",
            ),
        ),
        migrations.AlterField(
            model_name="scaleresult",
            name="interpretation",
            field=models.CharField(
                blank=True, max_length=100, verbose_name="Интерпретация"
            ),
        ),
    ]
