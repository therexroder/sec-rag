from pydantic import BaseModel
from enum import StrEnum
from typing import Optional
import datetime


class TaskStatus(StrEnum):
    PENDING = "pending"
    DOWNLOADING = "downloading"
    EMBEDDING = "embedding"
    COMPLETED = "completed"
    FAILED = "failed"


class TickerRequest(BaseModel):
    tickers: list[str]


class TaskInfo(BaseModel):
    task_id: str
    ticker: str
    status: TaskStatus


class EdgarPipelineRequest(BaseModel):
    """Request model for running the SEC Edgar downloader."""

    tickers: list[str]
