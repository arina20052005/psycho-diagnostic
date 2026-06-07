from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
import json
import logging
from django.contrib import messages
from users.decorators import role_required
from .models import Test, Question, Answer, TestSession, SessionAnswer, TestResult
from users.models import User
from .utils import calculate_score

logger = logging.getLogger(__name__)

@login_required
def test_list(request):

    tests = Test.objects.filter(is_active=True)
    return render(request, 'testing/test_list.html', {'tests': tests})

@login_required
def test_warning(request, test_id):

    test = get_object_or_404(Test, id=test_id, status='active', is_active=True)
    return render(request, 'testing/test_warning.html', {
        'test': test
    })

@login_required
@role_required('chief_psychologist')
def delete_test(request, test_id):

    test = get_object_or_404(Test, id=test_id)

    if request.method == 'POST':
        test_name = test.title
        test.delete()
        messages.success(request, f'Тест "{test_name}" удалён')
        return redirect('main_psychologist_dash')

    return render(request, 'testing/delete_test.html', {'test': test})

@login_required
def take_test(request, test_id):

    test = get_object_or_404(Test, id=test_id, status='active', is_active=True)

    all_questions = test.questions.all().prefetch_related('answers')

    import random

    questions_to_show = test.questions_to_show if test.questions_to_show > 0 else all_questions.count()

    if all_questions.count() > questions_to_show:
        questions_list = list(all_questions)
        random.shuffle(questions_list)
        questions_list = questions_list[:questions_to_show]
    else:
        questions_list = list(all_questions)
        random.shuffle(questions_list)

    questions_with_answers = []

    for question in questions_list:
        answers = list(question.answers.all())
        random.shuffle(answers)

        questions_with_answers.append({
            'question': question,
            'shuffled_answers': answers,
        })

    session = TestSession.objects.create(
        user=request.user,
        test=test,
        status='in_progress'
    )

    return render(request, 'testing/take_test.html', {
        'test': test,
        'questions_with_answers': questions_with_answers,
        'session_id': session.id
    })

@login_required
def submit_test(request, session_id):

    if request.method != 'POST':
        return redirect('test_list')

    session = get_object_or_404(TestSession, id=session_id, user=request.user)

    if session.status in ['completed', 'auto_submitted']:
        existing_result = TestResult.objects.filter(session=session).first()
        if existing_result:
            return redirect('view_results', result_id=existing_result.id)

    violation_flag = request.POST.get('violation_detected', 'false')

    if violation_flag == 'true':
        print(f"🚨 НАРУШЕНИЕ ОБНАРУЖЕНО: Пользователь {request.user.username}")

        session.finished_at = timezone.now()
        session.status = 'completed'
        session.save()

        result = TestResult.objects.create(
            session=session,
            total_score=0,
            decision='denied'
        )
        return redirect('view_results', result_id=result.id)

    answers_raw = request.POST.get('answers', '{}')
    answers_data = json.loads(answers_raw) if answers_raw else {}

    reaction_times_raw = request.POST.get('reaction_times', '{}')
    reaction_times = json.loads(reaction_times_raw) if reaction_times_raw else {}

    auto_submitted = request.POST.get('auto_submitted') == 'true'

    for question_id, answer_val in answers_data.items():
        try:
            question = Question.objects.get(id=question_id)
            answer_list = answer_val if isinstance(answer_val, list) else [answer_val]
            for ans_id in answer_list:
                if ans_id:
                    selected_answer = Answer.objects.get(id=ans_id)
                    SessionAnswer.objects.create(
                        session=session,
                        question=question,
                        selected_answer=selected_answer,
                        response_time_ms=reaction_times.get(question_id, 0)
                    )
        except (Question.DoesNotExist, Answer.DoesNotExist):
            continue

    for question_id, time_ms in reaction_times.items():
        if time_ms > 0:
            try:
                question = Question.objects.get(id=question_id)
                if question.question_type == 'reaction':
                    existing = SessionAnswer.objects.filter(session=session, question=question).first()
                    if not existing:
                        SessionAnswer.objects.create(
                            session=session,
                            question=question,
                            selected_answer=None,
                            response_time_ms=time_ms
                        )
            except Question.DoesNotExist:
                continue

    session.finished_at = timezone.now()
    session.status = 'auto_submitted' if auto_submitted else 'completed'
    session.save()

    result = calculate_score(session)

    return redirect('view_results', result_id=result.id)
@login_required
def view_results(request, result_id):
    result = get_object_or_404(TestResult, id=result_id)
    test_type = result.session.test.test_type

    if test_type == 'scale':
        color = 'blue'
        status_text = 'Тестирование завершено'
    else:

        if result.total_score >= 85:
            color = 'green'
            status_text = 'Допущен к работе'
        elif result.total_score >= 70:
            color = 'yellow'
            status_text = 'Требуется консультация с ответственным за тестирование'
        else:
            color = 'red'
            status_text = 'Не допущен'

    return render(request, 'testing/results.html', {
        'result': result,
        'color': color,
        'status_text': status_text,
        'is_scale_test': test_type == 'scale'
    })

@login_required
def my_results(request):

    results = TestResult.objects.filter(session__user=request.user).order_by('-calculated_at')
    return render(request, 'testing/my_results.html', {'results': results})

@csrf_exempt
@login_required
def log_violation(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)

            violation_type = data.get('violation_type', 'unknown')
            count = data.get('count', 1)
            timestamp = data.get('timestamp', timezone.now())

            logger.warning(
                f"VIOLATION: User={request.user.username}, "
                f"Type={violation_type}, Count={count}, Time={timestamp}"
            )

            print(f"⚠️ НАРУШЕНИЕ: {request.user.username} — {violation_type} (#{count})")

            return JsonResponse({'status': 'logged', 'violations': count})

        except json.JSONDecodeError:
            return JsonResponse({'status': 'error', 'message': 'Invalid JSON'}, status=400)
        except Exception as e:
            logger.error(f"Error logging violation: {str(e)}")
            return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)