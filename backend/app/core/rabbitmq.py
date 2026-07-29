"""RabbitMQ job publisher."""
import json
import logging

import aio_pika
from aio_pika import DeliveryMode, Message as AMQPMessage

from app.core.config import settings

log = logging.getLogger(__name__)


async def publish_job(queue_name: str, job: dict) -> None:
    """Publish a job dict to the specified durable queue."""
    conn = await aio_pika.connect_robust(settings.RABBITMQ_URL)
    async with conn:
        ch = await conn.channel()
        await ch.declare_queue(queue_name, durable=True)
        await ch.default_exchange.publish(
            AMQPMessage(
                body=json.dumps(job).encode(),
                delivery_mode=DeliveryMode.PERSISTENT,
            ),
            routing_key=queue_name,
        )
    log.info("Published job %s to queue %s", job.get("job_id"), queue_name)
