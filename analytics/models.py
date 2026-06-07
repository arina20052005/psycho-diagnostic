from django.db import models

from django.db import models
import uuid
from django.contrib.auth.models import User

class Report(models.Model):
    """Таблица reports (INTEGER ключ)"""
    title = models.CharField(max_length=200, verbose_name="Название отчета")
    generated_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата создания")
    file_hash = models.CharField(max_length=64, verbose_name="Контрольная сумма (Hash)")
    data_json = models.TextField(verbose_name="Данные отчета (JSON)")

    class Meta:
        db_table = 'reports'
        verbose_name = 'Отчет'
        verbose_name_plural = 'Отчеты'

class AuditLog(models.Model):
    """Таблица audit_log (BIGINT ключ)"""
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=100, verbose_name="Действие")
    timestamp = models.DateTimeField(auto_now_add=True, verbose_name="Время")
    ip_address = models.GenericIPAddressField(null=True, verbose_name="IP адрес")
    result = models.CharField(max_length=50, verbose_name="Результат")

    class Meta:
        db_table = 'audit_log'
        verbose_name = 'Запись аудита'
        verbose_name_plural = 'Журнал аудита'
        ordering = ['-timestamp']