import asyncio
from datetime import datetime, timezone, timedelta
import random
from app.core.database import AsyncSessionLocal
from app.models.test_cases import TestCase, TestRun, TestResult
from sqlalchemy import select, func

async def seed():
    random.seed(42)
    async with AsyncSessionLocal() as db:
        cases = (await db.execute(select(TestCase))).scalars().all()
        statuses = ['success','success','success','success','failed','skipped','queued','running']
        now = datetime.now(timezone.utc)
        count = 0
        for case in cases[:90]:
            status = random.choice(statuses)
            started = now - timedelta(hours=random.randint(1, 72), minutes=random.randint(0, 59))
            is_done = status in ('success', 'failed')
            run = TestRun(
                test_case_id=case.id, user_id=None, testbed_id=None,
                status=status, started_at=started,
                finished_at=started + timedelta(seconds=random.randint(3, 200)) if is_done else None,
                duration_seconds=random.randint(3, 200) if is_done else None,
                output='Step 1: GET ... 200 OK\nStep 2: verify response ... OK' if is_done else None,
                error='AssertionError: expected 200, got 400' if status == 'failed' else None,
            )
            db.add(run)
            await db.flush()
            if status in ('success', 'failed', 'skipped'):
                db.add(TestResult(
                    test_run_id=run.id,
                    passed=status == 'success',
                    skipped=status == 'skipped',
                    failure_reason='E_NO_MATCH' if status == 'failed' else None,
                ))
            count += 1
        await db.commit()
        c = await db.scalar(select(func.count(TestRun.id)))
        r = await db.scalar(select(func.count(TestResult.id)))
        print(f'Seeded {count} runs. Total: runs={c}, results={r}')

asyncio.run(seed())
