from django.contrib import admin
from django.contrib.auth.models import User
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import UserProfile, Role, UserRole

admin.site.unregister(User)

@admin.register(User)
class CustomUserAdmin(BaseUserAdmin):
    """Расширенная админ-панель для стандартного пользователя Django"""

    list_display = ('username', 'email', 'is_active', 'date_joined', 'get_user_uuid')
    list_filter = ('is_active', 'is_staff', 'is_superuser', 'date_joined')
    search_fields = ('username', 'email', 'first_name', 'last_name')
    ordering = ('-date_joined',)

    readonly_fields = ('get_user_uuid',)

    def get_user_uuid(self, obj):
        """Получить UUID пользователя из профиля"""
        try:
            return obj.profile.user_uuid
        except UserProfile.DoesNotExist:
            return "Профиль не создан"

    get_user_uuid.short_description = 'UUID пользователя'

    fieldsets = BaseUserAdmin.fieldsets + (
        ('Дополнительно', {'fields': ('get_user_uuid',)}),
    )

@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'user_uuid', 'get_roles')
    search_fields = ('user__username', 'user_uuid')
    readonly_fields = ('user_uuid',)

    def get_roles(self, obj):
        """Получить список ролей пользователя"""
        roles = [ur.role.name for ur in obj.user.userrole_set.all()]
        return ", ".join(roles) if roles else "Нет ролей"

    get_roles.short_description = 'Роли'

@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ('name', 'description')
    search_fields = ('name',)

@admin.register(UserRole)
class UserRoleAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'assigned_at')
    list_filter = ('role', 'assigned_at')
    search_fields = ('user__username', 'role__name')
    raw_id_fields = ('user',)

