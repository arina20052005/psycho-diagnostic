from django.db import migrations

class Migration(migrations.Migration):

    dependencies = [
        ('users', '0001_initial'),
    ]

    operations = [

        migrations.RunSQL(
            sql="DROP TABLE IF EXISTS users_applicants;",
            reverse_sql="CREATE TABLE users_applicants (id INTEGER PRIMARY KEY);"
        ),

    ]