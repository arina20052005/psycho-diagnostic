from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ('testing', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='test',
            name='test_type',
            field=models.CharField(
                max_length=20,
                choices=[('weighted', 'Взвешенная оценка (Допуск)'), ('scale', 'Шкальное тестирование (Личность)')],
                default='weighted',
                verbose_name='Тип теста'
            ),
        ),
    ]