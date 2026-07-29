from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db
from app.models.user import User
from app.models.test_cases import TestCase, TestRun, TestResult
from app.api.v1.schemas.test_cases import TestCaseRead, TestRunRead, TestResultRead, TestRunStats, TestResultDetail
from app.api.v1.deps import get_current_active_user
import os
import re
import glob
import yaml
from sqlalchemy import func
from sqlalchemy.orm import selectinload

router = APIRouter()


@router.get("/test-cases", response_model=List[TestCaseRead])
async def list_test_cases(
    module: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    query = select(TestCase)
    if module:
        query = query.where(TestCase.module == module)
    result = await db.execute(query)
    return result.scalars().all()


@router.post("/test-cases/sync")
async def sync_test_cases(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Scan YAML data files and pytest test files to discover and upsert test cases."""
    import yaml
    import glob

    test_base = "/source_code/test_framework/tests"
    count = 0

    # ── 1. Scan API YAML data files (tests/api/data/<module>/*.yaml) ──────────
    yaml_patterns = [
        f"{test_base}/api/data/*/ai_cases.yaml",
        f"{test_base}/api/data/*/cases.yaml",
    ]
    for pattern in yaml_patterns:
        for yaml_path in glob.glob(pattern):
            # module name = parent directory of the YAML file
            module_name = os.path.basename(os.path.dirname(yaml_path))
            rel_path = os.path.relpath(yaml_path, test_base)
            try:
                with open(yaml_path, "r") as f:
                    data = yaml.safe_load(f)
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            for case_id, case in data.items():
                if not isinstance(case, dict):
                    continue
                title = case.get("title", case_id)
                markers = case.get("marks", [])
                if isinstance(markers, (list, tuple)):
                    markers = list(markers)
                else:
                    markers = []

                existing = await db.execute(
                    select(TestCase).where(
                        TestCase.test_file == rel_path,
                        TestCase.test_function == case_id,
                    )
                )
                existing_case = existing.scalar_one_or_none()
                if existing_case:
                    existing_case.title = title
                    existing_case.markers = markers
                    existing_case.module = module_name
                else:
                    db.add(TestCase(
                        module=module_name,
                        test_file=rel_path,
                        test_function=case_id,
                        title=title,
                        markers=markers,
                        file_path=yaml_path,
                    ))
                    count += 1

    # ── 2. Scan pytest test files for function-based cases ────────────────────
    py_pattern = f"{test_base}/**/test_*.py"
    func_pattern = re.compile(r"^\s*def\s+(test_\w+)", re.MULTILINE)
    class_pattern = re.compile(r"^\s*class\s+(\w+)", re.MULTILINE)

    for py_path in glob.glob(py_pattern, recursive=True):
        rel_path = os.path.relpath(py_path, test_base)
        # Determine module from path: tests/<module>/ or tests/api/<module>/
        parts = rel_path.replace("\\", "/").split("/")
        if len(parts) >= 2:
            module_name = parts[1] if parts[1] not in ("bin", "__pycache__") else parts[0]
        else:
            module_name = parts[0]

        try:
            with open(py_path, "r") as f:
                content = f.read()
        except Exception:
            continue

        test_classes = class_pattern.findall(content)
        test_funcs = func_pattern.findall(content)

        for func_name in test_funcs:
            # Determine which class this function belongs to (crude: find nearest class before it)
            func_pos = content.find(f"def {func_name}")
            class_name = ""
            for cls_name in test_classes:
                cls_pos = content.find(f"class {cls_name}")
                if cls_pos < func_pos:
                    class_name = cls_name

            full_function = f"{class_name}::{func_name}" if class_name else func_name

            existing = await db.execute(
                select(TestCase).where(
                    TestCase.test_file == rel_path,
                    TestCase.test_function == full_function,
                )
            )
            if existing.scalar_one_or_none() is not None:
                continue

            db.add(TestCase(
                module=module_name,
                test_file=rel_path,
                test_function=full_function,
                title=func_name.replace("test_", "").replace("_", " ").capitalize(),
                file_path=py_path,
            ))
            count += 1

    await db.commit()
    return {"success": True, "count": count}


@router.get("/test-runs", response_model=List[TestRunRead])
async def list_test_runs(
    status: Optional[str] = None,
    testbed_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    query = select(TestRun)
    if status:
        query = query.where(TestRun.status == status)
    if testbed_id:
        query = query.where(TestRun.testbed_id == testbed_id)
    query = query.order_by(TestRun.started_at.desc()).limit(100)
    result = await db.execute(query)
    return result.scalars().all()


@router.post("/test-runs/run")
async def run_tests(
    test_case_ids: List[int],
    testbed_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    results = []
    for test_case_id in test_case_ids:
        test_case = await db.get(TestCase, test_case_id)
        if not test_case:
            results.append({"test_case_id": test_case_id, "status": "skipped", "error": "not found"})
            continue
        test_run = TestRun(
            test_case_id=test_case_id,
            user_id=current_user.id,
            testbed_id=testbed_id,
            status="queued",
            started_at=datetime.now(timezone.utc),
        )
        db.add(test_run)
        await db.flush()
        results.append({"id": test_run.id, "test_case_id": test_case_id, "status": "queued"})

    await db.commit()
    return {"success": True, "results": results}


@router.get("/test-results", response_model=List[TestResultRead])
async def list_test_results(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    query = select(TestResult).order_by(TestResult.created_at.desc()).limit(100)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/test-runs/stats", response_model=TestRunStats)
async def test_run_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    total = await db.scalar(select(func.count(TestRun.id)))
    success = await db.scalar(select(func.count(TestRun.id)).where(TestRun.status == "success"))
    failed = await db.scalar(select(func.count(TestRun.id)).where(TestRun.status == "failed"))
    skipped = await db.scalar(select(func.count(TestRun.id)).where(TestRun.status == "skipped"))
    queued = await db.scalar(select(func.count(TestRun.id)).where(TestRun.status == "queued"))
    running = await db.scalar(select(func.count(TestRun.id)).where(TestRun.status == "running"))
    pass_rate = round(success / total * 100, 1) if total else 0.0

    return TestRunStats(
        total_executions=total or 0,
        success_count=success or 0,
        failed_count=failed or 0,
        skipped_count=skipped or 0,
        queued_count=queued or 0,
        running_count=running or 0,
        pass_rate=pass_rate,
    )


@router.get("/test-results/detail", response_model=List[TestResultDetail])
async def list_test_results_detail(
    passed: Optional[bool] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    query = select(TestResult).options(
        selectinload(TestResult.test_run).selectinload(TestRun.test_case)
    ).order_by(TestResult.created_at.desc()).limit(100)

    if passed is not None:
        query = query.where(TestResult.passed == passed)

    result = await db.execute(query)
    items = result.scalars().all()

    out = []
    for r in items:
        run = r.test_run
        tc = run.test_case if run else None
        out.append(TestResultDetail(
            id=r.id,
            test_run_id=r.test_run_id,
            passed=r.passed,
            skipped=r.skipped,
            failure_reason=r.failure_reason,
            assertion_errors=r.assertion_errors,
            logs=r.logs,
            metrics=r.metrics,
            created_at=r.created_at,
            test_run=TestRunRead.model_validate(run) if run else None,
            test_case=TestCaseRead.model_validate(tc) if tc else None,
        ))
    return out
