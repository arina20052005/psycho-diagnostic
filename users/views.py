from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.utils import timezone
from django.db.models import Sum, Count, Avg
from .models import User, UserProfile, UserRole, AuditLog, Role
from .decorators import role_required
from testing.models import Test, TestResult, TestSession, Question, Answer, AgeNorm, WeightCoef, SystemConfig, SessionAnswer
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.contrib.auth import login as auth_login
from testing.models import WeightCoef, Threshold
from django.http import HttpResponse, JsonResponse
import os
import shutil
from django.conf import settings
import hashlib
import json
from datetime import date, timedelta
from testing.models import Scale, AnswerScaleWeight, ScaleResult
import re
from django.core.signing import TimestampSigner, BadSignature, SignatureExpired
import secrets
from django.urls import reverse
from testing.models import TestingSchedule
from users.utils import check_and_mark_overdue_schedules
from django.db.models import F, Avg
import logging

def validate_password_complexity(password):
    errors = []
    if len(password) < 8:
        errors.append("Минимум 8 символов")
    if not re.search(r'[A-ZА-ЯЁ]', password):
        errors.append("Хотя бы одна заглавная буква (A-Z, А-Я, Ё)")
    if not re.search(r'[a-zа-яё]', password):
        errors.append("Хотя бы одна строчная буква (a-z, а-я, ё)")
    if not re.search(r'\d', password):
        errors.append("Хотя бы одна цифра")
    if not re.search(r'[!@#$%^&*(),.?":{}|<>_-]', password):
        errors.append("Хотя бы один спецсимвол (!@#$%^&*...)")
    return errors

from .models import AuditLog
def log_audit_action(user, action, object_type=None, object_id=None,
                     object_name=None, result='success', request=None,
                     details=None):
    ip_address = None
    user_agent = ''
    if request:
        ip_address = request.META.get('REMOTE_ADDR')
        user_agent = request.META.get('HTTP_USER_AGENT', '')[:255]

    AuditLog.objects.create(
        user=user,
        action=action,
        object_type=object_type,
        object_id=object_id,
        object_name=object_name,
        result=result,
        ip_address=ip_address,
        user_agent=user_agent,
        details=details or {}
    )

def user_login(request):
    from datetime import timedelta
    if request.method == 'POST':

        email_input = request.POST.get('username')
        password = request.POST.get('password')
        try:
            user_obj = User.objects.select_related('profile').get(email=email_input)
            profile = user_obj.profile
            if profile and profile.locked_until and profile.locked_until > timezone.now():
                messages.error(request,
                               f'Аккаунт заблокирован до {profile.locked_until.strftime("%H:%M")} из-за частых попыток входа.')
                return render(request, 'users/login.html')

            user = authenticate(request, username=user_obj.username, password=password)

            if user is not None:
                UserProfile.objects.filter(user=user).update(failed_login_attempts=0, locked_until=None)
                auth_login(request, user)
                log_audit_action(
                    user=user, action='login', object_type='User',
                    object_id=user.id, object_name=user.username, request=request
                )
                user_roles = list(UserRole.objects.filter(user=user).values_list('role__name', flat=True))

                if 'admin' in user_roles:
                    return redirect('admin_dash')
                elif 'chief_psychologist' in user_roles:
                    return redirect('main_psychologist_dash')
                elif 'hr_head' in user_roles:
                    return redirect('hr_head_dash')
                elif 'testing_coordinator' in user_roles:
                    return redirect('test_coordinator_dash')
                elif 'hr_specialist' in user_roles:
                    return redirect('hr_dash')
                elif 'applicant' in user_roles:
                    return redirect('my_results')
                elif 'employee' in user_roles:
                    return redirect('emp_dash')
                elif 'psychologist' in user_roles:
                    return redirect('psychologist_dash')
                else:
                    return redirect('test_list')
            else:
                new_attempts = (profile.failed_login_attempts or 0) + 1
                UserProfile.objects.filter(user=user_obj).update(failed_login_attempts=new_attempts)
                if new_attempts >= 5:
                    lock_time = timezone.now() + timedelta(minutes=15)
                    UserProfile.objects.filter(user=user_obj).update(locked_until=lock_time)
                    messages.error(request, 'Аккаунт заблокирован на 15 минут из-за частых попыток входа.')
                else:
                    messages.error(request, f'Неверный пароль. Осталось попыток: {5 - new_attempts}')
        except User.DoesNotExist:
            messages.error(request, 'Пользователя с таким логином не существует.')
    return render(request, 'users/login.html')

def user_logout(request):
    if request.user.is_authenticated:
        log_audit_action(
            user=request.user,
            action='logout',
            object_type='User',
            object_id=request.user.id,
            object_name=request.user.username,
            request=request
        )

    logout(request)
    return redirect('login')

@login_required
@role_required('chief_psychologist')
def main_psychologist_dash(request):
    from django.db.models import Count
    from testing.models import AgeNorm, WeightCoef, Threshold

    tests = Test.objects.annotate(
        questions_count=Count('questions')
    ).filter(status__in=['active', 'draft']).order_by('-created_at')[:10]

    psychologists_qs = User.objects.filter(
        userrole_set__role__name__in=['psychologist', 'chief_psychologist']
    ).select_related('profile').distinct()

    total_questions = Question.objects.aggregate(total=Count('id'))['total'] or 0

    active_coefs = WeightCoef.objects.filter(status='active')
    weights_db = {coef.name: float(coef.value) for coef in active_coefs}
    weights = {
        'psych_weight': weights_db.get('psych_weight', 40),
        'reaction_weight': weights_db.get('reaction_weight', 20),
        'decision_weight': weights_db.get('decision_weight', 40),
    }

    active_thresholds = Threshold.objects.filter(status='active')
    thresholds_db = {thr.name: int(thr.value) for thr in active_thresholds}
    thresholds = {
        'allowed': thresholds_db.get('allowed', 85),
        'warning': thresholds_db.get('warning', 70),
    }

    age_norms = AgeNorm.objects.filter(status__in=['active', 'draft']).order_by('age_from')

    context = {
        'tests_count': Test.objects.count(),
        'total_tests': Test.objects.count(),
        'questions_count': total_questions,
        'total_questions': total_questions,
        'active_tests': Test.objects.filter(status='active').count(),
        'norms_count': age_norms.count(),
        'tests': tests,
        'weights': weights,
        'thresholds': thresholds,
        'age_norms': age_norms,
        'psychologists': list(psychologists_qs),
        'psychologists_count': psychologists_qs.count(),
    }
    return render(request, 'users/roles/main_psychologist_dash.html', context)

@login_required
@role_required('chief_psychologist')
def test_management_list(request):
    from django.db.models import Q, Count

    query = Test.objects.annotate(questions_count=Count('questions')).order_by('-created_at')

    search_query = request.GET.get('search', '').strip()
    if search_query:
        query = query.filter(title__icontains=search_query)

    status_filter = request.GET.get('status', 'all')
    if status_filter != 'all':
        query = query.filter(status=status_filter)

    context = {
        'tests': query,
        'search_query': search_query,
        'status_filter': status_filter,
    }
    return render(request, 'testing/test_management_list.html', context)

@login_required
@role_required('chief_psychologist')
def save_weight_coefficients(request):
    if request.method == 'POST':
        from testing.models import WeightCoef
        from datetime import date

        w_psych = request.POST.get('psych_weight')
        w_reaction = request.POST.get('reaction_weight')
        w_decision = request.POST.get('decision_weight')

        today = date.today()

        if w_psych:
            WeightCoef.objects.create(
                name='psych_weight',
                value=w_psych,
                valid_from=today,
                status='draft',
                created_by=request.user,
            )
        if w_reaction:
            WeightCoef.objects.create(
                name='reaction_weight',
                value=w_reaction,
                valid_from=today,
                status='draft',
                created_by=request.user,
            )
        if w_decision:
            WeightCoef.objects.create(
                name='decision_weight',
                value=w_decision,
                valid_from=today,
                status='draft',
                created_by=request.user,
            )

        messages.success(request, 'Коэффициенты отправлены администратору на рассмотрение')

    return redirect('main_psychologist_dash')

@login_required
@role_required('chief_psychologist')
def save_thresholds(request):
    if request.method == 'POST':
        t_allowed = request.POST.get('threshold_allowed')
        t_warning = request.POST.get('threshold_warning')

        from testing.models import Threshold

        if t_allowed:
            Threshold.objects.create(name='allowed', value=t_allowed, status='draft', created_by=request.user)
        if t_warning:
            Threshold.objects.create(name='warning', value=t_warning, status='draft', created_by=request.user)

        messages.success(request, 'Пороговые значения отправлены администратору на рассмотрение')
    return redirect('main_psychologist_dash')

@login_required
@role_required('chief_psychologist')
def add_age_norm(request):
    if request.method == 'POST':
        from testing.models import AgeNorm

        age_from = int(request.POST.get('age_from', 0))
        age_to = int(request.POST.get('age_to', 0))
        norm_ms = int(request.POST.get('norm_ms', 0))

        AgeNorm.objects.create(
            age_from=age_from,
            age_to=age_to,
            norm_ms=norm_ms,
        )

        messages.success(request, 'Возрастной норматив добавлен')

    return redirect('main_psychologist_dash')

@login_required
@role_required('chief_psychologist')
def add_psychologist(request):
    if request.method == 'POST':
        from django.contrib.auth.models import User
        from .models import UserRole, Role

        username = request.POST.get('username')
        password = request.POST.get('password')
        full_name = request.POST.get('full_name')

        user = User.objects.create_user(
            username=username,
            password=password,
            first_name=full_name
        )

        psychologist_role = Role.objects.get(name='psychologist')
        UserRole.objects.create(user=user, role=psychologist_role)

        log_audit_action(
            user=request.user,
            action='user_created',
            object_type='User',
            object_id=user.id,
            object_name=full_name,
            request=request,
            details={'role': 'psychologist'}
        )

        messages.success(request, f'Психолог {full_name} добавлен')

    return redirect('main_psychologist_dash')

@login_required
@role_required('chief_psychologist')
def create_test(request):
    if request.method == 'POST':
        test = Test.objects.create(
            title=request.POST.get('title'),
            description=request.POST.get('description'),
            time_limit=request.POST.get('time_limit') or 0,
            questions_to_show=request.POST.get('questions_to_show') or 0,
            test_type=request.POST.get('test_type', 'weighted'),
            is_active=False,
            status='draft',
            created_by=request.user,
        )

        log_audit_action(
            user=request.user,
            action='test_created',
            object_type='Test',
            object_id=test.id,
            object_name=test.title,
            request=request
        )

        messages.success(request, f'Тест "{test.title}" создан')

    return redirect('main_psychologist_dash')

@login_required
@role_required('chief_psychologist')
def edit_test(request, test_id):
    test = get_object_or_404(Test, id=test_id)

    if request.method == 'POST':
        test.title = request.POST.get('title')
        test.description = request.POST.get('description')
        test.time_limit = int(request.POST.get('time_limit') or 0)
        test.questions_to_show = int(request.POST.get('questions_to_show') or 0)
        test.test_type = request.POST.get('test_type', 'weighted')
        
        if test.status != 'draft':
            test.status = 'draft'
            test.is_active = False
            test.reviewed_by = None
            test.reviewed_at = None
            test.rejection_reason = ''
            messages.warning(request, f'Тест "{test.title}" изменён и возвращён на проверку')
        else:
            messages.success(request, f'Тест "{test.title}" обновлён')

        test.save()

        log_audit_action(
            user=request.user,
            action='test_updated',
            object_type='Test',
            object_id=test.id,
            object_name=test.title,
            request=request
        )

        return redirect('main_psychologist_dash')

    return render(request, 'testing/edit_test.html', {'test': test})

@login_required
@role_required('chief_psychologist')
def delete_test(request, test_id):
    test = get_object_or_404(Test, id=test_id)

    test.status = 'rejected'
    test.is_active = False
    test.rejection_reason = "Деактивировано главным психологом"
    test.reviewed_by = request.user
    test.reviewed_at = timezone.now()
    test.save()

    log_audit_action(
        user=request.user,
        action='test_deactivated',
        object_type='Test',
        object_id=test.id,
        object_name=test.title,
        request=request
    )

    messages.success(request, f'Тест "{test.title}" деактивирован')
    return redirect('main_psychologist_dash')

@login_required
@role_required('chief_psychologist')
def manage_test_questions(request, test_id):
    test = get_object_or_404(Test, id=test_id)
    questions = Question.objects.filter(test=test).prefetch_related('answers')

    if test.test_type == 'scale':
        from testing.models import Scale
        scales = Scale.objects.all()
    else:
        scales = None

    return render(request, 'testing/manage_questions.html', {
        'test': test,
        'questions': questions,
        'scales': scales,
    })

