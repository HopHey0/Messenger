from contextlib import contextmanager

import pika

from libs.messenger_common.settings import Settings


@contextmanager
def connection():
    settings = Settings()
    with pika.BlockingConnection(pika.ConnectionParameters(
        host=settings.rabbit_host, port=settings.rabbit_port,
        credentials=pika.PlainCredentials(settings.rabbit_user, settings.rabbit_pass),
        connection_attempts=1,
    )) as broker:
        yield broker


def send(channel, event):
    channel.confirm_delivery()
    channel.basic_publish(
        exchange="messenger.events", routing_key=event.event_type, body=event.model_dump_json().encode(),
        properties=pika.BasicProperties(content_type="application/json", delivery_mode=2,
                                        message_id=str(event.event_id)),
        mandatory=True,
    )
