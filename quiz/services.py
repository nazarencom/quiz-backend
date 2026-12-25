from django.db import transaction
from django.db.models import IntegerField, Sum
from django.db.models.functions import Coalesce


def normalize_text(text):
    if not text:
        return ""
    return text.strip().lower().replace("ё", "е")


def calc_score(points, time_limit_sec, time_ms, is_correct, speed_bonus):
    if not is_correct:
        return 0
    if not speed_bonus:
        return points
    limit_ms = time_limit_sec * 1000
    t = min(time_ms, limit_ms)
    return points * (2 * limit_ms - t) // (2 * limit_ms)


def check_answer(question, option_ids=None, text=None):
    option_ids = option_ids or []
    if question.type in ("single", "multiple", "true_false"):
        correct_options = set(
            question.options.filter(is_correct=True).values_list("id", flat=True)
        )
        selected_options = set(option_ids)
        if question.type == "multiple":
            return selected_options == correct_options
        return len(selected_options) == 1 and selected_options == correct_options
    if question.type == "text":
        normalized = normalize_text(text)
        if not normalized:
            return False
        allowed = [normalize_text(t.text) for t in question.text_answers.all()]
        return normalized in allowed
    return False


def get_leaderboard(game):
    return (
        game.participants.filter(is_kicked=False)
        .annotate(
            total_score=Coalesce(Sum("answers__score"), 0, output_field=IntegerField()),
            total_time=Coalesce(Sum("answers__time_ms"), 0, output_field=IntegerField()),
        )
        .order_by("-total_score", "total_time")
    )


def question_used_in_game(question):
    return question.game_questions.exists()


@transaction.atomic
def create_replacement_for_used_question(question, validated_data):
    from .models import AnswerOption, Question, QuizQuestion, TextAnswer

    options_data = validated_data.pop("options", None)
    text_answers_data = validated_data.pop("text_answers", None)

    new_question = Question.objects.create(
        bank=question.bank,
        type=validated_data.get("type", question.type),
        text=validated_data.get("text", question.text),
        image=validated_data.get(
            "image",
            question.image.name if question.image else None,
        ),
        explanation=validated_data.get("explanation", question.explanation),
        time_limit=validated_data.get("time_limit", question.time_limit),
        points=validated_data.get("points", question.points),
        is_archived=False,
    )

    if options_data is not None:
        for opt in options_data:
            AnswerOption.objects.create(question=new_question, **opt)
    else:
        for opt in question.options.all():
            AnswerOption.objects.create(
                question=new_question,
                order=opt.order,
                text=opt.text,
                image=opt.image.name if opt.image else None,
                is_correct=opt.is_correct,
            )

    if text_answers_data is not None:
        for ta in text_answers_data:
            TextAnswer.objects.create(question=new_question, **ta)
    else:
        for ta in question.text_answers.all():
            TextAnswer.objects.create(question=new_question, text=ta.text)

    question.is_archived = True
    question.save(update_fields=["is_archived", "updated_at"])

    QuizQuestion.objects.filter(question=question).update(question=new_question)

    return new_question