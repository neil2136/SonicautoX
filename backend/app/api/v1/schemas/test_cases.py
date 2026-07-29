from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class TestCaseRead(BaseModel):
    id: int
    module: str
    test_file: str
    test_function: str
    title: str
    description: Optional[str] = None
    markers: Optional[List[str]] = None
    file_path: Optional[str] = None
    line_number: Optional[int] = None
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class TestRunRead(BaseModel):
    id: int
    test_case_id: Optional[int] = None
    user_id: Optional[int] = None
    testbed_id: Optional[int] = None
    worker_id: Optional[str] = None
    status: str
    started_at: datetime
    finished_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    output: Optional[str] = None
    error: Optional[str] = None
    retry_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


class TestResultRead(BaseModel):
    id: int
    test_run_id: int
    passed: bool
    skipped: bool
    failure_reason: Optional[str] = None
    assertion_errors: Optional[List[str]] = None
    logs: Optional[str] = None
    metrics: Optional[dict] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TestRunStats(BaseModel):
    total_executions: int
    success_count: int
    failed_count: int
    skipped_count: int
    queued_count: int
    running_count: int
    pass_rate: float = 0.0


class TestResultDetail(TestResultRead):
    test_run: Optional[TestRunRead] = None
    test_case: Optional[TestCaseRead] = None