@login_required
@role_required('chief_psychologist')
def add_question(request, test_id):
    test = get_object_or_404(Test, id=test_id)
    if test.test_type == 'scale':
        return add_question_scale(request, test)
    if request.method == 'POST':
        question = Question.objects.create(
            test=test,
            text=request.POST.get('text'),
            question_type=request.POST.get('question_type'),
            category=request.POST.get('category', 'decision'),
        )

        if request.POST.get('question_type') in ['single', 'multiple']:
            answer_texts = request.POST.getlist('answer_text[]')
            answer_scores = request.POST.getlist('answer_score[]')
            answer_correct = request.POST.getlist('answer_correct[]')

            for i, answer_text in enumerate(answer_texts):
                if answer_text.strip():
                    Answer.objects.create(
                        question=question,
                        text=answer_text,
                        score=int(answer_scores[i]) if answer_scores[i] else 0,
                        is_correct=i in [int(x) for x in answer_correct] if answer_correct else False,
                    )

        if test.status != 'draft':
            test.status = 'draft'
            test.is_active = False
            test.reviewed_by = None
            test.reviewed_at = None
            test.rejection_reason = ''
            test.save()
            messages.warning(request, f'Вопрос добавлен. Тест возвращён на проверку.')
        else:
            messages.success(request, 'Вопрос добавлен')

        log_audit_action(
            user=request.user,
            action='question_created',
            object_type='Question',
            object_id=question.id,
            object_name=f"Вопрос #{question.id}",
            request=request
        )

        return redirect('manage_test_questions', test_id=test.id)

    return render(request, 'testing/add_question.html', {'test': test})

@login_required
@role_required('chief_psychologist')
def add_question_scale(request, test):
    from testing.models import Scale

    if request.method == 'POST':
        question = Question.objects.create(
            test=test,
            text=request.POST.get('text'),
            question_type='single',
            category='psychology',
        )

        answer_index = 0
        while True:
            answer_text = request.POST.get(f'answer_text_{answer_index}')
            if not answer_text:
                break

            ans = Answer.objects.create(
                question=question,
                text=answer_text,
                score=0,
                is_correct=True
            )

            scale_index = 0
            while True:
                scale_id = request.POST.get(f'answer_{answer_index}_scale_{scale_index}')
                weight = request.POST.get(f'answer_{answer_index}_weight_{scale_index}')

                if not scale_id:
                    break

                from testing.models import AnswerScaleWeight
                AnswerScaleWeight.objects.create(
                    answer=ans,
                    scale_id=scale_id,
                    weight=int(weight) if weight else 0
                )
                scale_index += 1

            answer_index += 1

        if test.status != 'draft':
            test.status = 'draft'
            test.save()
            messages.warning(request, f'Вопрос добавлен. Тест возвращён на проверку.')
        else:
            messages.success(request, 'Вопрос добавлен')

        log_audit_action(
            user=request.user, action='question_created', object_type='Question',
            object_id=question.id, object_name=f"Вопрос #{question.id}", request=request
        )
        return redirect('manage_test_questions', test_id=test.id)

    return render(request, 'testing/add_question_scale.html', {
        'test': test,
        'scales': Scale.objects.all()
    })

@login_required
@role_required('chief_psychologist')
def edit_question(request, question_id):
    question = get_object_or_404(Question, id=question_id)
    test = question.test
    
    if test.test_type == 'scale':
        return edit_question_scale(request, question, test)
    
    if request.method == 'POST':
        question.text = request.POST.get('text')
        question.question_type = request.POST.get('question_type')
        question.category = request.POST.get('category', 'decision')
        question.save()

        if question.question_type in ['single', 'multiple']:
            Answer.objects.filter(question=question).delete()
            answer_texts = request.POST.getlist('answer_text[]')
            answer_scores = request.POST.getlist('answer_score[]')
            answer_correct = request.POST.getlist('answer_correct[]')

            for i, answer_text in enumerate(answer_texts):
                if answer_text.strip():
                    Answer.objects.create(
                        question=question,
                        text=answer_text,
                        score=int(answer_scores[i]) if answer_scores[i] else 0,
                        is_correct=i in [int(x) for x in answer_correct] if answer_correct else False,
                    )

        if test.status != 'draft':
            test.status = 'draft'
            test.is_active = False
            test.reviewed_by = None
            test.reviewed_at = None
            test.rejection_reason = ''
            test.save()
            messages.warning(request, f'Вопрос обновлён. Тест возвращён на проверку.')
        else:
            messages.success(request, 'Вопрос обновлён')

        log_audit_action(
            user=request.user,
            action='question_updated',
            object_type='Question',
            object_id=question.id,
            object_name=f"Вопрос #{question.id}",
            request=request
        )

        return redirect('manage_test_questions', test_id=test.id)

    return render(request, 'testing/edit_question.html', {
        'question': question,
        'test': test,
        'caterory_choices': Question.CATEGORY_CHOICES,
    })

@login_required
@role_required('chief_psychologist')
def edit_question_scale(request, question, test):

    from testing.models import Scale, AnswerScaleWeight

    if request.method == 'POST':
        question.text = request.POST.get('text')
        question.save()

        old_answers = Answer.objects.filter(question=question)
        for old_ans in old_answers:
            AnswerScaleWeight.objects.filter(answer=old_ans).delete()
        old_answers.delete()

        answer_index = 0
        while True:
            answer_text = request.POST.get(f'answer_text_{answer_index}')
            if not answer_text:
                break

            ans = Answer.objects.create(
                question=question,
                text=answer_text,
                score=0,
                is_correct=True
            )

            scale_index = 0
            while True:
                scale_id = request.POST.get(f'answer_{answer_index}_scale_{scale_index}')
                weight = request.POST.get(f'answer_{answer_index}_weight_{scale_index}')

                if not scale_id:
                    break

                AnswerScaleWeight.objects.create(
                    answer=ans,
                    scale_id=scale_id,
                    weight=int(weight) if weight else 0
                )
                scale_index += 1

            answer_index += 1

        if test.status != 'draft':
            test.status = 'draft'
            test.save()
            messages.warning(request, f'Вопрос обновлён. Тест возвращён на проверку.')
        else:
            messages.success(request, 'Вопрос обновлён')

        return redirect('manage_test_questions', test_id=test.id)

    answers_data = []
    for ans in question.answers.all():
        weights = AnswerScaleWeight.objects.filter(answer=ans)
        answers_data.append({
            'text': ans.text,
            'weights': [{'scale_id': w.scale_id, 'weight': w.weight} for w in weights]
        })

    return render(request, 'testing/edit_question_scale.html', {
        'question': question,
        'test': test,
        'scales': Scale.objects.all(),
        'answers_data': answers_data
    })

@login_required
@role_required('chief_psychologist')
def delete_question(request, question_id):
    question = get_object_or_404(Question, id=question_id)
    test = question.test
    test_id = test.id

    if request.method == 'POST':
        question.delete()

        if test.status != 'draft':
            test.status = 'draft'
            test.is_active = False
            test.reviewed_by = None
            test.reviewed_at = None
            test.rejection_reason = ''
            test.save()
            messages.warning(request, f'Вопрос удалён. Тест возвращён на проверку.')
        else:
            messages.success(request, 'Вопрос удалён')

        log_audit_action(
            user=request.user,
            action='question_deleted',
            object_type='Question',
            object_id=question.id,
            object_name=f"Вопрос #{question.id} (удалён)",
            request=request
        )

    return redirect('manage_test_questions', test_id=test_id)

@login_required
@role_required('admin')
def admin_dash(request):
    from testing.models import SystemConfig, WeightCoef, Threshold

    if request.method == 'POST' and 'max_session_time' in request.POST:
        max_session_time = request.POST.get('max_session_time', '60')
        max_login_attempts = request.POST.get('max_login_attempts', '5')
        lockout_time = request.POST.get('lockout_time', '15')

        if max_session_time:
            SystemConfig.objects.update_or_create(key='max_session_time',
                                                  defaults={'value': max_session_time, 'updated_by': request.user})
        if max_login_attempts:
            SystemConfig.objects.update_or_create(key='max_login_attempts',
                                                  defaults={'value': max_login_attempts, 'updated_by': request.user})
        if lockout_time:
            SystemConfig.objects.update_or_create(key='lockout_time',
                                                  defaults={'value': lockout_time, 'updated_by': request.user})

        messages.success(request, '✅ Системные настройки успешно сохранены!')
        return redirect('admin_dash')

    last_backup_log = AuditLog.objects.filter(action='backup_created').order_by('-timestamp').first()
    last_backup_date = None
    if last_backup_log:
        local_time = timezone.localtime(last_backup_log.timestamp)
        last_backup_date = local_time.strftime("%d.%m.%Y %H:%M ")

    from testing.models import SystemConfig
    schedule_config = SystemConfig.objects.filter(key='backup_schedule').first()
    current_schedule = schedule_config.value if schedule_config else 'daily'

    tests = Test.objects.annotate(questions_count=Count('questions')).filter(status='draft').order_by('-created_at')
    recent_audit_logs = AuditLog.objects.select_related('user').order_by('-timestamp')[:10]

    configs = {config.key: config.value for config in SystemConfig.objects.all()}

    context = {
        'users_count': User.objects.count(),
        'sessions_count': TestSession.objects.count(),
        'results_count': TestResult.objects.count(),
        'recent_users': User.objects.select_related('profile').order_by('-date_joined')[:5],
        'audit_count': AuditLog.objects.count(),
        'tests': tests,
        'total_tests': tests.count(),
        'active_tests': tests.filter(status='active').count(),
        'recent_audit_logs': recent_audit_logs,
        'pending_norms': AgeNorm.objects.filter(status='draft').order_by('-created_at'),
        'pending_thresholds': Threshold.objects.filter(status='draft').order_by('-created_at'),
        'pending_norms': AgeNorm.objects.filter(status='draft').order_by('-created_at'),

        'max_session_time': configs.get('max_session_time', '60'),
        'max_login_attempts': configs.get('max_login_attempts', '5'),
        'lockout_time': configs.get('lockout_time', '15'),
        'last_backup_date': last_backup_date,
        'backup_schedule': current_schedule,
    }
    return render(request, 'users/roles/admin_dash.html', context)

@login_required
@role_required('admin')
def toggle_user_status(request, user_id):

    if request.method == 'POST':
        user = get_object_or_404(User, id=user_id)

        if user != request.user:
            user.is_active = not user.is_active
            user.save()

            action = "разблокирован" if user.is_active else "заблокирован"
            log_action = 'user_unblocked' if user.is_active else 'user_blocked'

            log_audit_action(
                user=request.user,
                action=log_action,
                object_type='User',
                object_id=user.id,
                object_name=user.username,
                request=request
            )

            messages.success(request, f'Пользователь "{user.username}" {action}')
        else:
            messages.error(request, 'Вы не можете изменить статус собственного аккаунта')

    return redirect('admin_dash')

@login_required
@role_required('admin')
def edit_user(request, user_id):

    user = get_object_or_404(User, id=user_id)
    from datetime import date

    if request.method == 'POST':
        user.first_name = request.POST.get('first_name', '').strip()
        new_email = request.POST.get('email', '').strip()

        if new_email != user.email:
            user.username = new_email
            user.email = new_email

        new_password = request.POST.get('password', '').strip()
        if new_password:
            pwd_errors = validate_password_complexity(new_password)
            if pwd_errors:
                for err in pwd_errors:
                    messages.error(request, f"❌ Ошибка пароля: {err}")
                return redirect('admin_dash')
            user.set_password(new_password)

        user.save()

        birth_date_str = request.POST.get('birth_date')
        if birth_date_str:
            try:
                birth_date = date.fromisoformat(birth_date_str)
                user.profile.birth_date = birth_date
                user.profile.save()
            except Exception as e:
                print(f"⚠️ Ошибка сохранения даты рождения: {e}")

        log_audit_action(
            user=request.user,
            action='user_updated',
            object_type='User',
            object_id=user.id,
            object_name=user.username,
            request=request
        )

        messages.success(request, f'Данные пользователя "{user.email}" обновлены')
        return redirect('admin_dash')

    return render(request, 'users/edit_user.html', {'user': user})

@login_required
@role_required('admin')
def configure_backup_schedule(request):

    if request.method == 'POST':
        schedule = request.POST.get('backup_schedule')

        SystemConfig.objects.update_or_create(
            key='backup_schedule',
            defaults={'value': schedule, 'updated_by': request.user}
        )

        log_audit_action(
            user=request.user,
            action='settings_changed',
            object_type='SystemConfig',
            object_name='Backup Schedule',
            request=request,
            details={'schedule': schedule}
        )

        messages.success(request, 'Расписание резервного копирования обновлено!')

    return redirect('admin_dash')

