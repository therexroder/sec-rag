import uuid
from app.api.edgar.schemas import EdgarPipelineRequest, TaskInfo, TaskStatus
from fastapi import APIRouter, BackgroundTasks

from app.api.edgar.service import EdgarService
from app.api.edgar.tasks import tasks

# Create router instance
edgar_router = APIRouter(
    tags=["edgar"],
    responses={500: {"description": "Internal server error"}},
)


@edgar_router.post(
    "/",
)
async def run_edgar_pipeline(
    request: EdgarPipelineRequest, background_tasks: BackgroundTasks
):
    """
    Run the SEC Edgar pipeline.
    """
    added_tasks = []
    for ticker in request.tickers:
        task_id = str(uuid.uuid4())
        tasks[task_id] = TaskInfo(
            task_id=task_id, ticker=ticker, status=TaskStatus.PENDING
        )
        background_tasks.add_task(EdgarService().run_full_pipeline, ticker, task_id)
        added_tasks.append(task_id)
    return {"message": "SEC Edgar pipeline started", "task_ids": added_tasks}


@edgar_router.get("/running-tasks")
async def get_running_tasks()->list[TaskInfo]:
    """
    Get all running downloader tasks
    """
    return list(tasks.values())
