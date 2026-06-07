

from django.db import migrations

class Migration(migrations.Migration):

    dependencies = [
        ("users", "0003_userprofile_birth_date_delete_applicant"),
    ]

    operations = [
        migrations.DeleteModel(
            name="Employee",
        ),
    ]
