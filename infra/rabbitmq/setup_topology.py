"""Run from the root with python -m infra.rabbitmq.setup_topology."""
import asyncio
import os

import aio_pika

BINDINGS = {
    "notifications": (
        "chat.message.sent", "call.initiated", "story.reaction.added",
        "channel.post.published",
    ),
    "status": ("account.login.succeeded", "user.activity"),
}


async def setup_topology(channel):
    events = await channel.declare_exchange("messenger.events", "topic", durable=True)
    dead = await channel.declare_exchange("messenger.dead", "direct", durable=True)
    for service, keys in BINDINGS.items():
        name = f"messenger.{service}"
        queue = await channel.declare_queue(name, durable=True)
        for key in keys:
            await queue.bind(events, routing_key=key)
        dlq = await channel.declare_queue(f"{name}.dlq", durable=True)
        await dlq.bind(dead, routing_key=service)
    return events, dead


async def main():
    async with await aio_pika.connect(
        host=os.getenv("RABBIT_HOST", "localhost"),
        port=int(os.getenv("RABBIT_PORT", "5672")),
        login=os.getenv("RABBIT_USER", "guest"), password=os.getenv("RABBIT_PASS", "guest"),
    ) as connection:
        await setup_topology(await connection.channel())


if __name__ == "__main__":
    asyncio.run(main())
