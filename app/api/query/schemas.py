"""
Query schemas for SEC RAG API.
"""

from typing import Any
from pydantic import BaseModel


class QueryRequest(BaseModel):
    """Request model for asking questions."""
    question: str


class SourceInfo(BaseModel):
    """Model for source information in query responses."""
    source_id: int
    metadata: dict[str, Any]
    content_preview: str
    score: float | None = None


class QueryResponse(BaseModel):
    """Response model for query results."""
    answer: str
    sources: list[SourceInfo] = []


class StreamingToken(BaseModel):
    """Model for streaming token responses."""
    token: str
    sources: list[SourceInfo] = []
    status: dict[str, Any] | None = None
