from django.db import models
from django.contrib.auth.models import User
import uuid

class Test(models.Model):
    TEST_TYPE_CHOICES = [
        ('weighted', 'Взвешенная оценка (Допуск)'),
        ('scale', 'Шкальное тестирование (Личность)'),
    ]

    STATUS_CHOICES = [
        ('draft', 'В рассмотрении'),
        ('active', 'Активен'),
        ('rejected', 'Отклонён'),
    ]

    test_type = models.CharField(
        max_length=20,
        choices=TEST_TYPE_CHOICES,
        default='weighted',
        verbose_name="Тип теста"
    )

    status = models.CharField(max_length=20,
                              choices=STATUS_CHOICES,
                              default='draft',
                              verbose_name="Статус")
    title = models.CharField(max_length=200, verbose_name="Название теста")
    description = models.TextField(blank=True, verbose_name="Описание")
    time_limit = models.IntegerField(default=0, verbose_name="Лимит времени (сек)")
    is_active = models.BooleanField(default=False, verbose_name="Активен")
    questions_to_show = models.PositiveIntegerField(default=10, verbose_name="Кол-во вопросов")

    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='created_tests', verbose_name="Создал"
    )
    reviewed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='reviewed_tests', verbose_name="Проверил"
    )

    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name="Дата проверки")
    rejection_reason = models.TextField(blank=True, verbose_name="Причина отклонения")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата создания")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Дата обновления")

    class Meta:
        db_table = 'tests'
        verbose_name = 'Тест'
        verbose_name_plural = 'Тесты'

    def __str__(self):
        return self.title

class Question(models.Model):

    CATEGORY_CHOICES = [
        ('psychology', 'Психологический тест'),
        ('decision', 'Ситуационный (решения)'),
        ('reaction', 'Тест на реакцию'),
    ]

    test = models.ForeignKey(Test, on_delete=models.CASCADE, related_name='questions')
    text = models.TextField(verbose_name="Текст вопроса")
    question_type = models.CharField(max_length=20, choices=[
        ('single', 'Один вариант'),
        ('multiple', 'Несколько вариантов'),
        ('reaction', 'На реакцию')
    ], verbose_name="Тип вопроса")

    category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES,
        default='decision',
        verbose_name="Категория вопроса"
    )

    class Meta:
        db_table = 'questions'
        verbose_name = 'Вопрос'
        verbose_name_plural = 'Вопросы'

class Answer(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='answers')
    text = models.CharField(max_length=500, verbose_name="Текст ответа")
    is_correct = models.BooleanField(default=False, verbose_name="Верный ответ")
    score = models.IntegerField(default=0, verbose_name="Балл за ответ")

    class Meta:
        db_table = 'answers'
        verbose_name = 'Вариант ответа'
        verbose_name_plural = 'Варианты ответов'

class Scale(models.Model):
    name = models.CharField(max_length=100, verbose_name="Название шкалы")
    code = models.CharField(max_length=20, verbose_name="Код шкалы",
                            help_text="Краткий код для расчетов (E, N, S, T и т.д.)")
    description = models.TextField(blank=True, verbose_name="Описание шкалы")

    low_threshold = models.IntegerField(default=0, verbose_name="Нижний порог (Норма)")
    high_threshold = models.IntegerField(default=100, verbose_name="Верхний порог (Высокий)")

    class Meta:
        db_table = 'scales'
        verbose_name = 'Шкала'
        verbose_name_plural = 'Шкалы'

    def __str__(self):
        return f"{self.name} ({self.code})"

class AnswerScaleWeight(models.Model):
    answer = models.ForeignKey('Answer', on_delete=models.CASCADE, related_name='scale_weights')
    scale = models.ForeignKey(Scale, on_delete=models.CASCADE, related_name='answer_scale_weights')
    weight = models.IntegerField(verbose_name="Вес балла (может быть отрицательным)")

    class Meta:
        db_table = 'answer_scale_weights'
        verbose_name = 'Вес ответа для шкалы'
        verbose_name_plural = 'Веса ответов для шкал'
        unique_together = ('answer', 'scale')

    def __str__(self):
        return f"{self.answer.text[:20]}... -> {self.scale.code}: {self.weight}"

