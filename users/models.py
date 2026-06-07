from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth.models import User
import uuid

class Role(models.Model):
    ROLE_CHOICES = [
        ('chief_psychologist', 'Главный психолог'),
        ('admin', 'Администратор системы'),
        ('hr_head', 'Начальник HR отдела'),
        ('testing_coordinator', 'Ответственный за тестирование'),
        ('hr_specialist', 'HR-специалист'),
        ('applicant', 'Соискатель'),
        ('employee', 'Сотрудник'),
        ('psychologist', 'Психолог'),
    ]
    name = models.CharField(max_length=50, choices=ROLE_CHOICES, unique=True)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.get_name_display()

class Meta:
        db_table = 'roles'
        verbose_name = 'Роль'
        verbose_name_plural = 'Роли'

        def __str__(self):
            return self.name

class UserProfile(models.Model):
    """Расширение стандартного пользователя с UUID"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    user_uuid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, verbose_name="UUID пользователя")
    failed_login_attempts = models.PositiveIntegerField(default=0, verbose_name="Неудачные попытки входа")
    locked_until = models.DateTimeField(null=True, blank=True, verbose_name="Заблокирован до")

    birth_date = models.DateField(null=True, blank=True, verbose_name="Дата рождения")
    class Meta:
        db_table = 'user_profiles'
        verbose_name = 'Профиль пользователя'
        verbose_name_plural = 'Профили пользователей'

    def __str__(self):
        return f"Profile: {self.user.username}"

    def get_roles(self):
        """Получить список ролей пользователя"""
        return [ur.role.name for ur in self.user.userrole_set.all()]

@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.create(user=instance)

@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    instance.profile.save()

class UserRole(models.Model):
    """Таблица user_roles (Промежуточная) - ссылается на стандартного User"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='userrole_set')
    role = models.ForeignKey(Role, on_delete=models.CASCADE)
    assigned_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата назначения")
    assigned_by = models.ForeignKey(User, related_name='assigned_roles', on_delete=models.SET_NULL, null=True)
   
    class Meta:
        db_table = 'user_roles'
        unique_together = ('user', 'role')
        verbose_name = 'Роль пользователя'
        verbose_name_plural = 'Роли пользователей'

    def __str__(self):
        return f"{self.user.username} - {self.role.name}"

class AuditLog(models.Model):
    """Журнал аудита - фиксация всех значимых действий"""
    ACTION_CHOICES = [
        ('login', 'Вход в систему'),
        ('logout', 'Выход из системы'),
        ('user_created', 'Создание пользователя'),
        ('user_updated', 'Обновление пользователя'),
        ('user_blocked', 'Блокировка пользователя'),
        ('user_unblocked', 'Разблокировка пользователя'),
        ('test_created', 'Создание теста'),
        ('test_updated', 'Обновление теста'),
        ('test_approved', 'Одобрение теста'),
        ('test_rejected', 'Отклонение теста'),
        ('test_activated', 'Активация теста'),
        ('test_deactivated', 'Деактивация теста'),
        ('question_created', 'Создание вопроса'),
        ('question_updated', 'Обновление вопроса'),
        ('question_deleted', 'Удаление вопроса'),
        ('result_viewed', 'Просмотр результатов'),
        ('settings_changed', 'Изменение настроек'),
        ('export_data', 'Экспорт данных'),
        ('violation', 'Нарушение киоск-режима'),
    ]

    RESULT_CHOICES = [
        ('success', 'Успех'),
        ('failed', 'Ошибка'),
        ('denied', 'Отказано в доступе'),
    ]

    user = models.ForeignKey(
        User, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        related_name='audit_logs',
        verbose_name="Пользователь"
    )
    action = models.CharField(
        max_length=50, 
        choices=ACTION_CHOICES,
        verbose_name="Действие"
    )
    object_type = models.CharField(
        max_length=50, 
        blank=True,
        verbose_name="Тип объекта"
    )
    object_id = models.PositiveIntegerField(
        null=True, 
        blank=True,
        verbose_name="ID объекта"
    )
    object_name = models.CharField(
        max_length=200, 
        blank=True,
        null=True,
        verbose_name="Название объекта"
    )
    result = models.CharField(
        max_length=20, 
        choices=RESULT_CHOICES,
        default='success',
        verbose_name="Результат"
    )
    ip_address = models.GenericIPAddressField(
        null=True, 
        blank=True,
        verbose_name="IP адрес"
    )
    user_agent = models.TextField(
        blank=True,
        verbose_name="User Agent"
    )
    details = models.JSONField(
        blank=True, 
        default=dict,
        verbose_name="Дополнительные данные"
    )
    timestamp = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Время события"
    )

    class Meta:
        db_table = 'audit_logs'
        verbose_name = 'Запись журнала аудита'
        verbose_name_plural = 'Журнал аудита'
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['-timestamp']),
            models.Index(fields=['user', '-timestamp']),
            models.Index(fields=['action', '-timestamp']),
        ]

    def __str__(self):
        user_str = self.user.username if self.user else "System"
        return f"[{self.timestamp}] {user_str} - {self.get_action_display()}"

