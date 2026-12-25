import uuid

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower

from config.image_utils import resize_image_field


class QuestionBank(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="question_banks", verbose_name="Владелец")
    title = models.CharField(max_length=150, verbose_name="Название")
    description = models.TextField(blank=True, null=True, verbose_name="Описание")
    is_archived = models.BooleanField(default=False, verbose_name="В архиве")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Когда создан")

    class Meta:
        db_table = "question_bank"
        verbose_name = "Банк вопросов"
        verbose_name_plural = "Банки вопросов"


class Question(models.Model):
    TYPE_CHOICES = [
        ("single", "Один вариант"),
        ("multiple", "Несколько вариантов"),
        ("true_false", "Верно / неверно"),
        ("text", "Ввод ответа"),
    ]

    bank = models.ForeignKey(QuestionBank, on_delete=models.PROTECT, related_name="questions", verbose_name="Банк")
    type = models.CharField(max_length=12, choices=TYPE_CHOICES, verbose_name="Тип вопроса")
    text = models.CharField(max_length=500, verbose_name="Текст вопроса")
    image = models.ImageField(upload_to="questions/", blank=True, null=True, verbose_name="Картинка к вопросу")
    explanation = models.CharField(max_length=500, blank=True, null=True, verbose_name="Пояснение")
    time_limit = models.PositiveSmallIntegerField(default=30, verbose_name="Время на ответ (сек)")
    points = models.PositiveSmallIntegerField(default=100, verbose_name="Стоимость (очки)")
    is_archived = models.BooleanField(default=False, verbose_name="В архиве")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Когда создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Когда изменен")

    class Meta:
        db_table = "question"
        verbose_name = "Вопрос"
        verbose_name_plural = "Вопросы"

    def save(self, *args, **kwargs):
        if self.image:
            self.image = resize_image_field(self.image)
        super().save(*args, **kwargs)


class AnswerOption(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="options", verbose_name="Вопрос")
    order = models.PositiveSmallIntegerField(verbose_name="Порядковый номер")
    text = models.CharField(max_length=200, blank=True, null=True, verbose_name="Текст варианта")
    image = models.ImageField(upload_to="answers/", blank=True, null=True, verbose_name="Картинка варианта")
    is_correct = models.BooleanField(default=False, verbose_name="Верный вариант")

    class Meta:
        db_table = "answer_option"
        verbose_name = "Вариант ответа"
        verbose_name_plural = "Варианты ответа"
        constraints = [
            models.UniqueConstraint(fields=["question", "order"], name="unique_order_per_question")
        ]

    def save(self, *args, **kwargs):
        if self.image:
            self.image = resize_image_field(self.image)
        super().save(*args, **kwargs)


class TextAnswer(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="text_answers", verbose_name="Вопрос")
    text = models.CharField(max_length=100, verbose_name="Допустимый ответ")

    class Meta:
        db_table = "text_answer"
        verbose_name = "Текстовый ответ"
        verbose_name_plural = "Текстовые ответы"
        constraints = [
            models.UniqueConstraint(fields=["question", "text"], name="unique_text_answer_per_question")
        ]


class Quiz(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="quizzes", verbose_name="Владелец")
    title = models.CharField(max_length=150, verbose_name="Название")
    description = models.TextField(blank=True, null=True, verbose_name="Описание")
    cover = models.ImageField(upload_to="covers/", blank=True, null=True, verbose_name="Обложка")
    is_archived = models.BooleanField(default=False, verbose_name="В архиве")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Когда создана")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Когда изменена")

    class Meta:
        db_table = "quiz"
        verbose_name = "Викторина"
        verbose_name_plural = "Викторины"

    def save(self, *args, **kwargs):
        if self.cover:
            self.cover = resize_image_field(self.cover)
        super().save(*args, **kwargs)


