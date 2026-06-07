from django.contrib import admin

from django.contrib import admin
from .models import Test, Question, Answer, AgeNorm, WeightCoef, TestSession, TestResult

@admin.register(Test)
class TestAdmin(admin.ModelAdmin):
    list_display = ('title', 'time_limit', 'is_active')

@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ('test', 'question_type', 'text')
    list_filter = ('test', 'question_type')

@admin.register(Answer)
class AnswerAdmin(admin.ModelAdmin):
    list_display = ('question', 'text', 'is_correct', 'score')

@admin.register(AgeNorm)
class AgeNormAdmin(admin.ModelAdmin):
    list_display = ['id', 'age_from', 'age_to', 'norm_ms', 'status']
    list_filter = ['status']
    search_fields = ['age_from', 'age_to']

@admin.register(WeightCoef)
class WeightCoefAdmin(admin.ModelAdmin):
    list_display = ('name', 'value', 'valid_from')

@admin.register(TestSession)
class TestSessionAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'test', 'status', 'started_at')
    list_filter = ('status', 'test')

@admin.register(TestResult)
class TestResultAdmin(admin.ModelAdmin):
    list_display = ('id', 'session', 'total_score', 'decision', 'calculated_at')
    list_filter = ('decision',)