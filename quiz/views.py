import random
import string

import openpyxl
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.cache import cache
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Answer,
    AnswerOption,
    Game,
    GameQuestion,
    Participant,
    Question,
    QuestionBank,
    Quiz,
    QuizQuestion,
)
from .serializers import (
    GameSerializer,
    JoinGameSerializer,
    QuestionBankSerializer,
    QuestionSerializer,
    QuizSerializer,
)
from .services import (
    calc_score,
    check_answer,
    create_replacement_for_used_question,
    get_leaderboard,
    question_used_in_game,
)


def get_participant_place(game, participant):
    participants = list(get_leaderboard(game))
    for index, p in enumerate(participants, start=1):
        if p.id == participant.id:
            return index, p.total_score, p.total_time
    return None, 0, 0


class QuestionBankListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = QuestionBankSerializer

    def get_queryset(self):
        return QuestionBank.objects.filter(owner=self.request.user, is_archived=False)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class QuestionBankDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = QuestionBankSerializer

    def get_queryset(self):
        return QuestionBank.objects.filter(owner=self.request.user)

    def perform_destroy(self, instance):
        instance.is_archived = True
        instance.save()


class QuestionListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = QuestionSerializer

    def get_queryset(self):
        bank_id = self.kwargs.get("bank_id")
        return Question.objects.filter(
            bank__id=bank_id, bank__owner=self.request.user, is_archived=False
        )

    def perform_create(self, serializer):
        bank_id = self.kwargs.get("bank_id")
        bank = QuestionBank.objects.get(id=bank_id, owner=self.request.user)
        serializer.save(bank=bank)


class QuestionDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = QuestionSerializer

    def get_queryset(self):
        return Question.objects.filter(bank__owner=self.request.user, is_archived=False)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        if question_used_in_game(instance):
            new_question = create_replacement_for_used_question(
                instance, serializer.validated_data
            )
            output = self.get_serializer(new_question)
            return Response(output.data, status=status.HTTP_200_OK)
        self.perform_update(serializer)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def perform_destroy(self, instance):
        instance.is_archived = True
        instance.save(update_fields=["is_archived", "updated_at"])


class QuizListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = QuizSerializer

    def get_queryset(self):
        return Quiz.objects.filter(owner=self.request.user, is_archived=False)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class QuizDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = QuizSerializer

    def get_queryset(self):
        return Quiz.objects.filter(owner=self.request.user)

    def perform_destroy(self, instance):
        instance.is_archived = True
        instance.save()


class QuizQuestionsUpdateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=inline_serializer(
            name="QuizQuestionsUpdate",
            fields={"questions": serializers.ListField(child=serializers.DictField())},
        ),
        responses={200: None},
    )
    def put(self, request, pk):
        quiz = get_object_or_404(Quiz, pk=pk, owner=request.user)
        questions_data = request.data.get("questions", [])
        quiz.quiz_questions.all().delete()
        for item in questions_data:
            QuizQuestion.objects.create(
                quiz=quiz,
                question_id=item.get("question_id"),
                order=item.get("order"),
            )
        return Response(
            {"message": "Вопросы викторины успешно обновлены"},
            status=status.HTTP_200_OK,
        )


class GameListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = GameSerializer

    def get_queryset(self):
        return Game.objects.filter(host=self.request.user)

    def perform_create(self, serializer):
        quiz = serializer.validated_data.get("quiz")
        if not quiz.quiz_questions.exists():
            raise serializers.ValidationError(
                {"error": "Нельзя запустить игру по викторине без вопросов."}
            )

        code = "".join(random.choices(string.digits, k=6))
        while Game.objects.filter(code=code).exists():
            code = "".join(random.choices(string.digits, k=6))

        title = serializer.validated_data.get("title") or quiz.title
        game = serializer.save(
            host=self.request.user, code=code, title=title, status="lobby"
        )

        for qq in quiz.quiz_questions.all().order_by("order"):
            GameQuestion.objects.create(
                game=game, question=qq.question, order=qq.order
            )


