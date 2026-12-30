"""Master routes for atomic task claiming and rendered frame submission."""

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from backend.api.deps import require_worker_token
from backend.database.session import get_db
from backend.schemas.worker import (
    TaskActionResponse,
    TaskClaimRequest,
    TaskClaimResponse,
    TaskFailRequest,
)
from backend.services.worker_service import (
    claim_next_task,
    complete_task,
    fail_and_requeue_task,
)

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.post(
    "/claim",
    response_model=TaskClaimResponse,
    summary="Atomically claim the next pending frame task (FCFS Redis queue)",
)
def claim_task(
    payload: TaskClaimRequest,
    _: str = Depends(require_worker_token),
    db: Session = Depends(get_db),
) -> TaskClaimResponse:
    claimed = claim_next_task(db, payload.worker_id)
    return TaskClaimResponse(task=claimed)


@router.post(
    "/{task_id}/complete",
    response_model=TaskActionResponse,
    summary="Submit a completed PNG frame and render duration",
)
async def submit_task_complete(
    task_id: int,
    worker_id: int = Form(..., ge=1),
    duration_seconds: float = Form(..., ge=0.0),
    device_used: str = Form(default="CPU"),
    attempt_id: int | None = Form(default=None),
    transfer_time_d: float | None = Form(default=None, ge=0.0),
    frame_file: UploadFile = File(...),
    _: str = Depends(require_worker_token),
    db: Session = Depends(get_db),
) -> TaskActionResponse:
    outcome, job_status = await complete_task(
        db=db,
        task_id=task_id,
        worker_id=worker_id,
        duration_seconds=duration_seconds,
        device_used=device_used,
        frame_file=frame_file,
        attempt_id=attempt_id,
        transfer_time_d=transfer_time_d,
    )
    return TaskActionResponse(status=outcome, task_id=task_id, job_status=job_status)


@router.post(
    "/{task_id}/fail",
    response_model=TaskActionResponse,
    summary="Report a failed render attempt and return the task to pending queue",
)
def submit_task_fail(
    task_id: int,
    payload: TaskFailRequest,
    _: str = Depends(require_worker_token),
    db: Session = Depends(get_db),
) -> TaskActionResponse:
    outcome, job_status = fail_and_requeue_task(db, task_id, payload)
    return TaskActionResponse(status=outcome, task_id=task_id, job_status=job_status)
