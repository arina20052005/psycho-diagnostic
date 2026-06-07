from django.contrib import admin

from django.contrib import admin
from .models import Report, AuditLog

@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ('title', 'generated_at', 'file_hash')

@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'action', 'timestamp', 'result')
    list_filter = ('action', 'result')