class GameStateView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = GameSerializer

    def get_queryset(self):
        return Game.objects.filter(host=self.request.user)


class JoinGameView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(request=JoinGameSerializer, responses={201: None})
    def post(self, request):
        ip = (
            request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", "unknown"))
            .split(",")[0]
            .strip()
        )
        cache_key = f"join_game_attempts_{ip}"
        cache.add(cache_key, 0, timeout=60)
        attempts = cache.get(cache_key, 0)
        if attempts >= 10:
            return Response(
                {"error": "Слишком много попыток. Попробуйте через минуту."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        cache.incr(cache_key)

        code = request.data.get("code")
        nickname = request.data.get("nickname")

        if not code or not nickname:
            return Response(
                {"error": "Укажите код и ник"}, status=status.HTTP_400_BAD_REQUEST
            )
        if not (2 <= len(nickname) <= 20):
            return Response(
                {"error": "Ник должен быть от 2 до 20 символов"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            game = Game.objects.get(code=code)
        except Game.DoesNotExist:
            return Response(
                {"error": "Игра с таким кодом не найдена"},
                status=status.HTTP_404_NOT_FOUND,
            )

        if game.status != "lobby":
            return Response(
                {"error": "Игра уже началась"}, status=status.HTTP_400_BAD_REQUEST
            )
        if game.participants.count() >= 100:
            return Response(
                {"error": "В игре нет свободных мест"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if game.participants.filter(nickname__iexact=nickname).exists():
            return Response(
                {"error": "Этот ник уже занят в данной игре"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        participant = Participant.objects.create(game=game, nickname=nickname)

        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            f"game_{game.code}",
            {"type": "participant_joined", "nickname": participant.nickname},
        )

        return Response(
            {
                "message": "Вы вошли в игру",
                "token": participant.token,
                "nickname": participant.nickname,
            },
            status=status.HTTP_201_CREATED,
        )


class GameKickView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=inline_serializer(
            name="KickParticipant",
            fields={"participant_id": serializers.IntegerField()},
        ),
        responses={200: None},
    )
    def post(self, request, pk):
        game = get_object_or_404(Game, pk=pk, host=request.user)
        participant_id = request.data.get("participant_id")
        participant = get_object_or_404(
            Participant, pk=participant_id, game=game, is_kicked=False
        )
        participant.is_kicked = True
        participant.save(update_fields=["is_kicked"])

        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            f"game_{game.code}",
            {
                "type": "kicked",
                "token": str(participant.token),
                "participant_id": participant.id,
            },
        )
        return Response({"message": "Участник удалён"}, status=status.HTTP_200_OK)


class GameStartView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        game = get_object_or_404(Game, pk=pk, host=request.user)
        if game.status not in ["lobby", "results"]:
            return Response(
                {"error": "Неверный статус игры"}, status=status.HTTP_400_BAD_REQUEST
            )

        next_q_no = (game.current_question_no or 0) + 1
        gq = game.game_questions.filter(order=next_q_no).first()
        if not gq:
            return Response(
                {"error": "Вопросы закончились. Пора завершать игру."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        gq.started_at = timezone.now()
        gq.save()
        game.current_question_no = next_q_no
        game.status = "question"
        game.save()

        channel_layer = get_channel_layer()
        options_data = list(gq.question.options.values("id", "text", "image"))
        if game.shuffle_options:
            random.shuffle(options_data)

        async_to_sync(channel_layer.group_send)(
            f"game_{game.code}",
            {
                "type": "question_started",
                "question": {
                    "text": gq.question.text,
                    "image": gq.question.image.url if gq.question.image else None,
                    "time_limit": gq.question.time_limit,
                    "options": options_data,
                },
            },
        )

        return Response(
            {"message": "Вопрос начат", "question_no": next_q_no},
            status=status.HTTP_200_OK,
        )


class GameRevealView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        game = get_object_or_404(Game, pk=pk, host=request.user)
        if game.status != "question":
            return Response(
                {"error": "Игра не в состоянии вопроса"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        gq = game.game_questions.filter(order=game.current_question_no).first()
        if gq:
            gq.ended_at = timezone.now()
            gq.save()
        game.status = "results"
        game.save()

        channel_layer = get_channel_layer()
        correct_answers = (
            list(gq.question.options.filter(is_correct=True).values("id", "text"))
            if gq
            else []
        )
        participants = list(get_leaderboard(game)[:10])
        leaderboard = [
            {
                "place": i,
                "nickname": p.nickname,
                "score": p.total_score,
                "total_time_ms": p.total_time,
            }
            for i, p in enumerate(participants, start=1)
        ]
        answer_distribution = {}
        if gq:
            for opt in gq.question.options.all():
                answer_distribution[str(opt.id)] = Answer.objects.filter(
                    game_question=gq, choices=opt
                ).count()

        async_to_sync(channel_layer.group_send)(
            f"game_{game.code}",
            {
                "type": "question_revealed",
                "correct_answers": correct_answers,
                "explanation": gq.question.explanation if gq else "",
                "leaderboard": leaderboard,
                "answer_distribution": answer_distribution,
            },
        )

        return Response(
            {"message": "Правильный ответ показан"}, status=status.HTTP_200_OK
        )


class GameFinishView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        game = get_object_or_404(Game, pk=pk, host=request.user)
        game.status = "finished"
        game.finished_at = timezone.now()
        game.save()

        channel_layer = get_channel_layer()
        participants = list(get_leaderboard(game))
        leaderboard = [
            {
                "place": i,
                "nickname": p.nickname,
                "score": p.total_score,
                "total_time_ms": p.total_time,
            }
            for i, p in enumerate(participants, start=1)
        ]
        async_to_sync(channel_layer.group_send)(
            f"game_{game.code}",
            {
                "type": "game_finished",
                "leaderboard": leaderboard,
            },
        )

        return Response({"message": "Игра завершена"}, status=status.HTTP_200_OK)


class PlayStateView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="token", description="Токен участника", required=True, type=str
            )
        ],
        responses={200: None},
    )
    def get(self, request):
        token = request.query_params.get("token") or request.headers.get(
            "Authorization", ""
        ).replace("Bearer ", "")
        if not token:
            return Response(
                {"error": "Токен не передан"}, status=status.HTTP_401_UNAUTHORIZED
            )
        participant = get_object_or_404(Participant, token=token, is_kicked=False)
        game = participant.game

        response_data = {"status": game.status, "nickname": participant.nickname}

        if game.status == "question":
            gq = game.game_questions.filter(order=game.current_question_no).first()
            if gq:
                question = gq.question
                options = list(
                    question.options.all().order_by("order").values("id", "text", "image")
                )
                if game.shuffle_options:
                    random.shuffle(options)
                response_data.update(
                    {
                        "question": {
                            "text": question.text,
                            "image": question.image.url if question.image else None,
                            "time_limit": question.time_limit,
                            "options": options,
                        }
                    }
                )
        elif game.status == "results":
            gq = game.game_questions.filter(order=game.current_question_no).first()
            if gq:
                correct_options = list(
                    gq.question.options.filter(is_correct=True).values("id", "text")
                )
                my_answer = Answer.objects.filter(
                    participant=participant, game_question=gq
                ).first()
                my_data = None
                if my_answer:
                    place, total_score, total_time = get_participant_place(
                        game, participant
                    )
                    my_data = {
                        "is_correct": my_answer.is_correct,
                        "score": my_answer.score,
                        "time_ms": my_answer.time_ms,
                        "place": place,
                        "total_score": total_score,
                    }
                response_data.update(
                    {
                        "correct_answers": correct_options,
                        "explanation": gq.question.explanation,
                        "my_answer": my_data,
                    }
                )
        elif game.status == "finished":
            place, total_score, total_time = get_participant_place(game, participant)
            response_data["final"] = {
                "place": place,
                "score": total_score,
                "total_time_ms": total_time,
            }

        return Response(response_data, status=status.HTTP_200_OK)


class SubmitAnswerView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        request=inline_serializer(
            name="SubmitAnswer",
            fields={
                "token": serializers.UUIDField(),
                "option_ids": serializers.ListField(
                    child=serializers.IntegerField(), required=False
                ),
                "text": serializers.CharField(required=False),
            },
        ),
        responses={200: None},
    )
    def post(self, request):
        token = request.data.get("token")
        option_ids = request.data.get("option_ids", [])
        text = request.data.get("text", "")

        participant = get_object_or_404(Participant, token=token, is_kicked=False)
        game = participant.game

        if game.status != "question":
            return Response(
                {"error": "Сейчас нет активного вопроса"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        gq = game.game_questions.filter(order=game.current_question_no).first()
        if not gq:
            return Response(
                {"error": "Вопрос не найден"}, status=status.HTTP_404_NOT_FOUND
            )

        if Answer.objects.filter(participant=participant, game_question=gq).exists():
            return Response(
                {"error": "Вы уже ответили на этот вопрос"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        now = timezone.now()
        time_limit = gq.question.time_limit
        time_passed = (now - gq.started_at).total_seconds()

        if time_passed > time_limit:
            return Response(
                {"error": "Время на ответ закончилось"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        time_ms = int(time_passed * 1000)
        is_correct = check_answer(gq.question, option_ids=option_ids, text=text)
        choices = []

        if gq.question.type in ("single", "multiple", "true_false"):
            choices = AnswerOption.objects.filter(id__in=option_ids)

        score = calc_score(
            points=gq.question.points,
            time_limit_sec=time_limit,
            time_ms=time_ms,
            is_correct=is_correct,
            speed_bonus=game.speed_bonus,
        )

        answer = Answer.objects.create(
            participant=participant,
            game_question=gq,
            text=text if gq.question.type == "text" else None,
            time_ms=time_ms,
            is_correct=is_correct,
            score=score,
        )

        if choices:
            answer.choices.set(choices)

        total = game.participants.filter(is_kicked=False).count()
        answered = gq.answers.count()
        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            f"game_{game.code}",
            {
                "type": "answers_count",
                "answered": answered,
                "total": total,
                "all_answered": answered >= total,
            },
        )

        return Response({"message": "Ответ принят"}, status=status.HTTP_201_CREATED)


class GameResultsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: None})
    def get(self, request, pk):
        game = get_object_or_404(Game, pk=pk, host=request.user)
        participants = get_leaderboard(game)
        leaderboard = []
        for index, p in enumerate(participants, start=1):
            leaderboard.append(
                {
                    "place": index,
                    "nickname": p.nickname,
                    "score": p.total_score,
                    "total_time_ms": p.total_time,
                }
            )

        questions_stats = []
        for gq in game.game_questions.all().order_by("order"):
            answers = gq.answers.all()
            total_answers = answers.count()
            correct_answers = answers.filter(is_correct=True).count()
            options_distribution = []
            for opt in gq.question.options.all():
                options_distribution.append(
                    {
                        "id": opt.id,
                        "text": opt.text,
                        "count": answers.filter(choices=opt).count(),
                    }
                )
            questions_stats.append(
                {
                    "order": gq.order,
                    "text": gq.question.text,
                    "total_answers": total_answers,
                    "correct_percentage": (
                        (correct_answers / total_answers * 100)
                        if total_answers > 0
                        else 0
                    ),
                    "options_distribution": options_distribution,
                }
            )
        return Response(
            {"leaderboard": leaderboard, "questions_stats": questions_stats},
            status=status.HTTP_200_OK,
        )


class GameExportExcelView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: None})
    def get(self, request, pk):
        game = get_object_or_404(Game, pk=pk, host=request.user)
        participants = get_leaderboard(game)

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Результаты игры"
        ws.append(["Место", "Ник", "Очки", "Суммарное время (мс)"])

        for index, p in enumerate(participants, start=1):
            ws.append([index, p.nickname, p.total_score, p.total_time])

        response = HttpResponse(
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        filename = f"results_game_{game.id}.xlsx"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        wb.save(response)
        return response