class ScaleResult(models.Model):
    test_result = models.ForeignKey('TestResult', on_delete=models.CASCADE, related_name='scale_results')
    scale = models.ForeignKey(Scale, on_delete=models.CASCADE)
    score = models.FloatField(verbose_name="Набранный балл")
    interpretation = models.CharField(max_length=100, blank=True, verbose_name="Интерпретация")

    class Meta:
        db_table = 'scale_results'
        verbose_name = 'Результат шкалы'
        verbose_name_plural = 'Результаты шкал'

    def __str__(self):
        return f"{self.scale.name}: {self.score} ({self.interpretation})"

class AgeNorm(models.Model):
    STATUS_CHOICES = [
        ('draft', 'В рассмотрении'),
        ('active', 'Активен'),
        ('rejected', 'Отклонён'),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft', verbose_name="Статус")
    age_from = models.IntegerField(verbose_name="Возраст от")
    age_to = models.IntegerField(verbose_name="Возраст до")
    norm_ms = models.IntegerField(verbose_name="Норматив реакции (мс)")

    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='created_age_norms')
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='reviewed_age_norms')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата создания", null=True)

    class Meta:
        db_table = 'age_norms'
        verbose_name = 'Возрастной норматив'
        verbose_name_plural = 'Возрастные нормативы'

class WeightCoef(models.Model):
    STATUS_CHOICES = [
        ('draft', 'В рассмотрении'),
        ('active', 'Активен'),
        ('rejected', 'Отклонён'),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft', verbose_name="Статус")
    name = models.CharField(max_length=100, verbose_name="Название коэффициента")
    value = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="Значение")
    valid_from = models.DateField(verbose_name="Действует с")

    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='created_weight_coefs')
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='reviewed_weight_coefs')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        db_table = 'weight_coef'
        verbose_name = 'Весовой коэффициент'
        verbose_name_plural = 'Весовые коэффициенты'

class Threshold(models.Model):
    STATUS_CHOICES = [
        ('draft', 'В рассмотрении'),
        ('active', 'Активен'),
        ('rejected', 'Отклонён'),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft', verbose_name="Статус")
    name = models.CharField(max_length=50, verbose_name="Название параметра")
    value = models.IntegerField(verbose_name="Значение (баллы)")
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='created_thresholds')
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='reviewed_thresholds')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)

    class Meta:
        db_table = 'thresholds'
        verbose_name = 'Пороговое значение'
        verbose_name_plural = 'Пороговые значения'

    def __str__(self):
        return f"{self.name}: {self.value}"

class TestSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    test = models.ForeignKey(Test, on_delete=models.CASCADE)
    started_at = models.DateTimeField(auto_now_add=True, verbose_name="Начало")
    finished_at = models.DateTimeField(null=True, blank=True, verbose_name="Конец")
    status = models.CharField(max_length=20, default='in_progress', choices=[
        ('in_progress', 'В процессе'),
        ('completed', 'Завершен'),
        ('interrupted', 'Прерван')
    ], verbose_name="Статус")

    class Meta:
        db_table = 'test_sessions'
        verbose_name = 'Сессия тестирования'
        verbose_name_plural = 'Сессии тестирования'

class SessionAnswer(models.Model):
    session = models.ForeignKey(TestSession, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    selected_answer = models.ForeignKey(Answer, on_delete=models.SET_NULL, null=True)
    response_time_ms = models.BigIntegerField(default=0, verbose_name="Время реакции (мс)")

    class Meta:
        db_table = 'session_answers'
        verbose_name = 'Ответ в сессии'
        verbose_name_plural = 'Ответы в сессии'

class TestResult(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.OneToOneField(TestSession, on_delete=models.CASCADE)
    total_score = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="Итоговый балл")
    decision = models.CharField(max_length=50, choices=[
        ('allowed', 'Допущен'),
        ('warning', 'Требуется консультация с ответственным за тестирование'),
        ('denied', 'Не допущен')
    ], verbose_name="Решение")
    calculated_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата расчета")

    class Meta:
        db_table = 'test_results'
        verbose_name = 'Результат теста'
        verbose_name_plural = 'Результаты тестов'

class SystemConfig(models.Model):
    key = models.CharField(max_length=100, unique=True, verbose_name="Ключ настройки")
    value = models.CharField(max_length=500, verbose_name="Значение")
    description = models.TextField(blank=True, verbose_name="Описание")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Дата обновления")
    updated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='updated_configs', verbose_name="Обновил")

    class Meta:
        db_table = 'system_config'
        verbose_name = 'Системная настройка'
        verbose_name_plural = 'Системные настройки'

    def __str__(self):
        return f"{self.key}: {self.value}"

