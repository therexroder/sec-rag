"""
Documents schemas for SEC RAG API.
"""

from typing import Dict, Any, Optional
from pydantic import BaseModel


class DocumentInfo(BaseModel):
    """Model for document information."""
    id: str
    metadata: Dict[str, Any]
    content_preview: str


class DocumentInsertRequest(BaseModel):
    """Request model for inserting documents."""
    content: str
    metadata: Dict[str, Any]


class DocumentMetadata(BaseModel):
    """Model for document metadata returned by API."""
    file_path: str
    document_name: str
    company_name: Optional[str] = None
    form_type: Optional[str] = None
    filing_date: Optional[str] = None
    cik: Optional[str] = None
    period_of_report: Optional[str] = None
