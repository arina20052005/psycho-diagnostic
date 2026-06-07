

from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ("users", "0002_remove_applicant_table"),
    ]

    operations = [
        migrations.AddField(
            model_name="userprofile",
            name="birth_date",
            field=models.DateField(blank=True, null=True, verbose_name="Дата рождения"),
        ),
        migrations.DeleteModel(
            name="Applicant",
        ),
    ]