@login_required
@role_required('admin')
def admin_review_dashboard(request):

    tests = Test.objects.annotate(questions_count=Count('questions'))

    context = {
        'tests_pending': Test.objects.filter(status='draft').order_by('-created_at'),
        'tests_active': Test.objects.filter(status='active').order_by('-reviewed_at'),
        'tests_rejected': Test.objects.filter(status='rejected').order_by('-reviewed_at'),
        'age_norms_pending': AgeNorm.objects.filter(status='draft').order_by('-created_at'),
        'age_norms_active': AgeNorm.objects.filter(status='active').order_by('-created_at'),
        'weight_coefs_pending': WeightCoef.objects.filter(status='draft').order_by('-created_at'),
        'weight_coefs_active': WeightCoef.objects.filter(status='active').order_by('-created_at'),
        'tests': tests,
        'total_tests': tests.count(),
        'active_tests': tests.filter(is_active=True).count(),
    }
    return render(request, 'users/roles/admin_review_dashboard.html', context)

@login_required
@role_required('admin')
def view_test_questions(request, test_id):
    test = get_object_or_404(Test, id=test_id)
    questions = Question.objects.filter(test=test).prefetch_related('answers')
    return render(request, 'testing/admin_view_questions.html', {
        'test': test,
        'questions': questions,
    })

@login_required
@role_required('admin')
def approve_test(request, test_id):

    if request.method == 'POST':
        test = get_object_or_404(Test, id=test_id)
        test.status = 'active'
        test.is_active = True
        test.reviewed_by = request.user
        test.reviewed_at = timezone.now()
        test.save()

        log_audit_action(
            user=request.user,
            action='test_approved',
            object_type='Test',
            object_id=test.id,
            object_name=test.title,
            request=request
        )

        messages.success(request, f'Тест "{test.title}" одобрен и активирован')

    return redirect('admin_dash')

@login_required
@role_required('admin')
def reject_test(request, test_id):

    if request.method == 'POST':
        test = get_object_or_404(Test, id=test_id)
        test.status = 'rejected'
        test.is_active = False
        test.reviewed_by = request.user
        test.reviewed_at = timezone.now()
        test.rejection_reason = request.POST.get('rejection_reason', '')
        test.save()

        log_audit_action(
            user=request.user,
            action='test_rejected',
            object_type='Test',
            object_id=test.id,
            object_name=test.title,
            details={'reason': test.rejection_reason},
            request=request
        )

        messages.success(request, f'Тест "{test.title}" отклонён')

    return redirect('admin_dash')

@login_required
@role_required('admin')
def system_settings(request):

    from testing.models import SystemConfig

    if request.method == 'POST':
        max_session_time = request.POST.get('max_session_time')
        max_login_attempts = request.POST.get('max_login_attempts')
        lockout_time = request.POST.get('lockout_time')

        if max_session_time:
            SystemConfig.objects.update_or_create(key='max_session_time', defaults={'value': max_session_time})
        if max_login_attempts:
            SystemConfig.objects.update_or_create(key='max_login_attempts', defaults={'value': max_login_attempts})
        if lockout_time:
            SystemConfig.objects.update_or_create(key='lockout_time', defaults={'value': lockout_time})

        messages.success(request, 'Системные настройки успешно сохранены!')

        return redirect('system_settings')

    configs = {config.key: config.value for config in SystemConfig.objects.all()}

    context = {
        'max_session_time': configs.get('max_session_time', '60'),
        'max_login_attempts': configs.get('max_login_attempts', '5'),
        'lockout_time': configs.get('lockout_time', '15'),
    }

    return render(request, 'users/roles/system_settings.html', context)

@login_required
@role_required('admin')
def audit_log_view(request):

    from .models import AuditLog
    from django.core.paginator import Paginator

    user_filter = request.GET.get('user')
    action_filter = request.GET.get('action')
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')

    logs = AuditLog.objects.select_related('user').all()

    if user_filter:
        logs = logs.filter(user_id=user_filter)
    if action_filter:
        logs = logs.filter(action=action_filter)
    if date_from:
        logs = logs.filter(timestamp__date__gte=date_from)
    if date_to:
        logs = logs.filter(timestamp__date__lte=date_to)

    paginator = Paginator(logs, 50)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    users = User.objects.filter(audit_logs__isnull=False).distinct()
    actions = list(set(AuditLog.objects.values_list('action', flat=True)))
    actions.sort()
    context = {
        'page_obj': page_obj,
        'users': users,
        'actions': actions,
        'selected_user': user_filter,
        'selected_action': action_filter,
        'date_from': date_from,
        'date_to': date_to,
        'total_logs': logs.count(),
    }

    return render(request, 'users/audit_log.html', context)

@login_required
@role_required('admin')
def export_audit_log(request):
    from .models import AuditLog
    import json
    import hashlib
    from django.http import HttpResponse
    from django.utils import timezone

    logs = AuditLog.objects.select_related('user__profile').order_by('-timestamp')

    data = []
    for log in logs:
        user_identifier = 'System'
        if log.user:
            if hasattr(log.user, 'profile') and log.user.profile:
                user_identifier = str(log.user.profile.user_uuid)
            else:
                user_identifier = f"user_{log.user.id}"

        data.append({
            'timestamp': log.timestamp.isoformat(),
            'user_uuid': user_identifier,
            'action': log.get_action_display(),
            'object_type': log.object_type,
            'result': log.get_result_display(),
            'ip_address': log.ip_address or '',
            'details': log.details
        })

    json_payload = json.dumps(data, ensure_ascii=False, indent=2)
    checksum = hashlib.sha256(json_payload.encode('utf-8')).hexdigest()

    export_dict = {
        '_checksum_sha256': checksum,
        'export_date': timezone.now().isoformat(),
        'exported_by': request.user.username,
        'data': data
    }

    response = HttpResponse(
        json.dumps(export_dict, ensure_ascii=False, indent=2).encode('utf-8'),
        content_type='application/json; charset=utf-8'
    )
    filename = f'audit_log_{timezone.now().strftime("%Y%m%d_%H%M%S")}.json'
    response['Content-Disposition'] = f'attachment; filename*=UTF-8\'\'{filename}'

    log_audit_action(
        user=request.user,
        action='export_data',
        object_type='AuditLog',
        object_name='Экспорт журнала (обезличенный)',
        request=request,
        details={'logs_count': len(data)}
    )

    messages.success(request, f'Журнал аудита экспортирован ({len(data)} записей, данные обезличены)')
    return response

@login_required
@role_required('admin')
def export_security_audit(request):

    from .models import AuditLog
    import json
    from django.http import HttpResponse
    from django.utils import timezone

    logs = AuditLog.objects.select_related('user__profile').order_by('-timestamp')

    data = []
    for log in logs:
        user_identifier = 'System'
        if log.user:
            if hasattr(log.user, 'profile') and log.user.profile:
                user_identifier = str(log.user.profile.user_uuid)
            else:
                user_identifier = f"user_{log.user.id}"

        data.append({
            'timestamp': log.timestamp.isoformat(),
            'user_uuid': user_identifier,
            'action': log.get_action_display(),
            'object_type': log.object_type or '',
            'result': log.get_result_display(),
            'ip_address': log.ip_address or '',
            'details': log.details
        })

    json_data = json.dumps(data, ensure_ascii=False, indent=2)

    response = HttpResponse(json_data, content_type='application/json; charset=utf-8')

    timestamp = timezone.now().strftime("%Y%m%d_%H%M%S")
    response['Content-Disposition'] = f'attachment; filename="audit_security_{timestamp}.json"'
    response['Content-Length'] = len(json_data.encode('utf-8'))

    log_audit_action(
        user=request.user,
        action='export_data',
        object_type='Report',
        object_name='Security_Audit',
        request=request,
        details={'logs_count': len(data)}
    )

    messages.success(request, f'Аудит безопасности сформирован ({len(data)} записей)')
    return response

import json
import hashlib
from django.shortcuts import render
from django.contrib import messages
from django.utils import timezone
from django.contrib.auth.decorators import login_required
from .decorators import role_required

import json
import hashlib
from django.shortcuts import render
from django.contrib import messages
from django.utils import timezone
from django.contrib.auth.decorators import login_required
from .decorators import role_required

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.contrib import messages
from django.utils import timezone
from django.utils.dateparse import parse_datetime
import json
import hashlib

@login_required
@role_required('chief_psychologist')
def psychologist_statistics(request):

    imported_data = None
    stats = None

    if request.method == 'POST' and 'json_file' in request.FILES:
        uploaded_file = request.FILES['json_file']
        try:

            file_content = uploaded_file.read().decode('utf-8')
            data = json.loads(file_content)

            provided_checksum = data.get('_checksum_sha256')
            if not provided_checksum:
                messages.error(request, '❌ Ошибка: Файл не содержит контрольную сумму (SHA-256).')
            else:

                payload = data.copy()
                if '_checksum_sha256' in payload:
                    del payload['_checksum_sha256']

                payload_str = json.dumps(payload, ensure_ascii=False, indent=2)
                calculated_checksum = hashlib.sha256(payload_str.encode('utf-8')).hexdigest()

                if calculated_checksum == provided_checksum:
                    messages.success(request, '✅ Контрольная сумма верна. Данные успешно загружены.')
                    imported_data = data

                    all_results = data.get('results', [])

                    weighted_results = [
                        r for r in all_results
                        if r.get('test_type', '').lower() in ['weighted', 'взвешенная оценка (допуск)']
                    ]

                    total_weighted = len(weighted_results)
                    allowed = sum(1 for r in weighted_results if r.get('decision') == 'Допущен')
                    warning = sum(1 for r in weighted_results if 'предупреждением' in r.get('decision', ''))
                    denied = sum(1 for r in weighted_results if r.get('decision') == 'Не допущен')

                    scores = [float(r.get('score', 0)) for r in weighted_results if r.get('score') is not None]
                    avg_score = round(sum(scores) / len(scores), 1) if scores else 0

                    for r in all_results:

                        dec = r.get('decision', '')
                        if dec == 'Допущен':
                            r['decision'] = 'allowed'
                        elif 'предупреждением' in dec:
                            r['decision'] = 'warning'
                        elif dec == 'Не допущен':
                            r['decision'] = 'denied'

                        raw_date = r.get('date') or r.get('timestamp') or r.get('created_at') or r.get('test_date')
                        if raw_date:
                            parsed_dt = parse_datetime(str(raw_date))
                            if parsed_dt:

                                r['date'] = parsed_dt

                    stats = {
                        'total': total_weighted,
                        'allowed': allowed,
                        'warning': warning,
                        'denied': denied,
                        'avg_score': avg_score,
                        'results': all_results,
                        'meta': data.get('meta', {})
                    }
                else:
                    messages.error(request, '🛡️ Ошибка целостности: контрольная сумма не совпадает.')

        except json.JSONDecodeError:
            messages.error(request, '❌ Ошибка: Файл не является валидным JSON.')
        except Exception as e:
            messages.error(request, f'❌ Ошибка при обработке: {str(e)}')

    return render(request, 'users/roles/psychologist_statistics.html', {
        'stats': stats
    })

