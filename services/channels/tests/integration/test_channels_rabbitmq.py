import asyncio
from types import SimpleNamespace
from uuid import uuid4

import aio_pika
import pytest

from libs.messenger_common.events import EventEnvelope, Publisher
from libs.messenger_common.repositories import MemoryRepository
from libs.messenger_common.settings import Settings
from libs.messenger_common.web import new_id
from services.channels.app.services import publish_post


@pytest.mark.integration
def test_channel_post_published():
    channel, author, reader = new_id(), new_id(), new_id()
    ctx = SimpleNamespace(repo=MemoryRepository(), settings=Settings(
        channel_subscribers={channel: [author, reader]}))
    with ctx.repo.transaction() as tx:
        tx.put("channels", channel, {"creator_id": author, "visibility": "public"})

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
            await queue.bind(exchange, routing_key="channel.post.published")
            ctx.publish = Publisher(exchange).publish
            post = await publish_post(ctx, channel, author, "News", [])

            message = await queue.get(timeout=5)
            event = EventEnvelope.model_validate_json(message.body)
            assert event.event_type == message.routing_key == "channel.post.published"
            assert message.message_id == str(event.event_id)
            assert event.data == {
                "channel_id": channel, "post_id": post["id"], "recipient_ids": [reader],
            }
            await message.ack()

    asyncio.run(verify())