class QuizQuestion(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="quiz_questions", verbose_name="Викторина")
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="quiz_questions", verbose_name="Вопрос")
    order = models.PositiveSmallIntegerField(verbose_name="Номер вопроса в викторине")

    class Meta:
        db_table = "quiz_question"
        verbose_name = "Вопрос викторины"
        verbose_name_plural = "Вопросы викторин"
        constraints = [
            models.UniqueConstraint(fields=["quiz", "order"], name="unique_order_per_quiz"),
            models.UniqueConstraint(fields=["quiz", "question"], name="unique_question_per_quiz"),
        ]


class Game(models.Model):
    STATUS_CHOICES = [
        ("lobby", "Ожидание"),
        ("question", "Идет вопрос"),
        ("results", "Показ ответа"),
        ("finished", "Завершена"),
    ]

    quiz = models.ForeignKey(Quiz, on_delete=models.PROTECT, related_name="games", verbose_name="Викторина")
    host = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="hosted_games", verbose_name="Ведущий")
    title = models.CharField(max_length=150, verbose_name="Название игры")
    code = models.CharField(max_length=6, unique=True, verbose_name="Код игры")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="lobby", verbose_name="Статус")
    current_question_no = models.PositiveSmallIntegerField(blank=True, null=True, verbose_name="Номер текущего вопроса")
    shuffle_options = models.BooleanField(default=True, verbose_name="Перемешивать варианты")
    speed_bonus = models.BooleanField(default=True, verbose_name="Бонус за скорость")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Когда создана")
    started_at = models.DateTimeField(blank=True, null=True, verbose_name="Когда началась")
    finished_at = models.DateTimeField(blank=True, null=True, verbose_name="Когда завершилась")

    class Meta:
        db_table = "game"
        verbose_name = "Игра"
        verbose_name_plural = "Игры"


class GameQuestion(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="game_questions", verbose_name="Игра")
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="game_questions", verbose_name="Вопрос")
    order = models.PositiveSmallIntegerField(verbose_name="Номер вопроса в игре")
    started_at = models.DateTimeField(blank=True, null=True, verbose_name="Когда показан")
    ended_at = models.DateTimeField(blank=True, null=True, verbose_name="Когда показан ответ")

    class Meta:
        db_table = "game_question"
        verbose_name = "Вопрос игры"
        verbose_name_plural = "Вопросы игр"
        constraints = [
            models.UniqueConstraint(fields=["game", "order"], name="unique_order_per_game"),
            models.UniqueConstraint(fields=["game", "question"], name="unique_question_per_game"),
        ]


class Participant(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="participants", verbose_name="Игра")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, blank=True, null=True, related_name="participations", verbose_name="Аккаунт")
    nickname = models.CharField(max_length=20, verbose_name="Ник в игре")
    token = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, verbose_name="Секретный ключ")
    is_kicked = models.BooleanField(default=False, verbose_name="Удален ведущим")
    joined_at = models.DateTimeField(auto_now_add=True, verbose_name="Когда вошел")

    class Meta:
        db_table = "participant"
        verbose_name = "Участник"
        verbose_name_plural = "Участники"
        constraints = [
            models.UniqueConstraint(Lower("nickname"), "game", name="unique_nickname_in_game")
        ]


class Answer(models.Model):
    participant = models.ForeignKey(Participant, on_delete=models.CASCADE, related_name="answers", verbose_name="Участник")
    game_question = models.ForeignKey(GameQuestion, on_delete=models.CASCADE, related_name="answers", verbose_name="Вопрос игры")
    text = models.CharField(max_length=100, blank=True, null=True, verbose_name="Текст ответа")
    time_ms = models.PositiveIntegerField(verbose_name="Время ответа (мс)")
    is_correct = models.BooleanField(default=False, verbose_name="Верный ответ")
    score = models.PositiveIntegerField(default=0, verbose_name="Начисленные очки")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Когда получен")
    choices = models.ManyToManyField(AnswerOption, blank=True, related_name="answers", verbose_name="Выбранные варианты")

    class Meta:
        db_table = "answer"
        verbose_name = "Ответ"
        verbose_name_plural = "Ответы"
        constraints = [
            models.UniqueConstraint(fields=["participant", "game_question"], name="unique_answer_per_participant")
        ]