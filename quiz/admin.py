from django.contrib import admin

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
    TextAnswer,
)


# Inlines для удобного редактирования связанных данных
class AnswerOptionInline(admin.TabularInline):
    model = AnswerOption
    extra = 2

class TextAnswerInline(admin.TabularInline):
    model = TextAnswer
    extra = 1

class QuizQuestionInline(admin.TabularInline):
    model = QuizQuestion
    extra = 1

@admin.register(QuestionBank)
class QuestionBankAdmin(admin.ModelAdmin):
    list_display = ('title', 'owner', 'is_archived', 'created_at')
    list_filter = ('is_archived',)

@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ('text', 'type', 'bank', 'points', 'time_limit', 'is_archived')
    list_filter = ('type', 'is_archived')
    inlines = [AnswerOptionInline, TextAnswerInline]  # noqa: RUF012

@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ('title', 'owner', 'is_archived', 'created_at')
    list_filter = ('is_archived',)
    inlines = [QuizQuestionInline]  # noqa: RUF012

@admin.register(Game)
class GameAdmin(admin.ModelAdmin):
    list_display = ('title', 'code', 'status', 'host', 'created_at')
    list_filter = ('status',)

admin.site.register(QuizQuestion)
admin.site.register(GameQuestion)
admin.site.register(Participant)
admin.site.register(Answer)