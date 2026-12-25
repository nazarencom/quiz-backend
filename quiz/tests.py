import pytest
from accounts.models import User
from quiz.models import (
    Answer, AnswerOption, Game, GameQuestion,
    Participant, Question, QuestionBank, TextAnswer
)
from quiz.services import calc_score, check_answer, get_leaderboard, normalize_text


def test_calc_score_wrong():
    assert calc_score(100, 20, 2000, False, True) == 0


def test_calc_score_no_bonus():
    assert calc_score(100, 20, 15000, True, False) == 100


@pytest.mark.parametrize(
    "time_ms,expected",
    [
        (2000, 95),
        (4000, 90),
        (10000, 75),
        (20000, 50),
        (25000, 50),
    ],
)
def test_calc_score_speed_bonus(time_ms, expected):
    assert calc_score(100, 20, time_ms, True, True) == expected


def test_normalize_text():
    assert normalize_text("  Ёжик ") == "ежик"
    assert normalize_text("") == ""


@pytest.mark.django_db
def test_check_answer_single_and_multiple():
    user = User.objects.create_user(email="t@test.com", password="12345678")
    bank = QuestionBank.objects.create(owner=user, title="Банк")
    q = Question.objects.create(
        bank=bank, type="single", text="Вопрос", time_limit=30, points=100
    )
    o1 = AnswerOption.objects.create(question=q, order=1, text="A", is_correct=True)
    o2 = AnswerOption.objects.create(question=q, order=2, text="B", is_correct=False)

    assert check_answer(q, option_ids=[o1.id]) is True
    assert check_answer(q, option_ids=[o2.id]) is False
    assert check_answer(q, option_ids=[o1.id, o2.id]) is False

    qm = Question.objects.create(
        bank=bank, type="multiple", text="Вопрос 2", time_limit=30, points=100
    )
    m1 = AnswerOption.objects.create(question=qm, order=1, text="A", is_correct=True)
    m2 = AnswerOption.objects.create(question=qm, order=2, text="B", is_correct=True)
    m3 = AnswerOption.objects.create(question=qm, order=3, text="C", is_correct=False)

    assert check_answer(qm, option_ids=[m1.id, m2.id]) is True
    assert check_answer(qm, option_ids=[m1.id, m3.id]) is False


@pytest.mark.django_db
def test_check_answer_text():
    user = User.objects.create_user(email="t2@test.com", password="12345678")
    bank = QuestionBank.objects.create(owner=user, title="Банк 2")
    q = Question.objects.create(
        bank=bank, type="text", text="Космонавт", time_limit=30, points=100
    )
    TextAnswer.objects.create(question=q, text="Юрий Гагарин")
    TextAnswer.objects.create(question=q, text="Гагарин")

    assert check_answer(q, text="  гагарин ") is True
    assert check_answer(q, text="юрий гагарин") is True
    assert check_answer(q, text="Пушкин") is False


@pytest.mark.django_db
def test_leaderboard_order_and_tiebreak():
    user = User.objects.create_user(email="host@test.com", password="12345678")
    bank = QuestionBank.objects.create(owner=user, title="Банк")
    q = Question.objects.create(
        bank=bank, type="single", text="Вопрос", time_limit=30, points=100
    )
    from quiz.models import Quiz
    quiz = Quiz.objects.create(owner=user, title="Викторина")
    game = Game.objects.create(quiz=quiz, host=user, title="Игра", code="123456")
    gq = GameQuestion.objects.create(game=game, question=q, order=1)

    p1 = Participant.objects.create(game=game, nickname="A")
    p2 = Participant.objects.create(game=game, nickname="B")
    p3 = Participant.objects.create(game=game, nickname="C")

    Answer.objects.create(participant=p1, game_question=gq, time_ms=4000, is_correct=True, score=100)
    Answer.objects.create(participant=p2, game_question=gq, time_ms=2000, is_correct=True, score=100)
    Answer.objects.create(participant=p3, game_question=gq, time_ms=5000, is_correct=True, score=150)

    result = list(get_leaderboard(game))
    assert [p.nickname for p in result] == ["C", "B", "A"]