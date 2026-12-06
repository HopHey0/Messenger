import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import aio_pika
import pytest

from libs.messenger_common.events import EventEnvelope, Publisher
from libs.messenger_common.repositories import MemoryRepository
from libs.messenger_common.settings import Settings
from libs.messenger_common.web import new_id

from services.calls.app.endpoints import CallDraft
from services.calls.app.services import FakeMedia, start


@pytest.mark.integration
def test_call_initiated():
    chat, caller, recipient = new_id(), new_id(), new_id()
    body = CallDraft(chat_id=chat, type="audio")
    ctx = SimpleNamespace(repo=MemoryRepository(), members=AsyncMock(return_value=[caller, recipient]))

    async def verify():
        settings = Settings()
        try:
            connection = await aio_pika.connect(
                host=settings.rabbit_host, port=settings.rabbit_port,
                login=settings.rabbit_user, password=settings.rabbit_pass, timeout=5,
            )
        except aio_pika.exceptions.ProbableAuthenticationError:
            raise
        except (OSError, aio_pika.exceptions.AMQPConnectionError):
            pytest.skip("RabbitMQ недоступен")

        async with connection:
            ch = await connection.channel(on_return_raises=True)
            exchange = await ch.declare_exchange(uuid4().hex, "topic", auto_delete=True)
            queue = await ch.declare_queue("", exclusive=True)
            await queue.bind(exchange, routing_key="call.initiated")
            ctx.publish = Publisher(exchange).publish
            call = await start(ctx, caller, body, FakeMedia())

            message = await queue.get(timeout=5)
            event = EventEnvelope.model_validate_json(message.body)
            assert event.event_type == message.routing_key == "call.initiated"
            assert message.message_id == str(event.event_id)
            assert event.data == {
                "call_id": call["id"], "chat_id": chat,
                "initiator_id": caller, "recipient_ids": [recipient],
            }
            await message.ack()

    asyncio.run(verify())
