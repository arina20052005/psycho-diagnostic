

import django.db.models.deletion
from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ("testing", "0006_alter_test_created_at_alter_test_created_by_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="answerscaleweight",
            name="scale",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="answer_scale_weights",
                to="testing.scale",
            ),
        ),
    ]