from django.db.models.signals import post_migrate
from django.dispatch import receiver

@receiver(post_migrate)
def init_system_config(sender, **kwargs):
    defaults = {
        'max_session_time': ('60', 'Максимальное время сессии'),
        'max_login_attempts': ('5', 'Макс. попыток входа'),
        'lockout_time': ('15', 'Время блокировки'),
        'password_min_length': ('8', 'Мин. длина пароля'),
        'test_auto_submit_delay': ('30', 'Задержка автоотправки'),
    }
    for key, (value, desc) in defaults.items():
        SystemConfig.objects.get_or_create(key=key, defaults={'value': value, 'description': desc})

class TestingSchedule(models.Model):
    STATUS_CHOICES = [
        ('scheduled', 'Запланировано'),
        ('in_progress', 'В процессе'),
        ('completed', 'Завершено'),
        ('overdue', 'Просрочено'),
        ('cancelled', 'Отменено'),
    ]

    employee = models.ForeignKey(
        User, on_delete=models.CASCADE,
        related_name='testing_schedules',
        verbose_name="Сотрудник",
        limit_choices_to={'userrole__role__name__in': ['employee', 'applicant']}
    )
    test = models.ForeignKey(
        Test, on_delete=models.CASCADE,
        verbose_name="Тест",
        limit_choices_to={'status': 'active', 'is_active': True}
    )
    scheduled_start = models.DateTimeField(verbose_name="Запланированное начало")
    scheduled_end = models.DateTimeField(verbose_name="Запланированное окончание", null=True, blank=True)

    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='scheduled', verbose_name="Статус"
    )

    actual_session = models.OneToOneField(
        TestSession, on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name="Фактическая сессия"
    )

    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='created_schedules', verbose_name="Создал"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    notes = models.TextField(blank=True, verbose_name="Заметки")

    class Meta:
        db_table = 'testing_schedules'
        verbose_name = 'Расписание тестирования'
        verbose_name_plural = 'Расписание тестирования'
        ordering = ['scheduled_start']
        indexes = [
            models.Index(fields=['employee', 'scheduled_start']),
            models.Index(fields=['status', 'scheduled_start']),
        ]

    def __str__(self):
        return f"{self.employee.get_full_name() or self.employee.username} — {self.test.title} ({self.scheduled_start.strftime('%d.%m %H:%M')})"

    def is_overdue(self):
        from django.utils import timezone
        if self.status in ['completed', 'cancelled']:
            return False
        deadline = self.scheduled_start + timezone.timedelta(hours=1)
        return timezone.now() > deadline and not self.actual_session

    def update_status(self):
        if self.actual_session:
            if self.actual_session.status == 'completed':
                self.status = 'completed'
            elif self.actual_session.status == 'in_progress':
                self.status = 'in_progress'
        elif self.is_overdue():
            self.status = 'overdue'
        self.save(update_fields=['status'])

from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta

User = get_user_model()

class TerminalSession(models.Model):
    terminal_id = models.CharField(max_length=100, unique=True, help_text="Уникальный ID терминала")
    terminal_name = models.CharField(max_length=100, blank=True, help_text="Человекочитаемое имя: Терминал #1")
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='terminal_sessions')

    last_heartbeat = models.DateTimeField(auto_now=True, db_index=True)
    is_active = models.BooleanField(default=True)

    user_agent = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-last_heartbeat']
        verbose_name = 'Сессия терминала'
        verbose_name_plural = 'Сессии терминалов'

    @property
    def is_recently_active(self):
        return timezone.now() - self.last_heartbeat < timedelta(minutes=2)

    def __str__(self):
        return f"{self.terminal_name or self.terminal_id} ({'🟢' if self.is_recently_active else '🔴'})"