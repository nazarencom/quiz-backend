import json
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from .models import Game, Participant


class GameConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.game_code = self.scope["url_route"]["kwargs"]["code"]
        self.room_group_name = f"game_{self.game_code}"

        query_string = self.scope.get("query_string", b"").decode("utf-8")
        params = parse_qs(query_string)
        self.token = params.get("token", [None])[0]

        game_exists = await self.check_game_exists(self.game_code)
        if not game_exists:
            await self.close()
            return

        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, "room_group_name"):
            await self.channel_layer.group_discard(
                self.room_group_name, self.channel_name
            )

    async def receive(self, text_data):
        pass

    async def participant_joined(self, event):
        if self.token is None:
            await self.send(
                text_data=json.dumps(
                    {
                        "event": "participant_joined",
                        "nickname": event["nickname"],
                    }
                )
            )

    async def question_started(self, event):
        await self.send(
            text_data=json.dumps(
                {
                    "event": "question_started",
                    "question": event["question"],
                }
            )
        )

    async def answers_count(self, event):
        if self.token is None:
            await self.send(
                text_data=json.dumps(
                    {
                        "event": "answers_count",
                        "answered": event["answered"],
                        "total": event["total"],
                        "all_answered": event.get("all_answered", False),
                    }
                )
            )

    async def question_revealed(self, event):
        await self.send(
            text_data=json.dumps(
                {
                    "event": "question_revealed",
                    "correct_answers": event.get("correct_answers", []),
                    "explanation": event.get("explanation", ""),
                    "leaderboard": event.get("leaderboard", []),
                    "answer_distribution": event.get("answer_distribution", {}),
                }
            )
        )

    async def game_finished(self, event):
        await self.send(
            text_data=json.dumps(
                {
                    "event": "game_finished",
                    "leaderboard": event.get("leaderboard", []),
                }
            )
        )

    async def kicked(self, event):
        if self.token and self.token == event.get("token"):
            await self.send(
                text_data=json.dumps(
                    {
                        "event": "kicked",
                        "participant_id": event.get("participant_id"),
                    }
                )
            )

    @database_sync_to_async
    def check_game_exists(self, code):
        return Game.objects.filter(code=code).exists()