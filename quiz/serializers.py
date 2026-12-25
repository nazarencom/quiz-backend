from rest_framework import serializers
from .models import (
    AnswerOption,
    Game,
    Participant,
    Question,
    QuestionBank,
    Quiz,
    QuizQuestion,
    TextAnswer,
)


class QuestionBankSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuestionBank
        fields = ["id", "title", "description", "is_archived", "created_at"]
        read_only_fields = ["id", "is_archived", "created_at"]


class AnswerOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnswerOption
        fields = ["id", "order", "text", "image", "is_correct"]


class TextAnswerSerializer(serializers.ModelSerializer):
    class Meta:
        model = TextAnswer
        fields = ["id", "text"]


class QuestionSerializer(serializers.ModelSerializer):
    options = AnswerOptionSerializer(many=True, required=False)
    text_answers = TextAnswerSerializer(many=True, required=False)

    class Meta:
        model = Question
        fields = [
            "id", "type", "text", "image", "explanation",
            "time_limit", "points", "is_archived", "created_at",
            "options", "text_answers",
        ]
        read_only_fields = ["id", "is_archived", "created_at", "updated_at"]

    def validate(self, data):
        instance = getattr(self, "instance", None)
        q_type = data.get("type", instance.type if instance else None)

        if "options" in data:
            options = data.get("options") or []
        elif instance is not None:
            options = [
                {
                    "order": o.order,
                    "text": o.text,
                    "image": o.image.name if o.image else None,
                    "is_correct": o.is_correct,
                }
                for o in instance.options.all()
            ]
        else:
            options = []

        if "text_answers" in data:
            text_answers = data.get("text_answers") or []
        elif instance is not None:
            text_answers = [{"text": t.text} for t in instance.text_answers.all()]
        else:
            text_answers = []

        if q_type in ["single", "multiple", "true_false"]:
            if not (2 <= len(options) <= 6):
                raise serializers.ValidationError("Должно быть от 2 до 6 вариантов ответа.")
            correct_count = sum(1 for opt in options if opt.get("is_correct"))
            if q_type == "single" and correct_count != 1:
                raise serializers.ValidationError("Для типа 'single' должен быть ровно 1 верный вариант.")
            if q_type == "multiple" and correct_count < 1:
                raise serializers.ValidationError("Для типа 'multiple' должен быть хотя бы 1 верный вариант.")
            if q_type == "true_false" and (len(options) != 2 or correct_count != 1):
                raise serializers.ValidationError("Для типа 'true_false' должно быть 2 варианта и 1 верный.")
            if text_answers:
                raise serializers.ValidationError("Для этого типа вопроса не должно быть текстовых ответов.")
        elif q_type == "text":
            if not (1 <= len(text_answers) <= 10):
                raise serializers.ValidationError("Для типа 'text' нужно от 1 до 10 допустимых ответов.")
            if options:
                raise serializers.ValidationError("Для типа 'text' не должно быть вариантов ответа с кнопками.")

        return data

    def create(self, validated_data):
        options_data = validated_data.pop("options", [])
        text_answers_data = validated_data.pop("text_answers", [])
        question = Question.objects.create(**validated_data)
        for opt_data in options_data:
            AnswerOption.objects.create(question=question, **opt_data)
        for text_data in text_answers_data:
            TextAnswer.objects.create(question=question, **text_data)
        return question

    def update(self, instance, validated_data):
        options_data = validated_data.pop("options", None)
        text_answers_data = validated_data.pop("text_answers", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if options_data is not None:
            instance.options.all().delete()
            for opt_data in options_data:
                AnswerOption.objects.create(question=instance, **opt_data)
        if text_answers_data is not None:
            instance.text_answers.all().delete()
            for text_data in text_answers_data:
                TextAnswer.objects.create(question=instance, **text_data)
        return instance


class QuizSerializer(serializers.ModelSerializer):
    class Meta:
        model = Quiz
        fields = ["id", "title", "description", "cover", "is_archived", "created_at", "updated_at"]
        read_only_fields = ["id", "is_archived", "created_at", "updated_at"]


class QuizQuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuizQuestion
        fields = ["question", "order"]


class ParticipantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Participant
        fields = ["id", "nickname", "joined_at"]


class GameSerializer(serializers.ModelSerializer):
    participants = serializers.SerializerMethodField()

    class Meta:
        model = Game
        fields = [
            "id", "quiz", "title", "code", "status",
            "current_question_no", "shuffle_options", "speed_bonus",
            "created_at", "participants",
        ]
        read_only_fields = ["id", "code", "status", "current_question_no", "created_at"]
        extra_kwargs = {"title": {"required": False}}

    def get_participants(self, obj):
        participants = obj.participants.filter(is_kicked=False)
        return ParticipantSerializer(participants, many=True).data


class JoinGameSerializer(serializers.Serializer):
    code = serializers.CharField()
    nickname = serializers.CharField()