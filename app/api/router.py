"""
Main API router that includes all domain routers.
"""

from fastapi import APIRouter

from app.api.query.routes import query_router
from app.api.documents.routes import documents_router
from app.api.edgar.routes import edgar_router

# Create main API router
api_router = APIRouter()

# Include domain routers with their prefixes
api_router.include_router(
    query_router,
    prefix="/ask",
    tags=["query"]
)

api_router.include_router(
    documents_router,
    prefix="/documents",
    tags=["documents"]
)

api_router.include_router(
    edgar_router,
    prefix="/edgar",
    tags=["edgar"],
)

# Export the main router
__all__ = ["api_router"]