@login_required
@role_required('psychologist')
def export_data(request):

    import json
    import hashlib
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    from django.http import HttpResponse
    from django.utils import timezone
    from datetime import datetime, timedelta
    from io import BytesIO
    from django.db.models import Avg

    export_format = request.GET.get('format', 'excel')
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')

    results_qs = TestResult.objects.select_related(
        'session__user__profile',
        'session__test'
    ).prefetch_related(
        'session__answers__question',
        'session__answers__selected_answer',
        'scale_results__scale'
    ).order_by('calculated_at')

    if date_from:
        try:
            from_date = datetime.strptime(date_from, '%Y-%m-%d')
            results_qs = results_qs.filter(calculated_at__date__gte=from_date)
        except ValueError: pass
    if date_to:
        try:
            to_date = datetime.strptime(date_to, '%Y-%m-%d') + timedelta(days=1)
            results_qs = results_qs.filter(calculated_at__date__lt=to_date)
        except ValueError: pass

    total_results = results_qs.count()
    allowed_count = results_qs.filter(decision='allowed').count()
    warning_count = results_qs.filter(decision='warning').count()
    denied_count = results_qs.filter(decision='denied').count()
    avg_score_data = results_qs.aggregate(avg=Avg('total_score'))
    avg_score = round(avg_score_data['avg'] or 0, 2)

    export_results = []
    for res in results_qs:

        user_uuid = getattr(res.session.user.profile, 'user_uuid', None)
        uuid_str = str(user_uuid) if user_uuid else f"user_{res.session.user.id}"

        answers_parts = []

        session_answers = list(res.session.answers.all().select_related('question', 'selected_answer'))

        if not session_answers:
            answers_parts.append("⚠️ Ответы не найдены (сессия пуста или автосброс)")
        else:
            for sa in session_answers:
                if not sa.question:
                    continue

                q_text = sa.question.text[:40] + "..." if len(sa.question.text) > 40 else sa.question.text

                if sa.selected_answer:
                    ans_text = sa.selected_answer.text
                else:

                    if sa.question.question_type == 'reaction':
                        ans_text = f"⏱️ Реакция: {sa.response_time_ms} мс"
                    else:
                        ans_text = "Пропущено"

                answers_parts.append(f"{q_text}: {ans_text}")

        scales_parts = []
        if res.session.test.test_type == 'scale':

            for sr in list(res.scale_results.all().select_related('scale')):
                scales_parts.append(f"{sr.scale.name}: {sr.score} ({sr.interpretation})")

        export_results.append({
            'uuid': uuid_str,
            'date': res.calculated_at,
            'test_title': res.session.test.title,
            'test_type': res.session.test.get_test_type_display(),
            'score': res.total_score,
            'decision': res.get_decision_display(),
            'answers': '\n'.join(answers_parts),
            'scales': '\n'.join(scales_parts) if scales_parts else 'Н/Д'
        })

    if export_format == 'excel':
        wb = Workbook()
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="7653F2", end_color="7653F2", fill_type="solid")
        wrap_align = Alignment(wrap_text=True, vertical='top')

        ws_summary = wb.active
        ws_summary.title = "Статистика"

        period_text = ""
        if date_from and date_to: period_text = f" за период с {date_from} по {date_to}"
        elif date_from: period_text = f" с {date_from}"
        elif date_to: period_text = f" по {date_to}"

        summary_data = [
            [f'СТАТИСТИКА ТЕСТИРОВАНИЙ{period_text}'],
            [f'Дата формирования: {timezone.now().strftime("%d.%m.%Y %H:%M")}'],
            [f'Экспортировал: {request.user.username}'],
            [],
            ['ОБЩИЕ ПОКАЗАТЕЛИ'],
            ['Всего результатов', total_results],
            ['Средний балл', avg_score],
            [],
            ['РАСПРЕДЕЛЕНИЕ РЕШЕНИЙ'],
            ['Допущено', allowed_count, f'{round((allowed_count / total_results * 100), 1) if total_results > 0 else 0}%'],
            ['С предупреждением', warning_count, f'{round((warning_count / total_results * 100), 1) if total_results > 0 else 0}%'],
            ['Не допущено', denied_count, f'{round((denied_count / total_results * 100), 1) if total_results > 0 else 0}%'],
        ]

        for r_idx, row in enumerate(summary_data, 1):
            for c_idx, val in enumerate(row, 1):
                cell = ws_summary.cell(row=r_idx, column=c_idx, value=val)
                if r_idx in [5, 9]:
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.alignment = Alignment(horizontal='center')

        ws_details = wb.create_sheet("Результаты тестирований")
        headers = ['UUID сотрудника', 'Дата и время', 'Название теста', 'Тип теста', 'Итоговый балл', 'Решение', 'Выбранные ответы', 'Результаты по шкалам']
        ws_details.append(headers)

        for c_idx, cell in enumerate(ws_details[1], 1):
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center')

        for item in export_results:
            ws_details.append([
                str(item['uuid']),
                item['date'].strftime('%d.%m.%Y %H:%M'),
                item['test_title'],
                item['test_type'],
                float(item['score']),
                item['decision'],
                item['answers'],
                item['scales']
            ])

        for col in ws_details.columns:
            max_len = 0
            for cell in col:
                try:
                    if len(str(cell.value)) > max_len: max_len = len(str(cell.value))
                except: pass
            ws_details.column_dimensions[get_column_letter(col[0].column)].width = min(max_len + 2, 60)
            if col[0].column in [7, 8]:
                for cell in col: cell.alignment = wrap_align

        buffer = BytesIO()
        wb.save(buffer)
        buffer.seek(0)

        filename = f'psychologist_report_{timezone.now().strftime("%Y%m%d_%H%M%S")}'
        if date_from: filename += f'_{date_from}'
        if date_to: filename += f'_{date_to}'
        filename += '.xlsx'

        response = HttpResponse(buffer.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'

        log_audit_action(user=request.user, action='export_data', object_type='Report', object_name='Psychologist_Excel', request=request)
        messages.success(request, f'Отчёт сформирован ({total_results} записей)')
        return response

    elif export_format == 'json':
        payload = {
            'meta': {
                'exported_at': timezone.now().isoformat(),
                'exported_by': request.user.username,
                'period': {'from': date_from, 'to': date_to}
            },
            'summary': {
                'total_results': total_results,
                'allowed': allowed_count,
                'warning': warning_count,
                'denied': denied_count,
                'average_score': avg_score
            },
            'results': export_results
        }

        json_str = json.dumps(payload, ensure_ascii=False, indent=2, default=str)
        checksum = hashlib.sha256(json_str.encode('utf-8')).hexdigest()
        payload['_checksum_sha256'] = checksum

        response = HttpResponse(json.dumps(payload, ensure_ascii=False, indent=2, default=str).encode('utf-8'), content_type='application/json')
        filename = f'psychologist_report_{timezone.now().strftime("%Y%m%d_%H%M%S")}.json'
        response['Content-Disposition'] = f'attachment; filename="{filename}"'

        log_audit_action(user=request.user, action='export_data', object_type='Report', object_name='Psychologist_JSON', request=request)
        messages.success(request, 'JSON отчёт сформирован с контрольной суммой')
        return response

    else:
        messages.error(request, 'Неподдерживаемый формат')
        return redirect('psychologist_dash')
    
@login_required
@role_required('admin')
def approve_weight_coef(request, coef_id):

    from testing.models import WeightCoef

    if request.method == 'POST':
        coef = WeightCoef.objects.get(id=coef_id)
        coef.status = 'active'
        coef.reviewed_by = request.user
        coef.reviewed_at = timezone.now()
        coef.save()
        messages.success(request, f'Коэффициент "{coef.name}" одобрен')

    return redirect('admin_dash')

@login_required
@role_required('admin')
def reject_weight_coef(request, coef_id):

    from testing.models import WeightCoef

    if request.method == 'POST':
        coef = WeightCoef.objects.get(id=coef_id)
        coef.status = 'rejected'
        coef.reviewed_by = request.user
        coef.reviewed_at = timezone.now()
        coef.rejection_reason = request.POST.get('rejection_reason', '')
        coef.save()
        messages.success(request, f'Коэффициент "{coef.name}" отклонён')

    return redirect('admin_dash')

@login_required
@role_required('admin')
def approve_threshold(request, threshold_id):

    from testing.models import Threshold
    if request.method == 'POST':
        threshold = Threshold.objects.get(id=threshold_id)
        threshold.status = 'active'
        threshold.reviewed_by = request.user
        threshold.reviewed_at = timezone.now()
        threshold.save()
        messages.success(request, f'Параметр "{threshold.name}" одобрен')
    return redirect('admin_dash')

@login_required
@role_required('admin')
def reject_threshold(request, threshold_id):

    from testing.models import Threshold
    if request.method == 'POST':
        threshold = Threshold.objects.get(id=threshold_id)
        threshold.status = 'rejected'
        threshold.reviewed_by = request.user
        threshold.reviewed_at = timezone.now()
        threshold.rejection_reason = request.POST.get('rejection_reason', '')
        threshold.save()
        messages.success(request, f'Параметр "{threshold.name}" отклонён')
    return redirect('admin_dash')

@login_required
@role_required('admin')
def export_to_offline_contour(request):

    from testing.models import WeightCoef, Threshold, AgeNorm
    from users.models import UserRole, Role
    import json
    import hashlib

    allowed_roles = ['employee', 'psychologist', 'testing_coordinator', 'chief_psychologist']

    users_qs = User.objects.filter(
        is_active=True,
        userrole_set__role__name__in=allowed_roles
    ).select_related('profile').prefetch_related('userrole_set__role')

    users_data = []
    for user in users_qs:

        user_roles = list(user.userrole_set.filter(role__name__in=allowed_roles).values_list('role__name', flat=True))

        users_data.append({
            'username': user.username,
            'email': user.email,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'is_active': user.is_active,
            'password': user.password,
            'roles': user_roles,
            'date_joined': user.date_joined.isoformat() if user.date_joined else None,
            'last_login': user.last_login.isoformat() if user.last_login else None,
            'profile_data': {
            'user_uuid': str(user.profile.user_uuid) if hasattr(user, 'profile') and user.profile else None,
            } if hasattr(user, 'profile') else {}
        })

    tests_qs = Test.objects.filter(
        status='active',
        is_active=True
    ).prefetch_related('questions__answers').all()

    tests_data = []
    for test in tests_qs:
        questions_data = []
        for q in test.questions.all():
            answers_data = [
                {
                    'id': a.id,
                    'text': a.text,
                    'is_correct': a.is_correct,
                    'score': a.score
                } for a in q.answers.all()
            ]
            questions_data.append({
                'id': q.id,
                'text': q.text,
                'type': q.question_type,
                'answers': answers_data
            })
        tests_data.append({
            'id': test.id,
            'title': test.title,
            'description': test.description,
            'time_limit': test.time_limit,
            'questions_to_show': test.questions_to_show,
            'status': test.status,
            'questions': questions_data
        })

    coefs_data = [
        {'name': c.name, 'value': float(c.value)}
        for c in WeightCoef.objects.filter(status='active')
    ]

    thresholds_data = [
        {'name': t.name, 'value': t.value}
        for t in Threshold.objects.filter(status='active')
    ]

    norms_data = [
        {
            'age_from': n.age_from,
            'age_to': n.age_to,
            'norm_ms': n.norm_ms,
            'score': n.score if hasattr(n, 'score') else 0
        }
        for n in AgeNorm.objects.filter(status='active')
    ]

    print(f"DEBUG: Exported {len(norms_data)} active age norms")

    export_package = {
        'meta': {
            'version': '2.0',
            'export_date': timezone.now().isoformat(),
            'exported_by': request.user.username,
            'contour_transfer': 'online_to_offline'
        },
        'users': users_data,
        'tests': tests_data,
        'configuration': {
            'weight_coefs': coefs_data,
            'thresholds': thresholds_data,
            'age_norms': norms_data
        }
    }

    json_payload = json.dumps(export_package, ensure_ascii=False, indent=2)
    checksum = hashlib.sha256(json_payload.encode('utf-8')).hexdigest()
    export_package['_checksum_sha256'] = checksum

    response = HttpResponse(
        json.dumps(export_package, ensure_ascii=False, indent=2).encode('utf-8'),
        content_type='application/json; charset=utf-8'
    )
    filename = f"export_offline_contour_{timezone.now().strftime('%Y%m%d_%H%M%S')}.json"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    log_audit_action(
        user=request.user,
        action='export_contour',
        object_type='System',
        object_name='Offline_Contour_Export',
        request=request,
        details={
            'users_count': len(users_data),
            'tests_count': len(tests_data),
            'norms_count': len(norms_data),
            'checksum_preview': checksum[:16] + '...'
        }
    )

    messages.success(request,
                     f'Экспорт завершён: {len(users_data)} пользователей, {len(tests_data)} тестов, {len(norms_data)} нормативов')
    return response

@login_required
@role_required('admin')
def import_from_online_contour(request):

    if request.method == 'POST':
        uploaded_file = request.FILES.get('json_file')

        if not uploaded_file:
            messages.error(request, 'Ошибка: Файл не выбран')
            return redirect('admin_dash')

        try:

            file_content = uploaded_file.read().decode('utf-8')
            data = json.loads(file_content)

            imported_checksum = data.get('_checksum_sha256')
            payload_data = data.copy()
            if '_checksum_sha256' in payload_data:
                del payload_data['_checksum_sha256']

                payload_str = json.dumps(payload_data, ensure_ascii=False, indent=2)
                computed_checksum = hashlib.sha256(payload_str.encode('utf-8')).hexdigest()

                if imported_checksum != computed_checksum:
                    log_audit_action(
                        user=request.user, action='import_failed', object_type='System',
                        object_name='Import_Validation', request=request,
                        details={'reason': 'Checksum mismatch'}
                    )
                    messages.error(request, 'Ошибка: Целостность файла нарушена (неверная контрольная сумма)')
                    return redirect('admin_dash')

            users_imported = 0
            for user_data in data.get('users', []):
                username = user_data.get('username')
                if not username:
                    continue

                User.objects.update_or_create(
                    username=username,
                    defaults={
                        'email': user_data.get('email', ''),
                        'first_name': user_data.get('first_name', ''),
                        'last_name': user_data.get('last_name', ''),
                        'is_active': True,
                        'password': user_data.get('password', ''),
                    }
                )
                users_imported += 1

            config = data.get('configuration', {})

            coefs_imported = 0
            for coef in config.get('weight_coefs', []):
                if 'name' in coef and 'value' in coef:
                    WeightCoef.objects.update_or_create(
                        name=coef['name'],
                        defaults={
                            'value': coef['value'],
                            'status': 'active',
                            'valid_from': date.today(),
                        }
                    )
                    coefs_imported += 1

            thresholds_imported = 0
            for thr in config.get('thresholds', []):
                if 'name' in thr and 'value' in thr:

                    existing = Threshold.objects.filter(name=thr['name']).first()
                    if existing:
                        existing.value = thr['value']
                        existing.status = 'active'
                        existing.save()
                    else:
                        Threshold.objects.create(
                            name=thr['name'],
                            value=thr['value'],
                            status='active'
                        )
                    thresholds_imported += 1

            norms_imported = 0
            norms_list = config.get('age_norms', [])

            for norm in norms_list:
                if 'age_from' not in norm or 'age_to' not in norm:
                    continue

                norm_value = norm.get('norm_ms', norm.get('time_limit', norm.get('value', 0)))
                score_value = norm.get('score', norm_value)

                try:
                    AgeNorm.objects.update_or_create(
                        age_from=int(norm['age_from']),
                        age_to=int(norm['age_to']),
                        defaults={
                            'norm_ms': int(norm_value),
                            'score': int(score_value),
                            'status': 'active'
                        }
                    )
                    norms_imported += 1
                except Exception as e:
                    print(f"Ошибка импорта норматива: {e}")

            tests_imported = 0
            questions_imported = 0
            answers_imported = 0

            for test_data in data.get('tests', []):
                if 'title' not in test_data:
                    messages.warning(request, f'Пропущен тест без названия')
                    continue

                test_title = test_data['title']
                test_id = test_data.get('id')

                if test_id:
                    test, created = Test.objects.update_or_create(
                        id=test_id,
                        defaults={
                            'title': test_title,
                            'description': test_data.get('description', ''),
                            'time_limit': test_data.get('time_limit'),
                            'questions_to_show': test_data.get('questions_to_show', 0),
                            'status': 'active',
                            'is_active': True,
                        }
                    )
                    if created:
                        test.created_by = request.user
                        test.save()
                else:
                    test, created = Test.objects.get_or_create(
                        title=test_title,
                        defaults={
                            'description': test_data.get('description', ''),
                            'time_limit': test_data.get('time_limit'),
                            'questions_to_show': test_data.get('questions_to_show', 0),
                            'status': 'active',
                            'is_active': True,
                            'created_by': request.user
                        }
                    )
                    if not created:
                        test.description = test_data.get('description', '')
                        test.time_limit = test_data.get('time_limit')
                        test.questions_to_show = test_data.get('questions_to_show', 0)
                        test.status = 'active'
                        test.is_active = True
                        test.save()

                tests_imported += 1

                for q_data in test_data.get('questions', []):
                    if 'text' not in q_data:
                        continue

                    question_text = q_data['text']
                    question_id = q_data.get('id')

                    if question_id:
                        question, _ = Question.objects.update_or_create(
                            id=question_id,
                            defaults={
                                'test': test,
                                'text': question_text,
                                'question_type': q_data.get('type', 'single')
                            }
                        )
                    else:
                        question, created_q = Question.objects.get_or_create(
                            test=test,
                            text=question_text,
                            defaults={'question_type': q_data.get('type', 'single')}
                        )

                    questions_imported += 1

                    Answer.objects.filter(question=question).delete()
                    for a_data in q_data.get('answers', []):
                        if 'text' not in a_data:
                            continue
                        Answer.objects.create(
                            question=question,
                            text=a_data['text'],
                            score=a_data.get('score', 0),
                            is_correct=a_data.get('is_correct', False)
                        )
                        answers_imported += 1

            log_audit_action(
                user=request.user, action='import_data', object_type='System',
                object_name='Import_Online_Contour', request=request,
                details={
                    'users_count': users_imported,
                    'tests_count': tests_imported,
                    'questions_count': questions_imported,
                    'answers_count': answers_imported,
                    'coefs_count': coefs_imported,
                    'thresholds_count': thresholds_imported,
                    'norms_count': norms_imported,
                    'result': 'success'
                }
            )

            messages.success(
                request,
                f'✅ Импорт завершен! '
                f'Пользователей: {users_imported}, '
                f'Тестов: {tests_imported}, '
                f'Вопросов: {questions_imported}, '
                f'Ответов: {answers_imported}, '
                f'Нормативов: {norms_imported}'
            )

        except json.JSONDecodeError:
            messages.error(request, 'Ошибка: Невозможно прочитать файл (невалидный JSON)')
        except KeyError as e:
            messages.error(request, f'Ошибка структуры файла: отсутствует поле {str(e)}')
        except Exception as e:
            messages.error(request, f'Ошибка при импорте: {str(e)}')

    return redirect('admin_dash')
import os
import shutil
from django.conf import settings
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile

@login_required
@role_required('admin')
def create_backup(request):

    from django.utils import timezone

    db_path = settings.DATABASES['default']['NAME']

    if os.path.exists(db_path):

        now_local = timezone.localtime(timezone.now())
        filename = f"psycho_test_backup_{now_local.strftime('%Y-%m-%d_%H-%M-%S')}.sqlite3"

        log_audit_action(
            user=request.user,
            action='backup_created',
            object_type='Database',
            object_name='System Backup',
            request=request
        )

        with open(db_path, 'rb') as f:
            response = HttpResponse(f.read(), content_type='application/x-sqlite3')
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response
    else:
        messages.error(request, 'Файл базы данных не найден!')
        return redirect('admin_dash')

@login_required
@role_required('admin')
def restore_backup(request):

    if request.method == 'POST':
        backup_file = request.FILES.get('backup_file')
        if backup_file:
            try:
                db_path = settings.DATABASES['default']['NAME']

                temp_path = os.path.join(os.path.dirname(db_path), 'temp_restore.sqlite3')
                with open(temp_path, 'wb+') as destination:
                    for chunk in backup_file.chunks():
                        destination.write(chunk)

                from django.db import connection
                connection.close()

                shutil.copy2(temp_path, db_path)
                os.remove(temp_path)

                log_audit_action(
                    user=request.user,
                    action='backup_restored',
                    object_type='Database',
                    object_name='System Restore',
                    request=request
                )

                messages.success(request, 'База данных успешно восстановлена! Пожалуйста, обновите страницу.')
            except Exception as e:
                messages.error(request, f'Ошибка при восстановлении: {str(e)}')
        else:
            messages.error(request, 'Файл не выбран')

    return redirect('admin_dash')

@login_required
@role_required('hr_head')
def hr_head_dash(request):
    from django.db.models import Count, Q, Avg
    from datetime import timedelta
    from .models import User, UserRole

    total_applicants = User.objects.filter(userrole_set__role__name='applicant').distinct().count()

    month_ago = timezone.now() - timedelta(days=30)
    recent_results = TestResult.objects.filter(
        session__user__userrole_set__role__name='applicant',
        calculated_at__gte=month_ago
    ).select_related('session__user', 'session__test').order_by('-calculated_at')

    stats = recent_results.aggregate(
        total=Count('id'),
        allowed=Count('id', filter=Q(decision='allowed')),
        warning=Count('id', filter=Q(decision='warning')),
        denied=Count('id', filter=Q(decision='denied')),
        avg_score=Avg('total_score')
    )

    top_tests = Test.objects.annotate(
        results_count=Count('testsession__testresult',
                            filter=Q(testsession__testresult__calculated_at__gte=month_ago) & Q(testsession__testresult__session__user__userrole_set__role__name='applicant'))
    ).order_by('-results_count')[:5]

    latest_results = recent_results[:10]

    hr_staff = User.objects.filter(
        userrole_set__role__name='hr_specialist'
    ).select_related('profile').distinct().order_by('-last_login')

    total_res = stats['total'] or 0
    allowed_res = stats['allowed'] or 0
    warning_res = stats['warning'] or 0
    denied_res = stats['denied'] or 0

    allowed_percent = round((allowed_res / total_res * 100), 1) if total_res > 0 else 0
    warning_percent = round((warning_res / total_res * 100), 1) if total_res > 0 else 0
    denied_percent = round((denied_res / total_res * 100), 1) if total_res > 0 else 0

    context = {
        'total_applicants': total_applicants,
        'stats': stats,
        'total_results': total_res,
        'allowed_count': allowed_res,
        'warning_count': warning_res,
        'denied_count': denied_res,
        'allowed_percent': allowed_percent,
        'warning_percent': warning_percent,
        'denied_percent': denied_percent,
        'avg_score': round(stats['avg_score'] or 0, 1),
        'top_tests': top_tests,
        'latest_results': latest_results,
        'hr_staff': hr_staff,
    }

    return render(request, 'users/roles/hr_head_dash.html', context)

@login_required
@role_required('hr_head')
def export_hr_report(request):

    from django.http import HttpResponse
    from django.utils import timezone
    from datetime import datetime, timedelta
    import csv
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    from testing.models import TestResult
    from .models import AuditLog

    export_format = request.GET.get('format', 'excel')
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')

    results_qs = TestResult.objects.filter(
        session__user__userrole_set__role__name='applicant'
    ).select_related('session__user', 'session__test').order_by('-calculated_at')

    if date_from:
        try:
            from_date = datetime.strptime(date_from, '%Y-%m-%d')
            results_qs = results_qs.filter(calculated_at__date__gte=from_date)
        except ValueError:
            pass

    if date_to:
        try:
            to_date = datetime.strptime(date_to, '%Y-%m-%d') + timedelta(days=1)
            results_qs = results_qs.filter(calculated_at__date__lt=to_date)
        except ValueError:
            pass

    results = list(results_qs)

    headers = ['Дата', 'ФИО Соискателя', 'HR-менеджер', 'Название теста', 'Итоговый балл', 'Решение']

    if export_format == 'csv':
        response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
        response['Content-Disposition'] = f'attachment; filename="hr_report_{timezone.now().strftime("%Y%m%d")}.csv"'

        writer = csv.writer(response, delimiter=';', quoting=csv.QUOTE_ALL)
        writer.writerow(headers)

        for r in results:

            applicant_name = r.session.user.get_full_name() or r.session.user.username

            hr_user = None
            try:

                log_entry = AuditLog.objects.filter(
                    action='invitation_sent',
                    object_id=r.session.test.id,
                    details__icontains=r.session.user.email
                ).order_by('-timestamp').first()

                if log_entry:
                    hr_user = log_entry.user.get_full_name() or log_entry.user.username
            except:
                pass

            hr_name = hr_user or "Не указан (быстрая регистрация)"

            writer.writerow([
                r.calculated_at.strftime('%d.%m.%Y %H:%M'),
                applicant_name,
                hr_name,
                r.session.test.title,
                r.total_score,
                r.get_decision_display()
            ])
        return response

    else:
        wb = Workbook()
        ws = wb.active
        ws.title = "Отчет HR"

        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="4BD17D", end_color="4BD17D", fill_type="solid")

        ws.append(headers)
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center')

        for r in results:

            applicant_name = r.session.user.get_full_name() or r.session.user.username

            hr_name = "Не указан"
            try:
                log_entry = AuditLog.objects.filter(
                    action='invitation_sent',
                    object_id=r.session.test.id,
                    details__icontains=r.session.user.email
                ).order_by('-timestamp').first()
                if log_entry:
                    hr_name = log_entry.user.get_full_name() or log_entry.user.username
            except:
                pass

            ws.append([
                r.calculated_at.strftime('%d.%m.%Y %H:%M'),
                applicant_name,
                hr_name,
                r.session.test.title,
                r.total_score,
                r.get_decision_display()
            ])

        for column in ws.columns:
            max_length = 0
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = (max_length + 2)
            ws.column_dimensions[get_column_letter(column[0].column)].width = min(adjusted_width, 40)

        response = HttpResponse(
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = f'attachment; filename="hr_report_{timezone.now().strftime("%Y%m%d")}.xlsx"'
        wb.save(response)
        return response

@login_required
@role_required('hr_head')
def hr_summary_report(request):

    from django.http import HttpResponse
    from django.utils import timezone
    from django.db.models import Count, Avg, Q
    from testing.models import TestResult

    today = timezone.now().date()
    stats = TestResult.objects.filter(
        session__user__userrole_set__role__name='applicant',
        calculated_at__date=today
    ).aggregate(
        total=Count('id'),
        allowed=Count('id', filter=Q(decision='allowed')),
        warning=Count('id', filter=Q(decision='warning')),
        denied=Count('id', filter=Q(decision='denied')),
        avg_score=Avg('total_score')
    )

    lines = [
        f"СВОДНЫЙ ОТЧЕТ HR-ОТДЕЛА ЗА {today}",
        f"Сформирован: {timezone.now().strftime('%d.%m.%Y %H:%M')}",
        "=" * 40,
        f"Всего тестирований: {stats['total'] or 0}",
        f"✅ Допущено: {stats['allowed'] or 0}",
        f"⚠️ С предупреждением: {stats['warning'] or 0}",
        f"❌ Не допущено: {stats['denied'] or 0}",
        f"📈 Средний балл: {round(stats['avg_score'] or 0, 1)}",
        "=" * 40,
        "Отчет сформирован автоматически системой «ПсихоКонтроль-АЭС»"
    ]

    response = HttpResponse('\n'.join(lines), content_type='text/plain; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="hr_summary_{today}.txt"'
    return response

@login_required
@role_required('testing_coordinator')
def test_coordinator_dash(request):

    from django.db.models import Count, Q
    from users.models import AuditLog

    today = timezone.now().date()

    sessions = TestSession.objects.filter(
        started_at__date=today,
        status='completed'
    ).select_related('user', 'test', 'testresult').order_by('-started_at')[:20]

    results = TestResult.objects.filter(
        session__started_at__date=today,
        session__test__title__icontains='см'
    )

    counts = results.aggregate(
        allowed=Count('id', filter=Q(decision='allowed')),
        warning=Count('id', filter=Q(decision='warning')),
        denied=Count('id', filter=Q(decision='denied'))
    )

    audit_logs = AuditLog.objects.filter(
        timestamp__date=today
    ).select_related('user').order_by('-timestamp')[:50]

    context = {
        'today': today,
        'sessions': sessions,
        'completed_count': sessions.count(),
        'counts': counts,
        'shift_stats_only': True,
        'audit_logs': audit_logs,
    }

    return render(request, 'users/roles/test_coordinator_dash.html', context)

@login_required
@role_required('testing_coordinator')
def generate_shift_report(request):

    today = timezone.now().date()

    results = TestResult.objects.filter(
        session__started_at__date=today
    ).select_related('session__user', 'session__test').order_by('session__started_at')

    report_lines = [
        f"СМЕННЫЙ ОТЧЕТ ЗА {today.strftime('%d.%m.%Y')}",
        f"Сформирован: {timezone.now().strftime('%H:%M:%S')}",
        f"Ответственный: {request.user.get_full_name() or request.user.username}",
        "=" * 50,
        f"Всего сессий: {results.count()}",
        f"✅ Допущено: {results.filter(decision='allowed').count()}",
        f"⚠️ С предупреждением: {results.filter(decision='warning').count()}",
        f"❌ Не допущено: {results.filter(decision='denied').count()}",
        "=" * 50,
        "ДЕТАЛИЗАЦИЯ ПО СОТРУДНИКАМ:",
        "-" * 50
    ]

    for r in results:
        employee_name = r.session.user.get_full_name() or r.session.user.username
        report_lines.append(
            f"- {employee_name} | {r.session.test.title} | {r.decision} ({r.total_score} б.) | {r.session.started_at.strftime('%H:%M')}"
        )

    report_lines.append("=" * 50)
    report_lines.append("Отчет сформирован автоматически системой «ПсихоКонтроль-АЭС»")

    response = HttpResponse('\n'.join(report_lines), content_type='text/plain; charset=utf-8')
    filename = f"shift_report_{today.strftime('%Y-%m-%d')}.txt"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    log_audit_action(
        user=request.user,
        action='shift_report_generated',
        object_type='Report',
        object_name=filename,
        request=request,
        details={'date': str(today), 'records_count': results.count()}
    )

    return response

@login_required
@role_required('hr_specialist')
def hr_dash(request):
    from django.db.models import Q
    search = request.GET.get('search', '')

    tests = Test.objects.filter(status='active', is_active=True)

    qs = TestResult.objects.filter(
        session__user__userrole_set__role__name='applicant'
    ).select_related('session__user', 'session__test').order_by('-calculated_at')

    if search:
        qs = qs.filter(
            Q(session__user__username__icontains=search) |
            Q(session__user__first_name__icontains=search) |
            Q(session__user__last_name__icontains=search)
        )

    context = {
        'tests': tests,
        'results': qs[:30],
        'search': search,
    }
    return render(request, 'users/roles/hr_dash.html', context)

from django.core.signing import Signer, BadSignature, SignatureExpired
from django.utils import timezone
from datetime import timedelta

from urllib.parse import quote

@login_required
@role_required('hr_specialist')
def create_invitation(request):

    if request.method == 'POST':
        test_id = request.POST.get('test_id')
        email = request.POST.get('email')
        vacancy = request.POST.get('vacancy')
        expiry_days = int(request.POST.get('expiry_days', 7))

        try:
            test = get_object_or_404(Test, id=test_id, status='active', is_active=True)

            from django.core.signing import TimestampSigner
            signer = TimestampSigner()
            token = signer.sign(f"{email}:{test.id}")

            invite_link = request.build_absolute_uri(
                f'/users/applicant/quick-register/?token={token}'
            )

            try:
                from django.core.mail import send_mail
                from django.conf import settings

                subject = f'Приглашение на тестирование - {vacancy}'
                message = (
                    f'Здравствуйте!\n\n'
                    f'Вы приглашены пройти тестирование на вакансию "{vacancy}".\n\n'
                    f'Тест: {test.title}\n'
                    f'Перейдите по ссылке: {invite_link}\n\n'
                    f'Ссылка действительна в течение {expiry_days} дней.'
                )

                send_mail(
                    subject=subject,
                    message=message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[email],
                    fail_silently=False,
                )

                messages.success(
                    request,
                    f'✅ Приглашение отправлено на email: {email}<br>'
                    f'<strong>Тест:</strong> {test.title}<br>'
                    f'<strong>Вакансия:</strong> {vacancy}<br>'
                    f'<strong>Срок действия:</strong> {expiry_days} дн.'
                )

            except Exception as email_error:

                messages.warning(
                    request,
                    f'⚠️ Email не отправлен: {str(email_error)}<br>'
                    f'Отправьте эту ссылку вручную: <a href="{invite_link}" target="_blank">{invite_link}</a>',
                    extra_tags='safe'
                )

            log_audit_action(
                user=request.user,
                action='invitation_sent',
                object_type='Test',
                object_id=test.id,
                object_name=test.title,
                request=request,
                details={'email': email, 'vacancy': vacancy, 'expiry_days': expiry_days}
            )

        except Exception as e:
            messages.error(request, f'❌ Ошибка: {str(e)}')

    return redirect('hr_dash')

@login_required
@role_required('hr_specialist')
def view_applicant_details(request, user_id):

    applicant = get_object_or_404(User, id=user_id)

    results = TestResult.objects.filter(
        session__user=applicant
    ).select_related('session__test', 'session').order_by('-calculated_at')

    results_with_answers = []

    for result in results:

        session_answers = SessionAnswer.objects.filter(
            session=result.session
        ).select_related('question', 'selected_answer').order_by('question__id')

        answers_with_options = []
        for sa in session_answers:

            all_options = Answer.objects.filter(question=sa.question)

            answers_with_options.append({
                'session_answer': sa,
                'all_options': all_options,
            })

        scale_results = result.scale_results.select_related('scale').all()

        results_with_answers.append({
            'result': result,
            'answers': answers_with_options,
            'scale_results': scale_results,
        })

    context = {
        'applicant': applicant,
        'results_with_answers': results_with_answers,
    }

    return render(request, 'users/applicant_details.html', context)

def quick_register(request):

    from django.core.signing import TimestampSigner, BadSignature, SignatureExpired
    from datetime import timedelta
    from django.contrib.auth import login as auth_login
    import secrets

    token = request.GET.get('token')
    if not token:
        messages.error(request, '❌ Ссылка недействительна')
        return redirect('login')

    try:
        signer = TimestampSigner()
        data = signer.unsign(token, max_age=timedelta(days=7))
        email, test_id = data.split(':')

        test = get_object_or_404(Test, id=test_id, status='active', is_active=True)
        user = User.objects.filter(email=email).first()

        if request.method == 'POST':
            first_name = request.POST.get('first_name', '').strip()

            if not user:

                hidden_password = secrets.token_urlsafe(16)
                user = User.objects.create_user(
                    username=email,
                    email=email,
                    password=hidden_password,
                    first_name=first_name
                )
                try:
                    from users.models import Role, UserRole
                    role = Role.objects.get(name='applicant')
                    UserRole.objects.create(user=user, role=role)
                except:
                    pass
                messages.success(request, f'✅ Данные приняты. Добро пожаловать, {first_name}!')
            else:
                messages.info(request, f'👋 Вы уже проходили тест. Запускаем заново.')

            auth_login(request, user)
            return redirect('test_warning', test_id=test.id)

        return render(request, 'users/quick_register.html', {
            'email': email,
            'test': test,
            'user_exists': user is not None
        })

    except SignatureExpired:
        messages.error(request, '❌ Ссылка устарела (более 7 дней). Запросите новую у HR.')
        return redirect('login')
    except BadSignature:
        messages.error(request, '❌ Ссылка повреждена или недействительна.')
        return redirect('login')
    except Exception as e:
        messages.error(request, f'❌ Ошибка системы: {str(e)}')
        return redirect('login')

@login_required
@role_required('psychologist')
def psychologist_dash(request):

    from django.db.models import Count, Q
    from datetime import timedelta

    recent_results = TestResult.objects.filter(
        session__user__userrole_set__role__name='employee'
    ).select_related(
        'session__user',
        'session__test'
    ).order_by('-calculated_at')[:10]

    today = timezone.now().date()
    today_stats = TestResult.objects.filter(
        session__user__userrole_set__role__name='employee',
        calculated_at__date=today
    ).aggregate(
        total=Count('id'),
        allowed=Count('id', filter=Q(decision='allowed')),
        warning=Count('id', filter=Q(decision='warning')),
        denied=Count('id', filter=Q(decision='denied'))
    )

    context = {
        'recent_results': recent_results,
        'today_stats': today_stats,
        'today': today,
    }
    return render(request, 'users/roles/psychologist_dash.html', context)

@login_required
@role_required('psychologist')
def psychologist_detailed_results(request):

    from django.db.models import Q

    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    employee_filter = request.GET.get('employee')
    test_type_filter = request.GET.get('test_type')
    decision_filter = request.GET.get('decision')

    sort_by = request.GET.get('sort', '-calculated_at')

    results_qs = TestResult.objects.filter(
        session__user__userrole_set__role__name='employee'
    ).select_related(
        'session__user',
        'session__test'
    ).prefetch_related(
        'session__answers',
        'session__answers__question',
        'session__answers__selected_answer'
    )

    if date_from:
        results_qs = results_qs.filter(calculated_at__date__gte=date_from)
    if date_to:
        results_qs = results_qs.filter(calculated_at__date__lte=date_to)
    if employee_filter:
        results_qs = results_qs.filter(session__user_id=employee_filter)
    if test_type_filter:
        results_qs = results_qs.filter(session__test__test_type=test_type_filter)
    if decision_filter:
        results_qs = results_qs.filter(decision=decision_filter)

    results_qs = results_qs.order_by(sort_by)

    employees = User.objects.filter(
        userrole_set__role__name='employee'
    ).distinct().order_by('last_name', 'first_name')

    test_types = Test.objects.values_list('test_type', flat=True).distinct()

    context = {
        'results': results_qs,
        'employees': employees,
        'test_types': test_types,
        'date_from': date_from,
        'date_to': date_to,
        'employee_filter': employee_filter,
        'test_type_filter': test_type_filter,
        'decision_filter': decision_filter,
        'sort_by': sort_by,
    }
    return render(request, 'users/roles/psychologist_detailed_results.html', context)

@login_required
@role_required('psychologist')
def export_to_online_contour(request):

    import json
    import hashlib
    from datetime import datetime, timedelta
    from django.http import HttpResponse

    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')

    results_qs = TestResult.objects.filter(
        session__user__userrole_set__role__name='employee'
    ).select_related(
        'session__user',
        'session__test',
        'session__user__profile'
    ).prefetch_related(
        'session__answers',
        'session__answers__question',
        'session__answers__selected_answer'
    )

    if date_from:
        results_qs = results_qs.filter(calculated_at__date__gte=date_from)
    if date_to:
        results_qs = results_qs.filter(calculated_at__date__lte=date_to)

    export_data = {
        'meta': {
            'exported_at': timezone.now().isoformat(),
            'exported_by': request.user.username,
            'contour': 'offline_to_online',
            'date_from': date_from,
            'date_to': date_to,
            'total_records': results_qs.count(),
        },
        'results': []
    }

    for result in results_qs:

        user_uuid = getattr(result.session.user.profile, 'user_uuid', str(result.session.user.id))

        answers_data = []
        for sa in result.session.answers.all():

            all_options = list(sa.question.answers.values('id', 'text', 'score'))

            answers_data.append({
                'question_id': sa.question_id,
                'question_text': sa.question.text,
                'selected_answer_id': sa.selected_answer_id if sa.selected_answer else None,
                'selected_answer_text': sa.selected_answer.text if sa.selected_answer else None,
                'response_time_ms': sa.response_time_ms,
                'all_options': all_options,
            })

        export_data['results'].append({
            'user_uuid': user_uuid,
            'test_title': result.session.test.title,
            'test_type': result.session.test.test_type,
            'total_score': float(result.total_score),
            'decision': result.decision,
            'calculated_at': result.calculated_at.isoformat(),
            'answers': answers_data,
        })

    json_payload = json.dumps(export_data, ensure_ascii=False, indent=2)
    checksum = hashlib.sha256(json_payload.encode('utf-8')).hexdigest()
    export_data['_checksum_sha256'] = checksum

    response = HttpResponse(
        json.dumps(export_data, ensure_ascii=False, indent=2).encode('utf-8'),
        content_type='application/json; charset=utf-8'
    )

    filename = f"psychologist_export_{timezone.now().strftime('%Y%m%d_%H%M%S')}.json"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    log_audit_action(
        user=request.user,
        action='export_to_online_contour',
        object_type='Report',
        object_name=filename,
        request=request,
        details={'records_count': results_qs.count()}
    )

    return response

@login_required
@role_required('employee')
def emp_dash(request):

    from datetime import timedelta
    from testing.models import TestingSchedule, TestSession

    available_tests = Test.objects.filter(is_active=True, status='active')

    thirty_days_ago = timezone.now() - timedelta(days=30)
    my_results = TestResult.objects.filter(
        session__user=request.user,
        calculated_at__gte=thirty_days_ago
    ).order_by('-calculated_at').select_related('session__test')

    today_session = TestSession.objects.filter(
        user=request.user,
        started_at__date=timezone.now().date(),
        status='completed'
    ).first()

    now = timezone.now()
    today_date = now.date()
    print(f"\n=== ОТЛАДКА РАСПИСАНИЯ ===")
    print(f"Текущее время: {now}")
    print(f"Сегодня: {today_date}")
    print(f"Пользователь: {request.user.username} (ID: {request.user.id})")

    today_schedules = TestingSchedule.objects.filter(
        employee=request.user,
        scheduled_start__date=today_date,
        status__in=['scheduled', 'overdue', 'in_progress']
    ).order_by('scheduled_start')
    print(f"Найдено расписаний: {today_schedules.count()}")
    for s in today_schedules:
        print(f"  - Тест: {s.test.title}, Время: {s.scheduled_start}, Статус: {s.status}")

    completed_sessions = TestSession.objects.filter(
        user=request.user,
        started_at__date=today_date,
        status='completed'
    ).select_related('test')

    completed_by_test = {}
    for sess in completed_sessions:
        if sess.test_id not in completed_by_test:
            completed_by_test[sess.test_id] = []
        completed_by_test[sess.test_id].append(sess.started_at)

    show_schedule = True
    active_schedules = []

    if today_schedules.exists():
        earliest_test = today_schedules.first().scheduled_start

        if now >= earliest_test - timedelta(hours=1):
            show_schedule = True
            active_schedules = list(today_schedules)

            for sched in active_schedules:

                is_completed = False
                if sched.test_id in completed_by_test:
                    for completed_time in completed_by_test[sched.test_id]:
                        time_diff = abs((completed_time - sched.scheduled_start).total_seconds())
                        if time_diff <= 900:
                            is_completed = True
                            break

                sched.is_completed_today = is_completed
                sched.is_available_now = now >= sched.scheduled_start
                sched.deadline = sched.scheduled_start + timedelta(hours=1)
                sched.is_overdue = now > sched.deadline and not is_completed

    context = {
        'available_tests': available_tests,
        'my_results': my_results,
        'today_session': today_session,
        'show_schedule': show_schedule,
        'schedules': active_schedules,
    }

    return render(request, 'users/roles/emp_dash.html', context)

@login_required
@role_required('admin')
def user_management(request):

    from django.core.paginator import Paginator
    from django.db.models import Q
    from datetime import datetime

    users_qs = User.objects.select_related('profile').prefetch_related('userrole_set__role').all()

    search_query = request.GET.get('search', '')
    if search_query:

        date_obj = None
        for fmt in ['%d.%m.%Y', '%d-%m-%Y', '%d.%m.%y', '%d-%m-%y']:
            try:
                date_obj = datetime.strptime(search_query, fmt).date()
                break
            except ValueError:
                continue

        if date_obj:

            users_qs = users_qs.filter(
                Q(username__icontains=search_query) |
                Q(first_name__icontains=search_query) |
                Q(last_name__icontains=search_query) |
                Q(email__icontains=search_query) |
                Q(profile__birth_date=date_obj)
            ).distinct()
        else:

            users_qs = users_qs.filter(
                Q(username__icontains=search_query) |
                Q(first_name__icontains=search_query) |
                Q(last_name__icontains=search_query) |
                Q(email__icontains=search_query)
            ).distinct()

    role_filter = request.GET.get('role', '')
    if role_filter:
        users_qs = users_qs.filter(userrole_set__role__name=role_filter)

    status_filter = request.GET.get('status', '')
    if status_filter == 'active':
        users_qs = users_qs.filter(is_active=True)
    elif status_filter == 'inactive':
        users_qs = users_qs.filter(is_active=False)

    sort_by = request.GET.get('sort', '-date_joined')
    users_qs = users_qs.order_by(sort_by)

    paginator = Paginator(users_qs, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    from .models import UserRole
    all_roles = UserRole.objects.values_list('role__name', flat=True).distinct()

    user_birthdays = {}
    for user in users_qs:
        if hasattr(user, 'profile') and user.profile and user.profile.birth_date:
            user_birthdays[user.id] = user.profile.birth_date

    context = {
        'page_obj': page_obj,
        'total_users': users_qs.count(),
        'search_query': search_query,
        'role_filter': role_filter,
        'status_filter': status_filter,
        'sort_by': sort_by,
        'all_roles': all_roles,
        'user_birthdays': user_birthdays,
    }

    return render(request, 'users/user_management.html', context)

@login_required
@role_required('admin')
def add_user(request):

    if request.method == 'POST':

        email = request.POST.get('email')
        password = request.POST.get('password')
        role_name = request.POST.get('role')
        birth_date_str = request.POST.get('birth_date')

        pwd_errors = validate_password_complexity(password)
        if pwd_errors:
            for err in pwd_errors:
                messages.error(request, f"❌ Ошибка пароля: {err}")
            return redirect('admin_dash')

        user = User.objects.create_user(
            username=email,
            email=email,
            password=password
        )

        if role_name:
            try:
                role = Role.objects.get(name=role_name)
                UserRole.objects.create(user=user, role=role)
            except Role.DoesNotExist:
                pass

        if birth_date_str:
            from datetime import date
            try:
                birth_date = date.fromisoformat(birth_date_str)
                UserProfile.objects.create(user=user, birth_date=birth_date)
            except Exception as e:
                print(f"⚠️ Ошибка сохранения даты рождения: {e}")

        log_audit_action(
            user=request.user,
            action='user_created',
            object_type='User',
            object_id=user.id,
            object_name=email,
            request=request
        )

        messages.success(request, f'Пользователь с почтой "{email}" успешно добавлен')
        return redirect('admin_dash')

    return redirect('admin_dash')

from testing.models import AgeNorm
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages

@login_required
@role_required('admin')
def approve_age_norm(request, norm_id):

    if request.method == 'POST':
        norm = get_object_or_404(AgeNorm, id=norm_id)

        AgeNorm.objects.filter(
            age_from__lte=norm.age_to,
            age_to__gte=norm.age_from,
            status='active'
        ).delete() 

        norm.status = 'active'
        norm.reviewed_by = request.user
        norm.reviewed_at = timezone.now()
        norm.save()

        log_audit_action(
            user=request.user,
            action='norm_approved',
            object_type='AgeNorm',
            object_id=norm.id,
            object_name=f"Норматив {norm.age_from}-{norm.age_to}",
            request=request
        )

        messages.success(request,
                         f'Норматив для возраста {norm.age_from}-{norm.age_to} одобрен (старые нормативы деактивированы)')

    return redirect('admin_dash')

@login_required
@role_required('admin')
def reject_age_norm(request, norm_id):

    if request.method == 'POST':
        norm = get_object_or_404(AgeNorm, id=norm_id)
        norm.status = 'rejected'
        norm.reviewed_by = request.user
        norm.reviewed_at = timezone.now()
        norm.rejection_reason = request.POST.get('rejection_reason', '')
        norm.save()

        log_audit_action(
            user=request.user,
            action='norm_rejected',
            object_type='AgeNorm',
            object_id=norm.id,
            object_name=f"Норматив {norm.age_from}-{norm.age_to}",
            request=request,
            details={'reason': norm.rejection_reason}
        )
        messages.success(request, f'Норматив для возраста {norm.age_from}-{norm.age_to} отклонён')

    return redirect('admin_dash')

@login_required
@role_required('chief_psychologist')
def manage_scales(request):

    scales = Scale.objects.all().order_by('code')
    return render(request, 'testing/manage_scales.html', {'scales': scales})

@login_required
@role_required('chief_psychologist')
def add_scale(request):

    if request.method == 'POST':
        scale = Scale.objects.create(
            name=request.POST.get('name'),
            code=request.POST.get('code'),
            description=request.POST.get('description', ''),
            low_threshold=int(request.POST.get('low_threshold', 0)),
            high_threshold=int(request.POST.get('high_threshold', 100))
        )
        messages.success(request, f'Шкала "{scale.name}" создана')
        return redirect('manage_scales')
    return render(request, 'testing/add_scale.html')

@login_required
@role_required('chief_psychologist')
def edit_scale(request, scale_id):

    scale = get_object_or_404(Scale, id=scale_id)
    if request.method == 'POST':
        scale.name = request.POST.get('name')
        scale.code = request.POST.get('code')
        scale.description = request.POST.get('description', '')
        scale.low_threshold = int(request.POST.get('low_threshold', 0))
        scale.high_threshold = int(request.POST.get('high_threshold', 100))
        scale.save()
        messages.success(request, f'Шкала "{scale.name}" обновлена')
        return redirect('manage_scales')
    return render(request, 'testing/edit_scale.html', {'scale': scale})

@login_required
@role_required('chief_psychologist')
def delete_scale(request, scale_id):

    scale = get_object_or_404(Scale, id=scale_id)
    if request.method == 'POST':
        scale.delete()
        messages.success(request, f'Шкала "{scale.name}" удалена')
        return redirect('manage_scales')

@login_required
@role_required('testing_coordinator')
def schedule_list(request):

    from datetime import timedelta
    from django.db.models import Q

    now = timezone.now()
    overdue_threshold = now - timedelta(hours=1)

    TestingSchedule.objects.filter(
        status='scheduled',
        scheduled_start__lt=overdue_threshold
    ).update(status='overdue')

    today = timezone.now().date()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)

    employee_filter = request.GET.get('employee')
    status_filter = request.GET.get('status', 'all')

    schedules = TestingSchedule.objects.filter(
        scheduled_start__date__range=[week_start, week_end]
    ).select_related('employee', 'test', 'created_by', 'actual_session')

    if employee_filter:
        schedules = schedules.filter(employee_id=employee_filter)
    if status_filter != 'all':
        schedules = schedules.filter(status=status_filter)

    schedules_by_day = {}
    for day_offset in range(7):
        current_date = week_start + timedelta(days=day_offset)
        day_schedules = schedules.filter(scheduled_start__date=current_date).order_by('scheduled_start')
        if day_schedules:
            schedules_by_day[current_date] = day_schedules

    employees = User.objects.filter(
        userrole_set__role__name__in=['employee', 'applicant']
    ).order_by('last_name', 'first_name').distinct()

    stats = schedules.aggregate(
        total=Count('id'),
        scheduled=Count('id', filter=Q(status='scheduled')),
        overdue=Count('id', filter=Q(status='overdue')),
        completed=Count('id', filter=Q(status='completed')),
    )

    context = {
        'week_start': week_start,
        'week_end': week_end,
        'schedules_by_day': schedules_by_day,
        'employees': employees,
        'stats': stats,
        'selected_employee': employee_filter,
        'selected_status': status_filter,
        'today': today,
    }
    return render(request, 'users/roles/schedule_list.html', context)

@login_required
@role_required('testing_coordinator')
def schedule_add(request):

    from django import forms
    from datetime import datetime, timedelta

    if request.method == 'POST':
        employee_id = request.POST.get('employee')
        test_id = request.POST.get('test')
        scheduled_date = request.POST.get('scheduled_date')
        scheduled_time = request.POST.get('scheduled_time')
        notes = request.POST.get('notes', '')

        try:
            employee = User.objects.get(id=employee_id)
            test = Test.objects.get(id=test_id, status='active', is_active=True)

            start_dt = timezone.make_aware(
                datetime.strptime(f"{scheduled_date} {scheduled_time}", "%Y-%m-%d %H:%M")
            )

            schedule = TestingSchedule.objects.create(
                employee=employee,
                test=test,
                scheduled_start=start_dt,
                scheduled_end=start_dt + timedelta(hours=2),
                created_by=request.user,
                notes=notes
            )

            log_audit_action(
                user=request.user,
                action='schedule_created',
                object_type='TestingSchedule',
                object_id=schedule.id,
                object_name=str(schedule),
                request=request
            )

            messages.success(request, f'✅ Смена добавлена: {employee.get_full_name() or employee.username}')
            return redirect('schedule_list')

        except Exception as e:
            messages.error(request, f'❌ Ошибка: {str(e)}')

    employees = User.objects.filter(
        userrole_set__role__name__in=['employee', 'applicant']
    ).order_by('last_name', 'first_name').distinct()
    tests = Test.objects.filter(status='active', is_active=True)

    return render(request, 'users/roles/schedule_form.html', {
        'employees': employees,
        'tests': tests,
        'mode': 'add',
        'today': timezone.now(),
    })

@login_required
@role_required('testing_coordinator')
def schedule_delete(request, schedule_id):

    schedule = get_object_or_404(TestingSchedule, id=schedule_id)

    if request.method == 'POST':

        if schedule.status in ['in_progress', 'completed']:
            messages.error(request, '❌ Нельзя удалить активную или завершённую смену')
        else:
            schedule_name = str(schedule)
            schedule.delete()

            log_audit_action(
                user=request.user,
                action='schedule_deleted',
                object_type='TestingSchedule',
                object_id=schedule_id,
                object_name=schedule_name,
                request=request
            )
            messages.success(request, f'✅ Смена удалена: {schedule_name}')

        return redirect('schedule_list')

    return render(request, 'users/roles/schedule_confirm_delete.html', {'schedule': schedule})

@login_required
@role_required('testing_coordinator')
def schedule_bulk_add(request):

    from datetime import datetime, timedelta
    import json

    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            created_count = 0
            updated_count = 0
            deleted_count = 0

            for item in data.get('schedules', []):
                action = item.get('action', 'create')

                if action == 'delete' and item.get('id'):
                    TestingSchedule.objects.filter(id=item['id']).delete()
                    deleted_count += 1
                    continue

                employee = User.objects.get(id=item['employee_id'])
                test = Test.objects.get(id=item['test_id'])

                start_dt = timezone.make_aware(
                    datetime.strptime(f"{item['date']} {item['time']}", "%Y-%m-%d %H:%M")
                )

                if action == 'update' and item.get('id'):
                    schedule = TestingSchedule.objects.get(id=item['id'])
                    schedule.scheduled_start = start_dt
                    schedule.scheduled_end = start_dt + timedelta(hours=2)
                    schedule.test = test
                    schedule.notes = item.get('notes', '')
                    schedule.save()
                    updated_count += 1

                else:
                    TestingSchedule.objects.create(
                        employee=employee,
                        test=test,
                        scheduled_start=start_dt,
                        scheduled_end=start_dt + timedelta(hours=2),
                        created_by=request.user,
                        notes=item.get('notes', ''),
                        status = 'scheduled',
                    )
                    created_count += 1

            log_audit_action(
                user=request.user,
                action='bulk_schedule_updated',
                object_type='TestingSchedule',
                request=request,
                details={'created': created_count, 'updated': updated_count, 'deleted': deleted_count}
            )

            return JsonResponse({
                'success': True,
                'created': created_count,
                'updated': updated_count,
                'deleted': deleted_count
            })

        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=400)

    from datetime import timedelta as td

    today = timezone.now().date()
    week_start = today - td(days=today.weekday())
    week_end = week_start + td(days=6)

    employees = User.objects.filter(
        userrole_set__role__name__in=['employee', 'applicant']
    ).order_by('last_name', 'first_name').distinct()
    tests = Test.objects.filter(status='active', is_active=True)

    employees_data = []
    for emp in employees:
        name = emp.get_full_name() or emp.username
        employees_data.append({
            'id': emp.id,
            'name': name,
            'email': emp.email,
            'initial': name[0].upper() if name else '?'
        })

    existing_schedules = TestingSchedule.objects.filter(
        scheduled_start__date__range=[week_start, week_end]
    ).select_related('employee', 'test')

    existing_schedules_json = {}
    for schedule in existing_schedules:

        local_start = timezone.localtime(schedule.scheduled_start)

        emp_id = str(schedule.employee_id)
        if emp_id not in existing_schedules_json:
            existing_schedules_json[emp_id] = []

        existing_schedules_json[emp_id].append({
            'id': schedule.id,
            'employee_id': schedule.employee_id,
            'date': local_start.date().isoformat(),
            'time': local_start.strftime('%H:%M'),
            'test_id': schedule.test_id,
            'notes': schedule.notes or '',
            'status': schedule.status
        })

    week_days = []
    for i in range(7):
        day = week_start + td(days=i)
        week_days.append({
            'date_iso': day.isoformat(),
            'day_name': ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'][i],
            'full_date': day.strftime('%d.%m')
        })

    return render(request, 'users/roles/schedule_bulk_form.html', {
        'employees': json.dumps(employees_data, ensure_ascii=False),
        'tests': tests,
        'week_start': week_start,
        'week_end': week_end,
        'week_days': week_days,
        'existing_schedules_json': json.dumps(existing_schedules_json, ensure_ascii=False),
    })

@login_required
@role_required('testing_coordinator')
def test_coordinator_dash(request):

    from django.db.models import Count, Q
    from datetime import timedelta

    today = timezone.now().date()

    completed_sessions = TestSession.objects.filter(
        started_at__date=today,
        status='completed'
    ).select_related('user', 'test', 'testresult').order_by('-started_at')[:20]

    today_schedules = TestingSchedule.objects.filter(
        scheduled_start__date=today
    ).select_related('employee', 'test', 'actual_session').order_by('scheduled_start')

    overdue_today = [s for s in today_schedules if s.is_overdue()]

    results = TestResult.objects.filter(session__started_at__date=today)
    counts = results.aggregate(
        allowed=Count('id', filter=Q(decision='allowed')),
        warning=Count('id', filter=Q(decision='warning')),
        denied=Count('id', filter=Q(decision='denied'))
    )

    schedule_stats = TestingSchedule.objects.filter(
        scheduled_start__date=today
    ).aggregate(
        total=Count('id'),
        overdue=Count('id', filter=Q(status='overdue')),
        completed=Count('id', filter=Q(status='completed')),
    )

    context = {
        'today': today,
        'sessions': completed_sessions,
        'completed_count': completed_sessions.count(),
        'counts': counts,

        'today_schedules': today_schedules,
        'overdue_schedules': overdue_today,
        'schedule_stats': schedule_stats,
    }
    return render(request, 'users/roles/test_coordinator_dash.html', context)

@login_required
@role_required('testing_coordinator')
def check_overdue_ajax(request):

    from users.utils import check_and_mark_overdue_schedules

    if request.method == 'POST':
        try:
            overdue_count = check_and_mark_overdue_schedules()

            return JsonResponse({
                'success': True,
                'overdue_count': overdue_count
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)

    return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.utils import timezone
from django.db import transaction
from testing.models import TerminalSession
import hashlib

import hashlib
import re
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.utils import timezone
from django.db import transaction, models
from django.conf import settings
from testing.models import TerminalSession

logger = logging.getLogger(__name__)

@require_POST
def terminal_heartbeat(request):
    """
    Эндпоинт для получения "сердцебиения" от терминала.
    Вызывается каждые 30 секунд с активного терминала.
    """

    terminal_id = request.POST.get('terminal_id') or request.headers.get('X-Terminal-ID', '').strip()
    if not terminal_id:
        return JsonResponse({'error': 'terminal_id обязателен'}, status=400)

    terminal_name = request.POST.get('terminal_name', '').strip()
    user_id = request.POST.get('user_id')

    allowed_roles = ['employee', 'testing_coordinator', 'psychologist', 'admin', 'hr']
    user_role = None

    if request.user.is_authenticated:

        if hasattr(request.user, 'role') and request.user.role:
            user_role = request.user.role
        elif hasattr(request.user, 'userrole_set'):
            user_role_obj = request.user.userrole_set.first()
            if user_role_obj and hasattr(user_role_obj, 'role'):
                user_role = user_role_obj.role.name

    if not user_role or user_role not in allowed_roles:
        logger.warning(
            f"🚫 Heartbeat denied: user={getattr(request.user, 'username', 'anon')}, "
            f"role={user_role}, ip={request.META.get('REMOTE_ADDR')}"
        )
        return JsonResponse({
            'error': f'Роль "{user_role}" не имеет права отслеживания',
            'allowed_roles': allowed_roles
        }, status=403)

    if terminal_id == 'auto':
        ip = request.META.get('REMOTE_ADDR', '127.0.0.1')
        ua = request.META.get('HTTP_USER_AGENT', '')
        terminal_id = hashlib.sha256(f"{ip}:{ua}".encode()).hexdigest()[:16]

    with transaction.atomic():
        terminal, created = TerminalSession.objects.get_or_create(
            terminal_id=terminal_id,
            defaults={
                'terminal_name': '',
                'ip_address': request.META.get('REMOTE_ADDR'),
                'user_agent': request.META.get('HTTP_USER_AGENT', '')[:255],
            }
        )

        if terminal_name:
            final_name = terminal_name
        elif not terminal.terminal_name and getattr(settings, 'TERMINAL_AUTO_NAME', False):
            last = TerminalSession.objects.filter(
                terminal_name__regex=r'^Терминал #\d+$'
            ).aggregate(max_name=models.Max('terminal_name'))['max_name']
            next_num = 1
            if last:
                match = re.search(r'#(\d+)', last)
                if match:
                    next_num = int(match.group(1)) + 1
            final_name = f'Терминал #{next_num}'
        else:
            final_name = terminal.terminal_name or 'Неизвестный терминал'

        update_fields = ['terminal_name', 'ip_address', 'last_heartbeat', 'is_active']
        terminal.terminal_name = final_name
        terminal.ip_address = request.META.get('REMOTE_ADDR')
        terminal.last_heartbeat = timezone.now()
        terminal.is_active = True

        if user_id:
            terminal.user_id = user_id
            update_fields.append('user_id')

        terminal.save(update_fields=update_fields)

    return JsonResponse({
        'success': True,
        'terminal_id': terminal.terminal_id,
        'terminal_name': terminal.terminal_name,
        'status': 'active' if terminal.is_recently_active else 'inactive',
        'next_heartbeat': 30
    })

from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from .decorators import role_required
from testing.models import TerminalSession
from django.utils import timezone
from datetime import timedelta

@login_required
@role_required('testing_coordinator')
def terminals_list_api(request):

    recent_threshold = timezone.now() - timedelta(minutes=10)

    terminals = TerminalSession.objects.filter(
        last_heartbeat__gte=recent_threshold
    ).select_related('user')[:20]

    data = []
    for t in terminals:
        data.append({
            'terminal_id': t.terminal_id,
            'terminal_name': t.terminal_name or f'Терминал #{t.id}',
            'ip_address': t.ip_address,
            'user_name': t.user.get_full_name() if t.user else None,
            'last_heartbeat': t.last_heartbeat.strftime('%H:%M:%S'),
            'is_recently_active': t.is_recently_active,
        })

    return JsonResponse(data, safe=False)