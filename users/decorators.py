from functools import wraps
from django.core.exceptions import PermissionDenied
from .models import UserRole 

def role_required(required_roles):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('login')
            user_roles = list(
                UserRole.objects.filter(user=request.user)
                .values_list('role__name', flat=True)
            )
            if isinstance(required_roles, str):
                if required_roles not in user_roles:
                    raise PermissionDenied
            else:
                if not any(role in user_roles for role in required_roles):
                    raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator