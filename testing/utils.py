from .models import TestResult, ScaleResult, AnswerScaleWeight, AgeNorm, WeightCoef, Threshold, Scale, Answer
from django.utils import timezone
from collections import defaultdict

def calculate_score(session):
    """
    Главный калькулятор. Определяет тип теста и вызывает нужный алгоритм.
    """
    test = session.test

    if test.test_type == 'scale':
        return _calculate_scale_score(session, test)

    else:
        return _calculate_weighted_score(session, test)

def _calculate_scale_score(session, test):

    print("\n=== РАСЧЕТ ШКАЛ ===")
    answers = session.answers.all()
    scale_scores = {}
    scales_in_test = Scale.objects.filter(
        answer_scale_weights__answer__question__test=test
    ).distinct()

    for scale in scales_in_test:
        scale_scores[scale.id] = {'scale': scale, 'score': 0.0}

    for session_answer in answers:
        if session_answer.selected_answer:
            weights = AnswerScaleWeight.objects.filter(answer=session_answer.selected_answer)
            for w in weights:
                if w.scale.id in scale_scores:
                    scale_scores[w.scale.id]['score'] += w.weight

    result = TestResult.objects.create(session=session, total_score=0, decision='completed')
    final_interpretations = []

    for item in scale_scores.values():
        scale = item['scale']
        score = item['score']
        interp = "Норма"
        if score < scale.low_threshold:
            interp = "Низкий уровень"
        elif score > scale.high_threshold:
            interp = "Высокий уровень"

        ScaleResult.objects.create(test_result=result, scale=scale, score=score, interpretation=interp)
        final_interpretations.append(f"{scale.name}: {score:.1f} ({interp})")

    print(f"✅ Результаты шкал: {', '.join(final_interpretations)}")
    return result

def _calculate_weighted_score(session, test):
    """
    Логика для смешанного теста.
    АВТОМАТИЧЕСКИ определяет метод подсчета по типу вопроса:
    - Multiple (чекбоксы) -> Формула штрафа (is_correct)
    - Single (радио) -> Фиксированный балл (score)
    """
    print("\n=== НАЧАЛО РАСЧЕТА (СМЕШАННЫЙ ТЕСТ) ===")

    active_coefs = WeightCoef.objects.filter(status='active')
    weights_db = {coef.name: float(coef.value) for coef in active_coefs}

    w_psych_base = weights_db.get('psych_weight', 40) / 100.0
    w_reaction_base = weights_db.get('reaction_weight', 20) / 100.0
    w_decision_base = weights_db.get('decision_weight', 40) / 100.0

    active_thresholds = Threshold.objects.filter(status='active')
    thresholds_db = {thr.name: int(thr.value) for thr in active_thresholds}

    allowed_threshold = thresholds_db.get('allowed', 85)
    warning_threshold = thresholds_db.get('warning', 70)

    print(f"📊 Веса: Психология={w_psych_base}, Реакция={w_reaction_base}, Решения={w_decision_base}")

    answers_by_question = defaultdict(list)
    for a in session.answers.all():
        answers_by_question[a.question_id].append(a)

    psych_scores = []
    decision_scores = []
    reaction_scores = []
    user_age = get_user_age(session.user)

    for question in test.questions.all():
        user_answers = answers_by_question.get(question.id, [])

        if question.question_type == 'reaction':
            if user_answers and user_answers[0].response_time_ms > 0:
                score = calculate_reaction_score(user_answers[0].response_time_ms, user_age)
                reaction_scores.append(score)
            else:
                reaction_scores.append(0)

        elif question.category in ['psychology', 'decision']:

            if question.question_type == 'multiple':
                all_options = Answer.objects.filter(question=question)
                total_correct = all_options.filter(is_correct=True).count()
                total_wrong = all_options.filter(is_correct=False).count()

                correct_chosen = sum(1 for a in user_answers if a.selected_answer and a.selected_answer.is_correct)
                wrong_chosen = sum(1 for a in user_answers if a.selected_answer and not a.selected_answer.is_correct)

                ratio_correct = (correct_chosen / total_correct) if total_correct > 0 else 0
                ratio_wrong = (wrong_chosen / total_wrong) if total_wrong > 0 else 0

                score = max(0, (ratio_correct - ratio_wrong)) * 100
                print(f"   📝 Multiple ({question.category}): {score:.1f} баллов (Формула)")

            else:
                score = 0
                if user_answers and user_answers[0].selected_answer:
                    score = user_answers[0].selected_answer.score
                print(f"   📝 Single ({question.category}): {score} баллов (из поля score)")

            if question.category == 'psychology':
                psych_scores.append(score)
            else:
                decision_scores.append(score)

    avg_psych = safe_average(psych_scores)
    avg_decision = safe_average(decision_scores)
    avg_reaction = safe_average(reaction_scores)

    print(f"📈 Средние: Психология={avg_psych:.2f}, Решения={avg_decision:.2f}, Реакция={avg_reaction:.2f}")

    active_weight_sum = 0
    if psych_scores: active_weight_sum += w_psych_base
    if decision_scores: active_weight_sum += w_decision_base
    if reaction_scores: active_weight_sum += w_reaction_base

    final_score = 0
    if active_weight_sum > 0:
        term_psych = (w_psych_base / active_weight_sum) * avg_psych if psych_scores else 0
        term_decision = (w_decision_base / active_weight_sum) * avg_decision if decision_scores else 0
        term_reaction = (w_reaction_base / active_weight_sum) * avg_reaction if reaction_scores else 0
        final_score = term_psych + term_decision + term_reaction

    if final_score >= allowed_threshold:
        decision = 'allowed'
    elif final_score >= warning_threshold:
        decision = 'warning'
    else:
        decision = 'denied'

    print(f"🏆 ИТОГО: {final_score:.2f} -> {decision}")

    return TestResult.objects.create(
        session=session,
        total_score=round(final_score, 2),
        decision=decision
    )

def calculate_reaction_score(time_ms, user_age):
    if time_ms >= 9999: return 0
    norm = get_age_norm(user_age)
    if not norm: return 100
    if time_ms <= norm.norm_ms:
        return 100
    else:
        penalty = (time_ms - norm.norm_ms) * 100 / 70
        return max(0, 100 - penalty)

def safe_average(scores):
    if not scores: return 0
    return sum(scores) / len(scores)

def get_user_age(user):
    try:
        from users.models import Employee
        employee = Employee.objects.get(user=user)
        today = timezone.now().date()
        age = today.year - employee.birth_date.year - (
                (today.month, today.day) < (employee.birth_date.month, employee.birth_date.day))
        return age
    except:
        return 30

def get_age_norm(age):
    return AgeNorm.objects.filter(
        age_from__lte=age,
        age_to__gte=age,
        status='active'
    ).first()