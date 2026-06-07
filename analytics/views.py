from django.shortcuts import render

class AuditLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=100)
    object_type = models.CharField(max_length=50)
    object_id = models.PositiveIntegerField()
    result = models.CharField(max_length=20)
    ip_address = models.GenericIPAddressField(null=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    details = models.JSONField(blank=True, default=dict)

def log_action(action_name, object_type, object_id, details=None):
    def decorator(func):
        def wrapper(request, *args, **kwargs):
            result = func(request, *args, **kwargs)
            AuditLog.objects.create(
                user=request.user,
                action=action_name,
                object_type=object_type,
                object_id=object_id,
                result='success' if hasattr(result, 'status_code') and result.status_code < 400 else 'failed',
                ip_address=request.META.get('REMOTE_ADDR'),
                details=details or {}
            )
            return result
        return wrapper
    return decorator