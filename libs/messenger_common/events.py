import asyncio
import logging
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

import aio_pika
from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError, model_validator

from infra.rabbitmq.setup_topology import BINDINGS, setup_topology

log = logging.getLogger(__name__)


class EventData(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ChatMessage(EventData):
    chat_id: UUID
    message_id: UUID
    sender_id: UUID
    recipient_ids: list[UUID]


class CallInitiated(EventData):
    call_id: UUID
    chat_id: UUID
    initiator_id: UUID
    recipient_ids: list[UUID]


class StoryReaction(EventData):
    story_id: UUID
    actor_id: UUID
    author_id: UUID
    emoji: str


class ChannelPost(EventData):
    channel_id: UUID
    post_id: UUID
    recipient_ids: list[UUID]


class Activity(EventData):
    user_id: UUID


class Login(Activity):
    state: Literal["online"]


PAYLOADS = {
    "chat.message.sent": ChatMessage,
    "call.initiated": CallInitiated,
    "story.reaction.added": StoryReaction,
    "channel.post.published": ChannelPost,
    "account.login.succeeded": Login,
    "user.activity": Activity,
}


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: UUID
    event_type: str
    occurred_at: AwareDatetime
    version: Literal[1]
    data: dict

    @model_validator(mode="after")
    def check_payload(self):
        schema = PAYLOADS.get(self.event_type)
        if schema is None:
            raise ValueError("Unsupported event type")
        self.data = schema.model_validate(self.data).model_dump(mode="json")
        self.occurred_at = self.occurred_at.astimezone(timezone.utc)
        return self

    @classmethod
    def create(cls, event_type, **data):
        return cls(event_id=uuid4(), event_type=event_type, occurred_at=datetime.now(timezone.utc),
                   version=1, data=data)


class Publisher:
    def __init__(self, exchange):
        self.exchange = exchange

    async def publish(self, event):
        await self.exchange.publish(
            aio_pika.Message(event.model_dump_json().encode(), content_type="application/json",
                             delivery_mode=aio_pika.DeliveryMode.PERSISTENT, message_id=str(event.event_id)),
            routing_key=event.event_type, mandatory=True,
        )


class Outbox:
    def __init__(self, repository, publisher):
        self.repository = repository
        self.publisher = publisher

    @staticmethod
    def enqueue(tx, event):
        tx.put("outbox", str(event.event_id), event.model_dump(mode="json"))

    async def send_pending(self):
        with self.repository.transaction() as tx:
            events = sorted(tx.list("outbox"), key=lambda item: item["occurred_at"])
        for data in events:
            event = EventEnvelope.model_validate(data)
            await self.publisher.publish(event)
            with self.repository.transaction() as tx:
                tx.delete("outbox", str(event.event_id))

    async def run(self):
        while True:
            try:
                await self.send_pending()
            except Exception:
                log.warning("outbox_delivery_failed")
            await asyncio.sleep(1)


class Consumer:
    def __init__(self, service, dead, handle, delays=(1, 5, 15)):
        self.service, self.dead, self.handle, self.delays = service, dead, handle, delays

    async def __call__(self, message):
        reason = "invalid_event"
        try:
            event = EventEnvelope.model_validate_json(message.body)
            if event.event_type not in BINDINGS[self.service] or event.event_type != message.routing_key:
                raise ValueError("Unexpected routing key")
        except (ValidationError, ValueError):
            event = None
        if event is not None:
            reason = "retry_exhausted"
            for delay in (*self.delays, None):
                try:
                    self.handle(event)
                except Exception:
                    if delay is None:
                        break
                    log.warning("consumer_retry")
                    await asyncio.sleep(delay)
                else:
                    await message.ack()
                    return
        try:
            await self.dead.publish(
                aio_pika.Message(message.body, content_type=message.content_type,
                                 delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                                 message_id=message.message_id, headers={"reason": reason}),
                routing_key=self.service, mandatory=True,
            )
        except Exception:
            log.warning("dead_letter_delivery_failed")
            await asyncio.sleep(1)
            await message.nack(requeue=True)
            return
        await message.ack()


async def connect_broker(settings):
    connection = await aio_pika.connect_robust(
        host=settings.rabbit_host, port=settings.rabbit_port,
        login=settings.rabbit_user, password=settings.rabbit_pass,
    )
    try:
        channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
        events, dead = await setup_topology(channel)
        return connection, Publisher(events), dead
    except BaseException:
        await connection.close()
        raise
