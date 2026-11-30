import asyncio
from datetime import timedelta
from time import monotonic
from uuid import uuid4

import aio_pika
import pytest

from infra.rabbitmq.setup_topology import BINDINGS, setup_topology
from libs.messenger_common.events import Consumer, EventEnvelope, Outbox, Publisher, connect_broker
from libs.messenger_common.settings import Settings
from libs.messenger_common.web import new_id
from services.notifications.app.consumer import handle as notifications
from services.status.app.consumer import handle as status
from test_support.postgres import postgres

pytestmark = pytest.mark.integration


async def broker():
    try:
        return await connect_broker(Settings())
    except (OSError, aio_pika.exceptions.AMQPConnectionError) as exc:
        if isinstance(exc, aio_pika.exceptions.ProbableAuthenticationError):
            raise
        pytest.skip("RabbitMQ недоступен")


def examples():
    chat, author, guest = (new_id() for _ in range(3))
    return [
        EventEnvelope.create("chat.message.sent", chat_id=chat, message_id=new_id(), sender_id=author, recipient_ids=[guest]),
        EventEnvelope.create("call.initiated", chat_id=chat, call_id=new_id(), initiator_id=author, recipient_ids=[guest]),
        EventEnvelope.create("story.reaction.added", story_id=new_id(), actor_id=author, author_id=guest, emoji="👍"),
        EventEnvelope.create("channel.post.published", channel_id=new_id(), post_id=new_id(), recipient_ids=[guest]),
        EventEnvelope.create("account.login.succeeded", user_id=author, state="online"),
        EventEnvelope.create("user.activity", user_id=author),
    ]


def test_all_event_routing():
    async def verify():
        conn, publisher, _ = await broker()
        async with conn:
            ch = await conn.channel(publisher_confirms=True, on_return_raises=True)
            events, _ = await setup_topology(ch)
            queues = {}
            for service, keys in BINDINGS.items():
                await ch.declare_queue(f"messenger.{service}", passive=True)
                q = await ch.declare_queue("", exclusive=True, auto_delete=True)
                for key in keys:
                    await q.bind(events, routing_key=key)
                queues[service] = q
            sent = examples()
            for item in sent:
                await publisher.publish(item)
            for service, q in queues.items():
                expected = {str(item.event_id) for item in sent if item.event_type in BINDINGS[service]}
                found = set()
                deadline = monotonic() + 5
                while found != expected and monotonic() < deadline:
                    msg = await q.get(timeout=2, fail=False)
                    if msg is None:
                        await asyncio.sleep(.05)
                        continue
                    await msg.ack()
                    if msg.message_id in expected:
                        assert msg.content_type == "application/json" and msg.delivery_mode == 2
                        assert msg.routing_key in BINDINGS[service]
                        found.add(msg.message_id)
                    else:
                        assert all(str(item.event_id) != msg.message_id for item in sent)
                assert found == expected

    asyncio.run(verify())


def test_settings_duplicates_and_late_status(postgres):
    async def verify():
        conn, _, _ = await broker()
        async with conn:
            ch = await conn.channel(publisher_confirms=True, on_return_raises=True)
            exchange = await ch.declare_exchange(uuid4().hex, "topic", auto_delete=True)
            dead = await ch.declare_exchange(uuid4().hex, "direct", auto_delete=True)
            queue = await ch.declare_queue("", exclusive=True, auto_delete=True)
            await queue.bind(exchange, routing_key="#")
            publisher = Publisher(exchange)
            notifications_consumer = Consumer("notifications", dead, lambda event: notifications(postgres, Settings(), event))
            status_consumer = Consumer("status", dead, lambda event: status(postgres, Settings(), event))
            chat, _, _, _, login, activity = examples()
            old = EventEnvelope.create("account.login.succeeded", **login.data)
            old.occurred_at = login.occurred_at - timedelta(seconds=30)
            muted = chat.model_copy(update={"event_id": uuid4()})
            muted.data = {**chat.data, "chat_id":new_id()}
            with postgres.transaction() as tx:
                user = chat.data["recipient_ids"][0]
                tx.put("chat_settings", f"{user}:{muted.data['chat_id']}", {"enabled":False})
                tx.put("settings", user, {"push_enabled":True, "sound_enabled":False, "preview_enabled":False})
            for item in (chat, chat, muted, login, activity, activity, old):
                await publisher.publish(item)
                message = await queue.get(timeout=4)
                await (status_consumer if item.event_type in BINDINGS["status"] else notifications_consumer)(message)
            with postgres.transaction() as tx:
                [notice] = tx.list("notifications")
                assert notice["event_id"] == str(chat.event_id) and notice["sound_enabled"] is False
                assert tx.get("status", login.data["user_id"])["last_seen_at"] == activity.occurred_at.isoformat()
                assert len(tx.list("processed")) == 4

    asyncio.run(verify())


def test_dead_letter_and_outbox_retry(postgres):
    async def verify():
        conn, _, _ = await broker()
        async with conn:
            ch = await conn.channel(publisher_confirms=True, on_return_raises=True)
            exchange = await ch.declare_exchange(uuid4().hex, "topic", auto_delete=True)
            dead = await ch.declare_exchange(uuid4().hex, "direct", auto_delete=True)
            source = await ch.declare_queue("", exclusive=True)
            failures = await ch.declare_queue("", exclusive=True)
            await failures.bind(dead, routing_key="notifications")
            attempts = []

            def processing(event):
                attempts.append(event.event_id)
                notifications(postgres, Settings(push_fail=True), event)

            consumer = Consumer("notifications", dead, processing, delays=(.01, .01, .01))
            event = examples()[0]
            outbox = Outbox(postgres, Publisher(exchange))
            with postgres.transaction() as tx:
                outbox.enqueue(tx, event)
            with pytest.raises(aio_pika.exceptions.DeliveryError):
                await outbox.send_pending()
            with postgres.transaction() as tx:
                assert len(tx.list("outbox")) == 1
            await source.bind(exchange, routing_key=event.event_type)
            await outbox.send_pending()
            with postgres.transaction() as tx:
                assert tx.list("outbox") == []
            await consumer(await source.get(timeout=3))
            failed = await failures.get(timeout=3)
            assert failed.headers["reason"] == "retry_exhausted"
            assert attempts == [event.event_id] * 4
            await failed.ack()
            await exchange.publish(aio_pika.Message(b"{"), routing_key=event.event_type, mandatory=True)
            await consumer(await source.get(timeout=3))
            invalid = await failures.get(timeout=3)
            assert invalid.headers["reason"] == "invalid_event"
            assert len(attempts) == 4
            await invalid.ack()

    asyncio.run(verify())
