"""Consumes test-results from RabbitMQ and updates Execution records."""
import json
import asyncio
import logging
from datetime import datetime, timezone

import aio_pika

from app.core.config import settings

log = logging.getLogger(__name__)

STATUS_MAP = {
    "passed": "success",
    "failed": "failed",
    "error": "failed",
    "timeout": "failed",
}


async def _handle_result(message: aio_pika.abc.AbstractIncomingMessage) -> None:
    async with message.process(ignore_processed=True):
        try:
            data = json.loads(message.body)
        except Exception:
            log.warning("result_consumer: invalid JSON, discarding")
            return

        exec_id = data.get("execution_id")
        if not exec_id:
            return

        status = STATUS_MAP.get(data.get("status", ""), "failed")
        output = (data.get("output") or "")[:50000]
        exit_code = data.get("exit_code", 1)

        # Import here to avoid circular imports at module load time
        from app.core.database import AsyncSessionLocal
        from app.models.automation import Execution

        async with AsyncSessionLocal() as db:
            ex = await db.get(Execution, int(exec_id))
            if ex:
                ex.status = status
                ex.output = output
                ex.exit_code = exit_code
                ex.finished_at = datetime.now(timezone.utc)
                await db.commit()
                log.info("result_consumer: Execution #%s → %s", exec_id, status)
            else:
                log.warning("result_consumer: Execution #%s not found", exec_id)


async def start_result_consumer() -> None:
    """Long-running coroutine. Wire into app lifespan with asyncio.create_task()."""
    while True:
        try:
            conn = await aio_pika.connect_robust(settings.RABBITMQ_URL)
            async with conn:
                ch = await conn.channel()
                await ch.set_qos(prefetch_count=10)
                q = await ch.declare_queue("test-results", durable=True)
                await q.consume(_handle_result)
                log.info("result_consumer: listening on queue 'test-results'")
                await asyncio.Future()  # block until connection drops
        except asyncio.CancelledError:
            log.info("result_consumer: cancelled")
            break
        except Exception as e:
            log.error("result_consumer: error (%s), retrying in 5s", e)
            await asyncio.sleep(5)
